# Developer commands for the HomeTeX client. Run `make help` for the list.
#
# `make run` serves the client with Vite and sends /api to the server's dev server
# (`make -C ../server run`), at HOMETEX_API.

HOMETEX_API ?= http://127.0.0.1:8000
STAMP := node_modules/.installed

.DEFAULT_GOAL := help
.PHONY: help install run build tests tests-unit tests-integration format lint clean

help: ## List the commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

$(STAMP): package.json package-lock.json
	npm ci --no-audit --no-fund
	@touch $@

install: $(STAMP) ## Install the npm dependencies

run: $(STAMP) ## Run the Vite dev server, with /api sent to HOMETEX_API
	HOMETEX_API=$(HOMETEX_API) npm run dev

build: $(STAMP) ## Build the client into dist/
	npm run build

tests: tests-unit tests-integration ## Run all tests

tests-unit: $(STAMP) ## Run the client unit tests (none yet)
	@echo "No client unit tests yet."

tests-integration: $(STAMP) ## Run the client integration tests (none yet)
	@echo "No client integration tests yet. The server's tests-integration builds this client into the web image."

format: $(STAMP) ## Fix lint and format issues with ESLint
	npm run lint:fix

lint: $(STAMP) ## Check lint and format rules with ESLint, as CI does
	npm run lint

clean: ## Remove node_modules and dist
	rm -rf node_modules dist
