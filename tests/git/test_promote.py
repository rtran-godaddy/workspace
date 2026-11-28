"""Tests for ws.git.promote against throwaway git repos (no network)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from ws.git.promote import drop_todo

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, **GIT_ENV}
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, text=True, capture_output=True, check=True
    ).stdout.strip()


def commit_file(repo: Path, name: str) -> str:
    (repo / f"{name}.txt").write_text(name + "\n")
    git(repo, "add", f"{name}.txt")
    git(repo, "commit", "-qm", f"add {name}")
    return git(repo, "rev-parse", "HEAD")


def promote(ws: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **GIT_ENV, "WS_ROOT": str(ws)}
    return subprocess.run(
        [sys.executable, "-m", "ws.git.promote", *args],
        cwd=ws,
        env=env,
        text=True,
        capture_output=True,
    )


@pytest.fixture
def workspace(tmp_path: Path) -> tuple[Path, Path]:
    """A workspace clone on rtran-working, with a bare stand-in origin."""
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "init", "-q", "-b", "main", str(seed))
    commit_file(seed, "base")
    git(seed, "push", "-q", str(origin), "main")

    ws = tmp_path / "ws"
    git(tmp_path, "clone", "-q", str(origin), str(ws))
    git(ws, "switch", "-qc", "rtran-working")
    return ws, origin


def squash_merge(tmp_path: Path, origin: Path, pr: int, picks: list[str], ws: Path) -> None:
    """Simulate GitHub: PR branch of cherry-picks, kept at refs/pull/N/head, squashed onto main."""
    gh = tmp_path / f"gh-{pr}"
    git(tmp_path, "clone", "-q", str(origin), str(gh))
    git(gh, "fetch", "-q", str(ws), "rtran-working")
    git(gh, "switch", "-qc", f"pr-{pr}")
    for sha in picks:
        git(gh, "cherry-pick", sha)
    git(gh, "push", "-q", "origin", f"pr-{pr}:refs/pull/{pr}/head")
    git(gh, "switch", "-q", "main")
    git(gh, "merge", "-q", "--squash", f"pr-{pr}")
    git(gh, "commit", "-qm", f"Squash PR (#{pr})")
    git(gh, "push", "-q", "origin", "main")


def subjects(ws: Path) -> list[str]:
    return git(ws, "log", "--reverse", "--format=%s", "origin/main..rtran-working").splitlines()


def test_sync_drops_squash_merged_commits(workspace, tmp_path):
    ws, origin = workspace
    a = commit_file(ws, "a")
    commit_file(ws, "b")
    d = commit_file(ws, "d")
    squash_merge(tmp_path, origin, 1, [a, d], ws)
    commit_file(ws, "e")

    result = promote(ws, "sync", "--pr", "1")
    assert result.returncode == 0, result.stderr
    assert "2 commit(s) now upstream, 2 still unpromoted" in result.stdout
    assert subjects(ws) == ["add b", "add e"]
    for name in "abde":
        assert (ws / f"{name}.txt").exists()

    # Running again changes nothing.
    again = promote(ws, "sync", "--pr", "1")
    assert again.returncode == 0, again.stderr
    assert subjects(ws) == ["add b", "add e"]


def test_sync_without_merged_prs_keeps_everything(workspace):
    ws, _ = workspace
    commit_file(ws, "a")
    result = promote(ws, "sync", "--pr", "999")
    # Unknown PR ref can't be fetched; sync must fail loudly, not drop anything.
    assert result.returncode != 0
    assert subjects(ws) == ["add a"]


def test_sync_refuses_off_working_branch(workspace):
    ws, _ = workspace
    git(ws, "switch", "-q", "main")
    result = promote(ws, "sync", "--pr", "1")
    assert result.returncode != 0
    assert "not on rtran-working" in result.stderr


def test_list_shows_unpromoted(workspace):
    ws, _ = workspace
    commit_file(ws, "a")
    commit_file(ws, "b")
    result = promote(ws, "list")
    assert result.returncode == 0, result.stderr
    assert [line.split(" ", 1)[1] for line in result.stdout.splitlines()] == ["add a", "add b"]


def test_drop_todo_rewrites_only_listed_picks(tmp_path, monkeypatch):
    todo = tmp_path / "git-rebase-todo"
    todo.write_text("pick 1111111 keep me\npick 2222222 drop me\n# comment\n")
    monkeypatch.setenv("PROMOTE_DROP", "2222222abcdef 3333333")
    drop_todo(str(todo))
    assert todo.read_text() == "pick 1111111 keep me\ndrop 2222222 drop me\n# comment\n"


def test_checkout_option_targets_another_working_copy(workspace, tmp_path):
    ws, _ = workspace
    commit_file(ws, "a")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    # WS_ROOT points somewhere unrelated; --checkout picks the repo to promote from.
    env = {**os.environ, **GIT_ENV, "WS_ROOT": str(elsewhere)}
    result = subprocess.run(
        [sys.executable, "-m", "ws.git.promote", "--checkout", str(ws), "list"],
        cwd=elsewhere,
        env=env,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.split(" ", 1)[1].strip() == "add a"


def test_checkout_must_be_a_git_repo(tmp_path):
    result = promote(tmp_path, "--checkout", str(tmp_path), "list")
    assert result.returncode != 0
    assert "not a git checkout" in result.stderr
