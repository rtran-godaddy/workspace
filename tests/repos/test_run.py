"""Tests for ws.repos.run and the Makefile's repo shortcut includes (no network)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

WORKSPACE = Path(__file__).resolve().parents[2]


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    """A fake workspace with a .env and repos/demo (main checkout + worktree wip), no uv project."""
    write(tmp_path / ".env", "WHERE=workspace\n")
    (tmp_path / "repos" / "demo" / "worktrees" / "wip").mkdir(parents=True)
    return tmp_path


def repo_run(ws: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "ws.repos.run", *args],
        env={**os.environ, "WS_ROOT": str(ws), **env},
        text=True,
        capture_output=True,
    )


SHOW = ["sh", "-c", 'echo "$PWD|$WHERE|${MAKEFLAGS-unset}|${VIRTUAL_ENV-unset}"']


def test_runs_in_main_checkout_with_workspace_env(ws):
    out = repo_run(
        ws, "demo", "--with-env", "--", *SHOW, MAKEFLAGS="REPO=demo", VIRTUAL_ENV="/elsewhere"
    )
    assert out.returncode == 0, out.stderr
    pwd, where, makeflags, venv = out.stdout.strip().split("|")
    assert (pwd, where, makeflags) == (str(ws / "repos" / "demo"), "workspace", "unset")
    assert venv != "/elsewhere" and not venv.startswith(str(WORKSPACE))
    assert "demo main checkout" in out.stderr


def test_worktree_gets_workspace_env_and_untrusted_gets_none(ws):
    wt = ws / "repos" / "demo" / "worktrees" / "wip"
    out = repo_run(ws, "demo", "--wt", "wip", "--with-env", "--", *SHOW)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().split("|")[:2] == [str(wt), "workspace"]

    # Without --with-env (repo not allowlisted) no env file is loaded, even a repo-local one.
    write(ws / "repos" / "demo" / ".env", "WHERE=repo\n")
    out = repo_run(ws, "demo", "--", *SHOW)
    assert out.stdout.strip().split("|")[1] == ""


def test_uv_flags(ws, monkeypatch):
    monkeypatch.setattr("ws.repos.run.WORKSPACE", ws)
    from ws.repos.run import build

    # Not a uv project: isolated throwaway env.
    assert "--isolated" in build("demo", None, ["true"], {}).argv
    # A uv project: frozen in the read-only main checkout, normal in a worktree.
    for d in ("repos/demo", "repos/demo/worktrees/wip"):
        write(ws / d / "pyproject.toml", "[project]\nname = 'demo'\n")
    main = build("demo", None, ["true"], {}).argv
    assert "--frozen" in main and "--isolated" not in main
    assert "--frozen" not in build("demo", "wip", ["true"], {}).argv


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["missing", "--", "true"], "make checkout"),
        (["demo", "--wt", "nope", "--", "true"], "make worktrees"),
        (["../demo", "--", "true"], "directory name"),
        (["demo"], "no command"),
    ],
)
def test_errors(ws, args, message):
    out = repo_run(ws, *args)
    assert out.returncode != 0
    assert message in out.stderr


def make(ws: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", "-f", str(WORKSPACE / "Makefile"), "-C", str(ws), *args],
        text=True,
        capture_output=True,
    )


def test_only_allowlisted_ws_mk_is_included(ws):
    write(ws / "repos" / "demo" / "ws.mk", "##@ demo\ndemo-hi: ## Say hi\n\t@echo hi\n")
    write(ws / "repos" / "other" / "ws.mk", "other-hi: ## Not allowlisted\n\t@echo bad\n")
    assert "demo-hi" not in make(ws, "help").stdout

    write(ws / "local.mk", "WS_INCLUDE_REPOS := demo\n")
    help_out = make(ws, "help").stdout
    assert "demo-hi" in help_out
    assert "other-hi" not in help_out
    assert make(ws, "demo-hi").stdout.strip() == "hi"


def test_repo_run_helper_passes_worktree_and_env_only_for_allowlisted(ws):
    write(ws / "local.mk", "WS_INCLUDE_REPOS := demo\n")
    write(ws / "repos" / "demo" / "ws.mk", "demo-x:\n\t$(call repo_run,demo,echo hi)\n")
    dry = " ".join(make(ws, "-n", "demo-x", "WT=wip").stdout.split())
    assert 'repo-run demo --wt "wip" --with-env -- echo hi' in dry
    assert "--wt" not in make(ws, "-n", "demo-x").stdout

    (ws / "repos" / "other").mkdir()
    dry = make(ws, "-n", "run", "REPO=other", "CMD=echo hi").stdout
    assert "repo-run other" in dry and "--with-env" not in dry
    assert "--with-env" in make(ws, "-n", "run", "REPO=demo", "CMD=echo hi").stdout


# User text with everything a shell or make could mangle: apostrophes, double quotes,
# $ (make and shell), backticks and a newline inside one argument.
TRICKY_ARGS = (
    "'it'\\''s'",
    '"say \\"hi\\""',
    "'$HOME $(oops)'",
    "'`echo no`'",
    "'line1\nline2'",
)
TRICKY_EXPECTED = ["it's", 'say "hi"', "$HOME $(oops)", "`echo no`", "line1\nline2"]


def live_make(ws: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run make for real against the fake workspace, with repo-run from this checkout."""
    return subprocess.run(
        [
            "make",
            "--no-print-directory",
            "-f",
            str(WORKSPACE / "Makefile"),
            "-C",
            str(ws),
            f"REPO_RUN={sys.executable} -m ws.repos.run",
            *args,
        ],
        env={**os.environ, "WS_ROOT": str(ws)},
        text=True,
        capture_output=True,
    )


