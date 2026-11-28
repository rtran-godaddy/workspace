# Personal workspace

Every Claude session starts here. This repo holds my shared tooling: skills, scripts, and workflow docs. All the other repos I work on live under `repos/`. Knowledge about the systems I build lives in `kb/`.

**This repo is public.** Only generic tooling goes in it. Anything about specific systems, employers, internal processes, hosts, or plans goes in `kb/` (a private repo). Never commit secrets anywhere.

## Layout

```
.claude/skills/     skills available in every session started here (slash commands too)
Makefile            CLI entry point: every repeatable command is a make target
pyproject.toml      uv project (deps, entry points, pytest/ruff config); uv.lock pins it
src/ws/             Python tooling (the `ws` package)
tests/              pytest suite, mirroring src/ws/ (tests/<area>/test_<module>.py)
scripts/            thin bash wrappers around git (called by make)
docs/               workflow notes (generic only; this repo is public)
kb/                 private knowledge base repo / Obsidian vault (gitignored here; see below)
repos/              cloned repos (gitignored, never committed here)
  <name>/           main checkout, default branch only
    worktrees/
      <worktree>/   git worktree for one piece of work
```

## Rules for repos/

- `repos/<name>/` stays on the default branch with no local edits. Use it only for reading. `make checkout` fast-forwards it.
- All changes happen in a worktree at `repos/<name>/worktrees/<worktree>/`. Create one with the `checkout-repo` skill (`make checkout REPO=<repo> WT=<worktree>`). Don't run `git clone` or `git worktree add` by hand.
- Run git, builds, and tests for a task from inside that task's worktree. Each repo under `repos/` has its own conventions, so read its CLAUDE.md/README before changing it.
- Before working on a repo, check the knowledge base for notes on it (`make kb-list REPO=owner/name`, see the `kb` skill).
- Nothing under `repos/` is committed to this workspace repo.
- Remove finished worktrees with `make remove-worktree`, after confirming with me.

## Knowledge base (kb/)

- `kb/` is a checkout of the private `kb` repo and an Obsidian vault: system docs, processes/runbooks, planned code projects, and decisions. It's for coding work; personal and day-to-day notes go in Notion. Set it up with `make kb-setup`.
- Use the `kb` skill to look things up (`make kb-list`, grep) and to write back durable knowledge (`make kb-new`). `kb/CLAUDE.md` has the note conventions.
- `kb/` follows the same working-branch flow as this repo (below): it stays on `rtran-working` with one commit per change, and gets promoted with `IN=kb` (`make promote-list IN=kb`, etc.), with PR worktrees at `repos/kb/worktrees/<name>`.

## Changing this workspace repo

This repo (and `kb/`) is the exception to the worktree flow above:

- This checkout always stays on the local branch `rtran-working`. Never switch it to `main`, and never commit to `main` here.
- Make each change as its own commit on `rtran-working`, small and self-contained, with a clear message, so it can be cherry-picked on its own. Don't batch unrelated changes into one commit.
- `rtran-working` is local only and always the newest state. The remote `main` only gets commits we're sure of, through PRs.
- To promote commits, use the `promote` skill (`make promote-list` / `promote-start` / `promote-sync`, plus `IN=kb` for the knowledge base). It cherry-picks the chosen commits into `repos/workspace/worktrees/<name>` (a clone of this repo), and from there we push and open a PR. PRs are squash-merged. After a merge, `make promote-sync` drops the promoted commits from `rtran-working` and rebases the rest onto `origin/main`.

## Tooling: make -> uv -> Python

- Run every repeatable process as a make target (`make help` lists them). Make calls `uv run ...`, which runs the Python in `src/ws/` (or a thin bash wrapper in `scripts/`).
- uv owns the environment: dependencies go in `pyproject.toml` (`uv add <pkg>`, or `uv add --dev <pkg>` for dev tools) and are pinned in `uv.lock`. Never use pip, requirements.txt or a hand-made venv. `make setup` (`uv sync`) builds `.venv`.
- Secrets and local settings go in `.env` (gitignored). Make passes it to `uv run --env-file .env` when it exists.
- Running Python directly, e.g. `uv run python -m ws.git.promote ...` or `uv run pytest -k ...`, is for testing and debugging only. A command that becomes routine gets a make target.
- Before promoting, run `make lint` and `make test`. Use `make fmt` to fix formatting.

## Adding to the workspace

- New skill: `.claude/skills/<skill-name>/SKILL.md`.
- New command: put the code in a module under the subpackage for its area, `src/ws/<area>/` (e.g. `ws/git/` for git workflows; create a new area when none fits), add a `[project.scripts]` entry point in `pyproject.toml` if it's a CLI, add tests at the mirrored path (`src/ws/<area>/x.py` -> `tests/<area>/test_x.py`; shared fixtures for an area go in `tests/<area>/conftest.py`), and expose it through a make target with a `## description` (it then shows up in `make help`). List it in README.md.
- Language: write new tooling in Python. Rust may be added later. Bash is OK only for thin wrappers that are mostly git/CLI calls (like `scripts/checkout-repo.sh` / `scripts/remove-worktree.sh`). Once a bash script grows real logic, rewrite it in Python.
