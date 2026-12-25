# workspace

My personal workspace. Every agent session starts from here. It holds my skills, scripts, and workflows. Every other repo I work on is cloned under `repos/`.

## Layout

| Path | What |
| --- | --- |
| `AGENTS.md` | Instructions every agent loads (`CLAUDE.md` points here via `@AGENTS.md`) |
| `.agents/skills/` | Workspace skills / slash commands (`.claude/skills` symlinks here) |
| `.agents/hooks.json` | Antigravity lifecycle hooks (mirrors `.claude/settings.json`) |
| `Makefile` | Every repeatable command (`make help`) |
| `pyproject.toml`, `uv.lock` | uv project: Python version, dependencies, entry points, tool config |
| `src/ws/` | Python tooling |
| `tests/` | pytest suite |
| `scripts/` | Thin bash wrappers around git |
| `kb/` | Private knowledge base repo / Obsidian vault (gitignored here; `make kb-setup`) |
| `repos/` | Cloned repos (gitignored) |

### repos/

```
repos/REPO1/                     main checkout, default branch only, read-only
repos/REPO1/worktrees/WORKTREE1  worktree, where changes are made
```

`worktrees/` sits inside each main checkout. It's hidden from that checkout's `git status` through `.git/info/exclude`.

## Skills

| Skill | What it does |
| --- | --- |
| `/checkout-repo` | Clone a repo into `repos/` and/or create a worktree to work in; clean up afterwards |
| `/promote` | Cherry-pick commits from `rtran-working` into a PR branch for this repo; sync after merge |
| `/kb` | Look up and write notes in the knowledge base |

## Commands

Everything runs through make, which calls uv, which runs the Python. Run `make` for the full list.

| Target | What it does |
| --- | --- |
| `make setup` | Build `.venv` from `uv.lock` (`uv sync`) and enable `scripts/hooks` (a pre-push hook that keeps `rtran-working` off the remote) |
| `make checkout REPO=owner/name [WT=name] [BRANCH=b] [BASE=ref]` | Clone or update `repos/<name>`, optionally create a worktree |
| `make remove-worktree REPO=name WT=name [DELETE_BRANCH=1] [FORCE=1]` | Remove a worktree |
| `make worktrees` | List repos and their worktrees |
| `make run REPO=name CMD="..." [WT=name]` | Run a command in a repo's own uv environment (main checkout by default) |
| `make promote-list` | Commits on `rtran-working` not yet on `origin/main` |
| `make promote-start NAME=branch COMMITS="sha ..."` | Cherry-pick commits into a PR worktree |
| `make promote-sync [PR=N]` | After a squash merge: drop promoted commits, rebase onto `origin/main` |
| `make kb-setup` | Clone the private knowledge base into `kb/` on `rtran-working` |
| `make kb-list [TYPE=] [STATUS=] [TAG=] [REPO=]` | List knowledge base notes, filtered by front matter |
| `make kb-new TYPE=system NAME=billing-api [TITLE=...]` | New note from a template |
| `make kb-push` | Push `kb/` commits straight to `main` (no PRs for the knowledge base) |
| `make kb-memory-link` | Keep Claude Code's memory for this workspace in `kb/agent-memory/` (a symlink), so it is private, versioned and moves with the kb |
| `make heavy-run NAME=x CORES=n MEMORY=mb CMD="..." [MINUTES=n] [WAIT=1]` | Start a long job (training, matches) only if the PC has room, capped at the cores and memory it states |
| `make heavy-status` | Running heavy jobs and the room left |
| `make session-start` | Print allowlisted repos' session-start notes (run by the SessionStart hooks) |
| `make test` / `make lint` / `make fmt` | pytest / ruff check + format check / auto-fix |

`.env` (gitignored) is loaded into `uv run` when it exists; start it from `.env.example`, which lists the variable names. Add dependencies with `uv add`, never pip.

## Repo shortcuts

Run a repo's commands from the workspace root without `cd`:

```bash
make run REPO=my-tool CMD="my-tool status"            # main checkout (read-only, uv --frozen)
make run REPO=my-tool WT=fix-x CMD="make test"        # a worktree, for testing work in progress
make run REPO=my-tool CMD="my-tool note 'it'\''s ok'"   # CMD is parsed once, like a line typed in a shell
```

`CMD` reaches the repo's environment raw (make never expands or re-quotes it) and `sh -c` parses it once, so quotes, `$` and multi-line commands behave as they would in a terminal.

For commands you use often, the repo can ship a `ws.mk` (committed in that repo) with shortcut targets:

```make
##@ my-tool
tool-status: ## Show status
	$(call repo_run,my-tool,my-tool status)

tool: ## Run my-tool. ARGS="..."
	$(call repo_run_args,my-tool,my-tool)
```

`repo_run` takes fixed command text written by the target's author. To pass user input, use `repo_run_args`: it appends `ARGS="..."` parsed once by `sh -c`, the same way `make run` treats `CMD`. Never splice `$(ARGS)` or `$(CMD)` into a recipe; the recipe shell would re-parse the quotes.

Shortcut files are only loaded for repos you allowlist in `local.mk` (gitignored; start it from `local.mk.example`), since an included makefile can run code on every `make` call:

```make
WS_INCLUDE_REPOS := my-tool
```

Then `make tool-status` works from the workspace root, `make tool-status WT=fix-x` runs it against a worktree, and `make help` lists it. Credentials stay in the workspace `.env`, the only credentials file. Allowlisted repos get it loaded when run this way; other repos get no env file.

### Session-start notes

`.claude/settings.json` (Claude Code) and `.agents/hooks.json` (Antigravity, via `scripts/session-start-hook.py`) both run `make -s -i session-start` from the workspace root on session start. Whatever it prints is added to the new session's context, so a repo can surface a short reminder ("3 new items, run `make tool-sync`"). With no hooks it prints nothing.

An allowlisted repo adds a hook in its `ws.mk` with a double-colon rule, so every repo's recipe runs in turn:

```make
session-start::
	-@$(call repo_run,my-tool,my-tool status --brief)
```

Keep hooks quick (the whole hook is cancelled after 20 seconds), read-only, silent when there's nothing to say, and to a line or two. The leading `-` (and `-i` in the hook) keeps one failing repo from stopping the others, and the hook always exits 0, so it never blocks a session. Only stdout reaches the session (stderr is dropped); never print secrets to it.

## Working on this repo

The local checkout stays on `rtran-working`, with one commit per change. `main` changes only through PRs:

```bash
make promote-list                                    # what isn't on origin/main yet
make promote-start NAME=add-foo COMMITS="abc123 def456"   # cherry-pick into repos/workspace/worktrees/add-foo
cd repos/workspace/worktrees/add-foo && make setup test && git push -u origin add-foo && gh pr create --fill
make promote-sync                                    # after squash merge: drop promoted commits, rebase onto origin/main
```

## Typical flow

```bash
make checkout REPO=someorg/api                       # clone / update main checkout
make checkout REPO=someorg/api WT=fix-auth           # new branch fix-auth in a worktree
cd repos/api/worktrees/fix-auth                      # ... work, commit, push, PR ...
make remove-worktree REPO=api WT=fix-auth DELETE_BRANCH=1
```
