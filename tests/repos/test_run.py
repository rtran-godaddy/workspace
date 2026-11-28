"""Tests for ws.repos.run and the Makefile's repo shortcut includes (no network)."""

from __future__ import annotations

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
    """A fake workspace with repos/demo (main checkout + worktree wip), no uv project."""
    write(tmp_path / "repos" / "demo" / ".env", "WHERE=root\n")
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


def test_runs_in_main_checkout_with_repo_env(ws):
    out = repo_run(ws, "demo", "--", *SHOW, MAKEFLAGS="REPO=demo", VIRTUAL_ENV="/elsewhere")
    assert out.returncode == 0, out.stderr
    pwd, where, makeflags, venv = out.stdout.strip().split("|")
    assert (pwd, where, makeflags) == (str(ws / "repos" / "demo"), "root", "unset")
    assert venv != "/elsewhere" and not venv.startswith(str(WORKSPACE))
    assert "demo main checkout" in out.stderr


def test_worktree_falls_back_to_repo_env_then_prefers_its_own(ws):
    wt = ws / "repos" / "demo" / "worktrees" / "wip"
    out = repo_run(ws, "demo", "--wt", "wip", "--", *SHOW)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().split("|")[:2] == [str(wt), "root"]

    write(wt / ".env", "WHERE=worktree\n")
    out = repo_run(ws, "demo", "--wt", "wip", "--", *SHOW)
    assert out.stdout.strip().split("|")[1] == "worktree"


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


def test_repo_run_helper_passes_worktree(ws):
    write(ws / "local.mk", "WS_INCLUDE_REPOS := demo\n")
    write(ws / "repos" / "demo" / "ws.mk", "demo-x:\n\t$(call repo_run,demo,echo hi)\n")
    dry = make(ws, "-n", "demo-x", "WT=wip").stdout
    assert 'repo-run demo --wt "wip" -- echo hi' in dry
    assert "--wt" not in make(ws, "-n", "demo-x").stdout
