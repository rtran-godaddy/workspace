# Workspace command line. Repeatable processes go through these targets:
#   make -> uv run -> Python (src/ws) or a thin git wrapper (scripts/*.sh)
# Run `make` or `make help` to list targets.

SHELL := bash
.DEFAULT_GOAL := help

# Load .env into uv-run commands when present (.env is gitignored).
UV_RUN := uv run $(if $(wildcard .env),--env-file .env)

# Private knowledge base repo, checked out at kb/ (gitignored here).
KB_REPO ?= rtran-godaddy/kb

# Per-repo shortcuts: repos/<name>/ws.mk is included only for repos allowlisted in
# local.mk (gitignored), e.g. `WS_INCLUDE_REPOS := notion-planner`. A cloned repo's
# ws.mk would otherwise run code on every make call. See README "Repo shortcuts".
-include local.mk
WS_INCLUDE_REPOS ?=

# Run a command in a repo's own uv environment. Main checkout by default; WT=<worktree> on
# the command line targets a worktree (testing). The workspace .env (the one place
# credentials live) is loaded only for allowlisted repos.
#   $(call repo_run,<name>,<command>)       fixed command text written by the target's author
#   $(call repo_run_args,<name>,<command>)  the same, plus the user's ARGS="..." appended
# User text (CMD, ARGS) never gets spliced into a recipe, where the recipe shell would
# re-parse its quotes. It travels raw (no make expansion either) in the environment as
# WS_CMD / WS_ARGS, and `sh -c` parses it exactly once, like a line typed in a terminal.
# So quotes, apostrophes, $ and newlines inside CMD/ARGS work as they would in a shell.
ifdef CMD
export WS_CMD := $(value CMD)
endif
ifdef ARGS
export WS_ARGS := $(value ARGS)
endif
REPO_RUN ?= uv run --quiet repo-run
repo_run_prefix = $(REPO_RUN) $(strip $(1)) $(if $(WT),--wt "$(WT)") \
	$(if $(filter $(strip $(1)),$(WS_INCLUDE_REPOS)),--with-env) --
repo_run = $(call repo_run_prefix,$(1)) $(2)
repo_run_args = $(call repo_run_prefix,$(1)) sh -c '$(strip $(2)) '"$$WS_ARGS"

# Working checkout for promote targets: the workspace by default, IN=<dir> for another working-branch checkout.
PROMOTE := $(UV_RUN) promote --checkout $(if $(IN),$(IN),.)

##@ Setup
.PHONY: setup
setup: ## Create/refresh .venv from uv.lock and enable the git hooks in scripts/hooks
	uv sync
	git config core.hooksPath scripts/hooks

##@ Repos (repos/<name>, worktrees in repos/<name>/worktrees/<wt>)
.PHONY: checkout remove-worktree worktrees
checkout: ## Clone/update a repo; optional worktree. REPO=owner/name [WT=name] [BRANCH=b] [BASE=ref]
	@test -n "$(REPO)" || { echo "usage: make checkout REPO=owner/name [WT=name] [BRANCH=b] [BASE=ref]"; exit 2; }
	scripts/checkout-repo.sh "$(REPO)" $(WT) $(if $(BRANCH),--branch "$(BRANCH)") $(if $(BASE),--base "$(BASE)")

remove-worktree: ## Remove a worktree. REPO=name WT=name [DELETE_BRANCH=1] [FORCE=1]
	@test -n "$(REPO)" -a -n "$(WT)" || { echo "usage: make remove-worktree REPO=name WT=name [DELETE_BRANCH=1] [FORCE=1]"; exit 2; }
	scripts/remove-worktree.sh "$(REPO)" "$(WT)" $(if $(DELETE_BRANCH),--delete-branch) $(if $(FORCE),--force)

