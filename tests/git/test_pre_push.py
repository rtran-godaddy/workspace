import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / "scripts" / "hooks" / "pre-push"


def git(cwd, *args, check=True):
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    """A checkout on rtran-working with the hook enabled and a bare remote as origin."""
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    git(tmp_path, "init", "--quiet", "--bare", str(remote))
    git(tmp_path, "init", "--quiet", "--initial-branch=rtran-working", str(work))
    git(work, "config", "user.name", "t")
    git(work, "config", "user.email", "t@example.com")
    git(work, "commit", "--quiet", "--allow-empty", "-m", "one")
    git(work, "remote", "add", "origin", str(remote))
    hooks = work / "hooks"
    hooks.mkdir()
    shutil.copy(HOOK, hooks / "pre-push")
    git(work, "config", "core.hooksPath", "hooks")
    return work


def remote_branches(repo):
    return git(repo, "ls-remote", "--heads", "origin").stdout


@pytest.mark.parametrize(
    "refspec",
    ["HEAD", "rtran-working", "rtran-working:main", "HEAD:feature", "HEAD:rtran-working"],
)
def test_rtran_working_is_not_pushed(repo, refspec):
    pushed = git(repo, "push", "origin", refspec, check=False)

    assert pushed.returncode != 0
    assert "local only" in pushed.stderr
    assert remote_branches(repo) == ""


def test_other_branches_push_but_not_onto_rtran_working(repo):
    git(repo, "switch", "--quiet", "-c", "feature")

    git(repo, "push", "--quiet", "origin", "HEAD")
    assert "refs/heads/feature" in remote_branches(repo)

    pushed = git(repo, "push", "origin", "feature:rtran-working", check=False)
    assert pushed.returncode != 0


def test_a_stray_remote_branch_can_be_deleted(repo):
    git(repo, "push", "--quiet", "--no-verify", "origin", "rtran-working")

    git(repo, "push", "--quiet", "origin", "--delete", "rtran-working")

    assert remote_branches(repo) == ""
