# Workspace command line. Repeatable processes go through these targets:
#   make -> uv run -> Python (src/ws) or a thin git wrapper (scripts/*.sh)
# Run `make` or `make help` to list targets.

SHELL := bash
.DEFAULT_GOAL := help

# Load .env into uv-run commands when present (.env is gitignored).
UV_RUN := uv run $(if $(wildcard .env),--env-file .env)

##@ Setup
.PHONY: setup
setup: ## Create/refresh the uv environment (.venv) from uv.lock
	uv sync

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

##@ Promote (this repo: rtran-working -> PR -> squash merge)
.PHONY: promote-list promote-start promote-sync
promote-list: ## Commits on rtran-working not yet on origin/main
	$(UV_RUN) promote list

promote-start: ## Cherry-pick commits into a PR worktree. NAME=branch COMMITS="sha sha ..."
	@test -n "$(NAME)" -a -n "$(COMMITS)" || { echo 'usage: make promote-start NAME=branch COMMITS="sha ..."'; exit 2; }
	$(UV_RUN) promote start "$(NAME)" $(COMMITS)

promote-sync: ## After a PR merges: drop promoted commits, rebase onto origin/main. [PR=N]
	$(UV_RUN) promote sync $(if $(PR),--pr $(PR))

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

##@ Help
.PHONY: help
help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"} \
	  /^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) } \
	  /^[a-zA-Z_-]+:.*##/ { printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