worktrees: ## List every repo under repos/ and its worktrees
	@for d in repos/*/; do [ -d "$$d/.git" ] || continue; echo "== $$d"; git -C "$$d" worktree list; done

.PHONY: run
run: ## Run a command in a repo's uv env. REPO=name CMD="..." [WT=name]
	$(if $(and $(REPO),$(WS_CMD)),,$(error usage: make run REPO=name CMD="cmd args" [WT=name]))
	@$(call repo_run_prefix,$(REPO)) sh -c "$$WS_CMD"

##@ Promote (rtran-working -> PR -> squash merge)
.PHONY: promote-list promote-start promote-sync
promote-list: ## Commits on rtran-working not yet on origin/main. [IN=dir]
	$(PROMOTE) list

promote-start: ## Cherry-pick commits into a PR worktree. NAME=branch COMMITS="sha ..." [IN=dir]
	@test -n "$(NAME)" -a -n "$(COMMITS)" || { echo 'usage: make promote-start NAME=branch COMMITS="sha ..." [IN=dir]'; exit 2; }
	$(PROMOTE) start "$(NAME)" $(COMMITS)

promote-sync: ## After a PR merges: drop promoted commits, rebase onto origin/main. [PR=N] [IN=dir]
	$(PROMOTE) sync $(if $(PR),--pr $(PR))

##@ Knowledge base (kb/, private repo, Obsidian vault)
.PHONY: kb-setup kb-list kb-new kb-push kb-memory-link
kb-setup: ## Clone the knowledge base into kb/ and put it on rtran-working. [KB_REPO=owner/name]
	$(UV_RUN) kb setup --repo "$(KB_REPO)"

kb-list: ## List notes. [TYPE=system|process|project|decision] [STATUS=s] [TAG=t] [REPO=owner/name]
	@$(UV_RUN) kb list $(if $(TYPE),--type "$(TYPE)") $(if $(STATUS),--status "$(STATUS)") $(if $(TAG),--tag "$(TAG)") $(if $(REPO),--repo "$(REPO)")

kb-new: ## New note from a template. TYPE=system|process|project|decision NAME=kebab-name [TITLE="Title"]
	@test -n "$(TYPE)" -a -n "$(NAME)" || { echo 'usage: make kb-new TYPE=system NAME=billing-api [TITLE="Billing API"]'; exit 2; }
	@$(UV_RUN) kb new "$(TYPE)" "$(NAME)" $(if $(TITLE),--title "$(TITLE)")

kb-memory-link: ## Keep Claude Code's memory for this workspace in kb/agent-memory/ (symlink; safe to rerun)
	$(UV_RUN) kb memory-link

kb-push: ## Push kb/ commits straight to main (rebases onto origin/main first)
	@$(UV_RUN) kb push

##@ Development
.PHONY: test lint fmt
test: ## Run the test suite
	$(UV_RUN) pytest

lint: ## Lint and check formatting
	$(UV_RUN) ruff check .
	$(UV_RUN) ruff format --check .

fmt: ## Auto-fix lint and format
	$(UV_RUN) ruff check --fix .
	$(UV_RUN) ruff format .

##@ Heavy jobs (training, matches)
.PHONY: heavy-run heavy-status
heavy-run: ## Start a long job only if the PC has room. NAME=x CORES=n MEMORY=mb CMD="..." [MINUTES=n] [WAIT=1]
	@test -n "$(NAME)" -a -n "$(CORES)" -a -n "$(MEMORY)" -a -n "$$WS_CMD" || { echo 'usage: make heavy-run NAME=x CORES=n MEMORY=mb CMD="..." [MINUTES=n] [WAIT=1]'; exit 2; }
	@uv run --quiet heavy-job run "$(NAME)" --cores "$(CORES)" --memory "$(MEMORY)" $(if $(MINUTES),--minutes "$(MINUTES)") $(if $(WAIT),--wait) -- sh -c "$$WS_CMD"

heavy-status: ## Show running heavy jobs and the room left
	@uv run --quiet heavy-job status

##@ Session start
# SessionStart hooks (.claude/settings.json for Claude Code, .agents/hooks.json for Antigravity)
# run `make -s -i session-start` and add what it prints to the new session's context. An allowlisted
# repo's ws.mk can add its own recipe with another double-colon rule; each runs in turn, in include order:
#   session-start::
#   	-@$(call repo_run,<name>,<quick read-only command>)
# Hooks must be quick, read-only, silent when there's nothing to say, and print short lines.
# The leading `-` keeps one failing hook from stopping the others.
.PHONY: session-start
session-start:: ## Print short notes from allowlisted repos' session-start hooks
	@:

# Allowlisted repo shortcut files (each adds its own ##@ section to `make help`).
-include $(foreach r,$(WS_INCLUDE_REPOS),repos/$(r)/ws.mk)

##@ Help
.PHONY: help
help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"} \
	  /^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) } \
	  /^[a-zA-Z_-]+:.*##/ { printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