@pytest.fixture
def printargs(tmp_path: Path) -> str:
    script = write(
        tmp_path / "bin" / "printargs.py",
        "import json, sys\nprint(json.dumps(sys.argv[1:]))\n",
    )
    return f"{sys.executable} {script}"


def test_run_cmd_is_parsed_once_like_a_terminal_line(ws, printargs):
    cmd = " ".join((printargs, *TRICKY_ARGS))
    out = live_make(ws, "run", "REPO=demo", f"CMD={cmd}")
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == TRICKY_EXPECTED


def test_run_multi_line_cmd_runs_each_line(ws, printargs):
    out = live_make(ws, "run", "REPO=demo", f"CMD={printargs} one\n{printargs} 'two words'")
    assert out.returncode == 0, out.stderr
    assert [json.loads(line) for line in out.stdout.splitlines()] == [["one"], ["two words"]]


def test_repo_run_args_appends_user_args_parsed_once(ws, printargs):
    write(ws / "local.mk", "WS_INCLUDE_REPOS := demo\n")
    write(
        ws / "repos" / "demo" / "ws.mk",
        f"demo-p:\n\t@$(call repo_run_args,demo,{printargs} fixed)\n",
    )
    out = live_make(ws, "demo-p", f"ARGS={' '.join(TRICKY_ARGS)}")
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["fixed", *TRICKY_EXPECTED]
    # No ARGS: just the fixed command.
    out = live_make(ws, "demo-p")
    assert json.loads(out.stdout) == ["fixed"]


def test_user_text_variables_do_not_reach_the_repo_command(ws):
    out = live_make(
        ws, "run", "REPO=demo", 'CMD=echo "[${WS_CMD-unset}|${WS_ARGS-unset}]"', "ARGS=x"
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[unset|unset]"


def hook(ws: Path) -> subprocess.CompletedProcess[str]:
    """What .claude/settings.json's SessionStart hook runs."""
    return make(ws, "-s", "-i", "session-start")


def test_session_start_is_silent_with_no_hooks(ws):
    out = make(ws, "-s", "session-start")
    assert (out.returncode, out.stdout, out.stderr) == (0, "", "")
    write(ws / "local.mk", "WS_INCLUDE_REPOS := demo\n")
    write(ws / "repos" / "demo" / "ws.mk", "demo-hi:\n\t@echo hi\n")
    out = hook(ws)
    assert (out.returncode, out.stdout) == (0, "")


def test_session_start_runs_every_allowlisted_hook_even_if_one_fails(ws):
    write(ws / "local.mk", "WS_INCLUDE_REPOS := demo other skipped\n")
    write(ws / "repos" / "demo" / "ws.mk", "session-start::\n\t-@echo demo note; exit 3\n")
    # No leading `-`: the hook's -i still runs the rest.
    write(ws / "repos" / "other" / "ws.mk", "session-start::\n\t@exit 1\n")
    write(ws / "repos" / "skipped" / "ws.mk", "session-start::\n\t@echo skipped note\n")
    write(ws / "repos" / "evil" / "ws.mk", "session-start::\n\t@echo not allowlisted\n")
    out = hook(ws)
    assert out.returncode == 0
    assert out.stdout.splitlines() == ["demo note", "skipped note"]


def test_settings_hook_runs_session_start_and_never_fails():
    settings = json.loads((WORKSPACE / ".claude" / "settings.json").read_text())
    (entry,) = settings["hooks"]["SessionStart"]
    assert set(entry["matcher"].split("|")) <= {"startup", "resume", "clear", "compact"}
    (cmd,) = entry["hooks"]
    assert cmd["type"] == "command" and 0 < cmd["timeout"] <= 30
    assert "make -s -i" in cmd["command"] and "session-start" in cmd["command"]
    assert cmd["command"].rstrip().endswith("exit 0")


def test_agents_hook_runs_session_start_and_emits_inject_steps(ws):
    hooks = json.loads((WORKSPACE / ".agents" / "hooks.json").read_text())
    (cmd,) = hooks["session-start"]["SessionStart"]
    assert cmd["type"] == "command" and 0 < cmd["timeout"] <= 30
    script = (WORKSPACE / ".agents" / cmd["command"].split()[-1]).resolve()
    assert script == WORKSPACE / "scripts" / "session-start-hook.py"

    # Copy Makefile and the hook script into the throwaway workspace so it runs there.
    (ws / "Makefile").write_text((WORKSPACE / "Makefile").read_text())
    ws_script = ws / "scripts" / "session-start-hook.py"
    ws_script.parent.mkdir(parents=True, exist_ok=True)
    ws_script.write_text(script.read_text())

    out = subprocess.run(["python3", str(ws_script)], text=True, capture_output=True)
    assert out.returncode == 0
    assert json.loads(out.stdout) == {}

    write(ws / "local.mk", "WS_INCLUDE_REPOS := demo\n")
    write(ws / "repos" / "demo" / "ws.mk", "session-start::\n\t-@echo demo note\n")
    out = subprocess.run(["python3", str(ws_script)], text=True, capture_output=True)
    assert out.returncode == 0
    assert json.loads(out.stdout) == {
        "injectSteps": [{"systemMessage": {"systemMessage": "demo note"}}]
    }
