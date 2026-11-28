# workspace

My personal workspace. Every Claude Code session starts from here. It holds my skills, scripts, and workflows. Every other repo I work on is cloned under `repos/`.

## Layout

| Path | What |
| --- | --- |
| `CLAUDE.md` | Instructions Claude loads in every session |
| `.claude/skills/` | Workspace skills / slash commands |
| `scripts/` | Helper scripts |
| `docs/` | Workflow notes |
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

## Scripts

| Script | Usage |
| --- | --- |
| `scripts/checkout-repo.sh` | `<owner/repo\|url> [worktree] [--branch B] [--base REF]`: clone or update the main checkout, optionally create a worktree. Prints the path to work in. |
| `scripts/remove-worktree.sh` | `<name> <worktree> [--delete-branch] [--force]`: remove a worktree. |
| `scripts/promote.py` | `list` / `start <name> <commit>...` / `sync`: promote working-branch commits to a PR branch. |

## Working on this repo

The local checkout stays on `rtran-working`, with one commit per change. `main` changes only through PRs:

```bash
scripts/promote.py list                         # what isn't on origin/main yet
scripts/promote.py start add-foo abc123 def456  # cherry-pick into repos/workspace/worktrees/add-foo
cd repos/workspace/worktrees/add-foo && git push -u origin add-foo && gh pr create --fill
scripts/promote.py sync                         # after squash merge: drop promoted commits, rebase onto origin/main
```

## Typical flow

```bash
scripts/checkout-repo.sh someorg/api                 # clone / update main checkout
scripts/checkout-repo.sh someorg/api fix-auth        # new branch fix-auth in a worktree
cd repos/api/worktrees/fix-auth                      # ... work, commit, push, PR ...
scripts/remove-worktree.sh api fix-auth --delete-branch
```
