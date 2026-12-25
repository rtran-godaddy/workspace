# Personal workspace

Every agent session starts here. This repo holds my shared tooling: skills, scripts, and the docs for using them. All the other repos I work on live under `repos/`. Knowledge about the systems I build lives in `kb/`.

**This repo is public.** Only generic tooling goes in it. Anything about specific systems, employers, internal processes, hosts, or plans goes in `kb/` (a private repo). Never commit secrets anywhere.

## Layout

```
AGENTS.md           instructions every agent loads (CLAUDE.md points here via @AGENTS.md)
.agents/skills/     skills available in every session started here (.claude/skills symlinks here)
.agents/hooks.json  Antigravity lifecycle hooks (mirrors .claude/settings.json)
Makefile            CLI entry point: every repeatable command is a make target
pyproject.toml      uv project (deps, entry points, pytest/ruff config); uv.lock pins it
src/ws/             Python tooling (the `ws` package)
tests/              pytest suite, mirroring src/ws/ (tests/<area>/test_<module>.py)
scripts/            thin wrappers around git and hooks (called by make and agent hooks)
kb/                 private knowledge base repo / Obsidian vault (gitignored here; see below)
repos/              cloned repos (gitignored, never committed here)
  <name>/           main checkout, default branch only
    worktrees/
      <worktree>/   git worktree for one piece of work
```

## Rules for repos/

- `repos/<name>/` stays on the default branch with no local edits. Use it only for reading. `make checkout` fast-forwards it.
- All changes happen in a worktree at `repos/<name>/worktrees/<worktree>/`. Create one with the `checkout-repo` skill (`make checkout REPO=<repo> WT=<worktree>`). Don't run `git clone` or `git worktree add` by hand.
- Run git, builds, and tests for a task from inside that task's worktree. Each repo under `repos/` has its own conventions, so read its `AGENTS.md`/`CLAUDE.md`/README before changing it.
- Before working on a repo, check the knowledge base for notes on it (`make kb-list REPO=owner/name`, see the `kb` skill).
- Nothing under `repos/` is committed to this workspace repo.
- Remove finished worktrees with `make remove-worktree`. An agent may remove one it created itself, with its local branch, without asking, once its PR is merged, the merge has all of its changes, and nothing in it is uncommitted or worth keeping (check ignored files too). Confirm with me for any other worktree, and before `FORCE=1`.

## Running repo commands from the workspace

