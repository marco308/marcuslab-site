# marcuslab-site — static single-page site (no build step).
# Served as plain HTML on GitHub Pages under marcuslab.uk.

PORT ?= 8000
URL  := http://localhost:$(PORT)

.DEFAULT_GOAL := help

.PHONY: help serve open status clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

serve: ## Preview the site locally (PORT=8000)
	@python3 tools/serve.py $(PORT)

open: ## Open the local site in the default browser
	@open $(URL)

status: ## Show git status
	@git status -s

clean: ## Remove macOS/editor cruft
	@find . -name '.DS_Store' -delete
	@echo "Cleaned."
