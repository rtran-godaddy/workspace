"""Tests for ws.kb.notes against a throwaway vault (no network)."""

from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ws.kb.notes import iter_notes, parse_note

SYSTEM_TEMPLATE = """---
type: system
status: active
repos: []
tags: []
updated: {{date}}
---
# {{title}}

## What it is
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def kb(vault: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "KB_DIR": str(vault)}
    return subprocess.run(
        [sys.executable, "-m", "ws.kb.notes", *args],
        env=env,
        text=True,
        capture_output=True,
    )


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    root = tmp_path / "kb"
    write(root / "AGENTS.md", "# conventions\n")
    write(root / "CLAUDE.md", "@AGENTS.md\n")
    write(root / "templates" / "system.md", SYSTEM_TEMPLATE)
    write(
        root / "systems" / "billing-api.md",
        "---\ntype: system\nstatus: active\nrepos: [acme/billing]\ntags: [payments]\n"
        "updated: 2026-11-01\n---\n# Billing API\n\nBody.\n",
    )
    write(
        root / "projects" / "new-ledger.md",
        "---\ntype: project\nstatus: planned\nrepos: []\ntags: [payments]\n---\n# New ledger\n",
    )
    write(root / "processes" / "no-front-matter.md", "# Loose note\n")
    return root


def test_parse_note_reads_front_matter_and_title(vault):
    note = parse_note(vault / "systems" / "billing-api.md")
    assert note.title == "Billing API"
    assert note.meta["status"] == "active"
    assert note.as_list("repos") == ["acme/billing"]


def test_iter_notes_skips_templates_and_top_level_files(vault):
    rels = [str(n.path.relative_to(vault)) for n in iter_notes(vault)]
    assert rels == [
        "processes/no-front-matter.md",
        "projects/new-ledger.md",
        "systems/billing-api.md",
    ]


def test_list_filters(vault):
    out = kb(vault, "list", "--tag", "payments", "--status", "planned")
    assert out.returncode == 0, out.stderr
    assert "projects/new-ledger.md" in out.stdout
    assert "billing-api" not in out.stdout

    out = kb(vault, "list", "--repo", "acme/billing")
    assert out.stdout.splitlines()[0].startswith("systems/billing-api.md")


def test_new_fills_template(vault):
    out = kb(vault, "new", "system", "auth-service", "--title", "Auth Service")
    assert out.returncode == 0, out.stderr
    path = Path(out.stdout.strip())
    assert path == vault / "systems" / "auth-service.md"
    text = path.read_text()
    assert "# Auth Service" in text
    assert f"updated: {dt.date.today().isoformat()}" in text

    again = kb(vault, "new", "system", "auth-service")
    assert again.returncode != 0
    assert "already exists" in again.stderr


def test_new_rejects_bad_names(vault):
    out = kb(vault, "new", "system", "Auth Service")
    assert out.returncode != 0
    assert "kebab-case" in out.stderr


GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env={**os.environ, **GIT_ENV},
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()


def commit(repo: Path, name: str) -> None:
    write(repo / "systems" / f"{name}.md", f"# {name}\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", f"add {name}")


@pytest.fixture
def kb_checkout(tmp_path: Path) -> tuple[Path, Path]:
    """A kb/ checkout on rtran-working with a bare origin, plus a second clone of origin."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(origin), str(other))
    commit(other, "seed")
    git(other, "push", "-q", "origin", "main")
    checkout = tmp_path / "kb"
    git(tmp_path, "clone", "-q", str(origin), str(checkout))
    git(checkout, "switch", "-qc", "rtran-working")
    return checkout, other


def kb_push(checkout: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **GIT_ENV, "KB_DIR": str(checkout)}
    return subprocess.run(
        [sys.executable, "-m", "ws.kb.notes", "push"], env=env, text=True, capture_output=True
    )


def test_push_fast_forwards_main(kb_checkout):
    checkout, _ = kb_checkout
    commit(checkout, "a")
    out = kb_push(checkout)
    assert out.returncode == 0, out.stderr
    assert "Pushed 1 commit(s)" in out.stdout
    assert git(checkout, "rev-parse", "origin/main") == git(checkout, "rev-parse", "HEAD")
    assert "Nothing to push" in kb_push(checkout).stdout


def test_push_rebases_onto_changes_made_elsewhere(kb_checkout):
    checkout, other = kb_checkout
    commit(other, "from-elsewhere")
    git(other, "push", "-q", "origin", "main")
    commit(checkout, "local")
    out = kb_push(checkout)
    assert out.returncode == 0, out.stderr
    log = git(checkout, "log", "--format=%s", "origin/main").splitlines()
    assert log[:2] == ["add local", "add from-elsewhere"]


def test_push_refuses_uncommitted_changes(kb_checkout):
    checkout, _ = kb_checkout
    (checkout / "systems" / "seed.md").write_text("changed\n")
    out = kb_push(checkout)
    assert out.returncode != 0
    assert "uncommitted changes" in out.stderr


def test_claude_memory_dir_matches_claude_code_naming(tmp_path: Path) -> None:
    from ws.kb.notes import claude_memory_dir

    got = claude_memory_dir(Path("/home/me/my_workspace"), tmp_path)
    assert got == tmp_path / "projects" / "-home-me-my-workspace" / "memory"


def test_link_memory_moves_files_and_links(tmp_path: Path) -> None:
    from ws.kb.notes import claude_memory_dir, link_memory

    ws, kb, home = tmp_path / "ws", tmp_path / "ws" / "kb", tmp_path / "claude"
    kb.mkdir(parents=True)
    mem = claude_memory_dir(ws, home)
    write(mem / "MEMORY.md", "- [a](a.md)\n")
    write(mem / "a.md", "fact\n")

    out = link_memory(ws, kb, home)

    assert out.startswith("linked:")
    assert mem.is_symlink() and mem.resolve() == (kb / "agent-memory").resolve()
    assert (kb / "agent-memory" / "a.md").read_text() == "fact\n"
    assert [p.name for p in mem.parent.glob("memory.bak-*")]
    assert link_memory(ws, kb, home).startswith("already linked:")


def test_link_memory_new_machine_without_memory(tmp_path: Path) -> None:
    from ws.kb.notes import claude_memory_dir, link_memory

    ws, kb, home = tmp_path / "ws", tmp_path / "ws" / "kb", tmp_path / "claude"
    write(kb / "agent-memory" / "MEMORY.md", "- [a](a.md)\n")

    link_memory(ws, kb, home)

    assert (claude_memory_dir(ws, home) / "MEMORY.md").read_text() == "- [a](a.md)\n"


def test_link_memory_refuses_a_clash(tmp_path: Path) -> None:
    from ws.kb.notes import claude_memory_dir, link_memory

    ws, kb, home = tmp_path / "ws", tmp_path / "ws" / "kb", tmp_path / "claude"
    write(kb / "agent-memory" / "a.md", "kb version\n")
    write(claude_memory_dir(ws, home) / "a.md", "local version\n")

    with pytest.raises(SystemExit, match="a.md"):
        link_memory(ws, kb, home)
    assert not claude_memory_dir(ws, home).is_symlink()