- Each repo's own Makefile is the source of truth for its commands and works standalone (`cd` into a checkout and run `make`).
- From the workspace root, `make run REPO=<name> CMD="..."` runs a command in that repo's own uv environment (`repo-run`, `src/ws/repos/run.py`). It defaults to the main checkout (read-only, `uv run --frozen`). `WT=<worktree>` targets a worktree, which is for testing work in progress.
- A repo can ship `ws.mk` with shortcut targets that call `$(call repo_run,<name>,<command>)` (fixed command text) or `$(call repo_run_args,<name>,<command>)` (appends the user's `ARGS=`). User text (`CMD`, `ARGS`) travels raw through the environment and `sh -c` parses it once, so quotes, `$` and newlines work like in a terminal. Never splice `$(ARGS)`/`$(CMD)` into a recipe. The workspace includes it only for repos listed in `WS_INCLUDE_REPOS` in `local.mk` (gitignored), because an included makefile runs code on every `make` call. Never allowlist a repo you don't control. Repo-specific targets go in that repo's `ws.mk`, never in this public Makefile.
- `ws.mk` and the shortcuts both come from the main checkout. `WT=` only picks where a command runs, never which `ws.mk` is included. To try a worktree's new `ws.mk` targets or hooks, include it explicitly: `make -f Makefile -f repos/<name>/worktrees/<wt>/ws.mk <target> WT=<wt>`.
- After a repo PR merges, fast-forward its main checkout (`git -C repos/<name> pull --ff-only`, or `make checkout`). Until then, shortcuts and session-start hooks keep running the old code.
- Session-start hook: `.claude/settings.json` (Claude Code) and `.agents/hooks.json` (Antigravity) run `make -s -i session-start` when a session starts (or after `/clear`), and its output becomes session context. A repo's `ws.mk` can extend it with a double-colon rule (`session-start::` with recipe `-@$(call repo_run,<name>,<command>)`). The command must be quick (the hook times out after 20s), read-only, silent when there's nothing to say, and print a line or two at most. Failures never block the session.
- All credentials live in one place: the workspace `.env`. Don't create `.env` files under `repos/`. `repo_run` loads the workspace `.env` only for allowlisted repos (`WS_INCLUDE_REPOS`). Other repos run with no env file, so third-party code never sees secrets. Name variables after their service (`NOTION_TOKEN`, not `TOKEN`), since every allowlisted repo sees all of them.

## Knowledge base (kb/)

- `kb/` is a checkout of the private `kb` repo and an Obsidian vault: system docs, processes/runbooks, planned code projects, and decisions. It's for coding work; personal and day-to-day notes go in Notion. Set it up with `make kb-setup`.
- Use the `kb` skill to look things up (`make kb-list`, grep) and to write back durable knowledge (`make kb-new`). `kb/AGENTS.md` has the note conventions.
- `kb/` stays on `rtran-working` with one commit per change, like this repo, but it has no PRs: `make kb-push` pushes its commits straight to `main`. Push after each commit.
- Claude Code's auto-memory for this workspace lives in `kb/agent-memory/` (it is about my own projects, so it stays out of this public repo). `make kb-memory-link` points Claude's memory folder there; run it once per machine after `make kb-setup`. Commit and push memory changes like any kb change.

## Changing this workspace repo

This repo is the exception to the worktree flow above:

- This checkout always stays on the local branch `rtran-working`. Never switch it to `main`, and never commit to `main` here.
- Make each change as its own commit on `rtran-working`, small and self-contained, with a clear message, so it can be cherry-picked on its own. Don't batch unrelated changes into one commit.
- `rtran-working` is local only and always the newest state. The remote `main` only gets commits we're sure of, through PRs.
- To promote commits, use the `promote` skill (`make promote-list` / `promote-start` / `promote-sync`). It cherry-picks the chosen commits into `repos/workspace/worktrees/<name>` (a clone of this repo), and from there we push and open a PR. PRs are squash-merged. After a merge, `make promote-sync` drops the promoted commits from `rtran-working` and rebases the rest onto `origin/main`.

## Tooling: make -> uv -> Python

- Run every repeatable process as a make target (`make help` lists them). Make calls `uv run ...`, which runs the Python in `src/ws/` (or a thin bash wrapper in `scripts/`).
- uv owns the environment: dependencies go in `pyproject.toml` (`uv add <pkg>`, or `uv add --dev <pkg>` for dev tools) and are pinned in `uv.lock`. Never use pip, requirements.txt or a hand-made venv. `make setup` (`uv sync`) builds `.venv`.
- Secrets and local settings go in `.env` (gitignored), the only credentials file in the workspace. Make passes it to `uv run --env-file .env` when it exists. Use plain `KEY=value` lines (uv's parser rejects uppercase `EXPORT`).
- Running Python directly, e.g. `uv run python -m ws.git.promote ...` or `uv run pytest -k ...`, is for testing and debugging only. A command that becomes routine gets a make target.
- Start any job that runs longer than about 10 minutes or uses more than 2 cores (training, matches) with `make heavy-run`, never with plain `systemd-run`, `nohup` or `&`. Measure a short run first to know its cores and memory, and say how long it should take. It refuses or waits when the PC has no room.
- Before promoting, run `make lint` and `make test`. Use `make fmt` to fix formatting.

## Adding to the workspace

- New skill: `.agents/skills/<skill-name>/SKILL.md` (`.claude/skills` symlinks to `.agents/skills`, so every agent sees it).
- New command: put the code in a module under the subpackage for its area, `src/ws/<area>/` (e.g. `ws/git/` for git workflows; create a new area when none fits), add a `[project.scripts]` entry point in `pyproject.toml` if it's a CLI, add tests at the mirrored path (`src/ws/<area>/x.py` -> `tests/<area>/test_x.py`; shared fixtures for an area go in `tests/<area>/conftest.py`), and expose it through a make target with a `## description` (it then shows up in `make help`). List it in README.md.
- Language: write new tooling in Python. Rust may be added later. Bash is OK only for thin wrappers that are mostly git/CLI calls (like `scripts/checkout-repo.sh` / `scripts/remove-worktree.sh`). Once a bash script grows real logic, rewrite it in Python.
