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
    write(root / "CLAUDE.md", "# conventions\n")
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
