# Developer commands for the HomeTeX server. Run `make help` for the list.
#
# Python dependencies go into a local virtualenv (.venv), created on first use.
# `make run` keeps its database and secret key in .data/, never in /data.

PYTHON ?= python3
VENV ?= .venv
RUFF_VERSION ?= 0.14.14

BIN := $(VENV)/bin
STAMP := $(VENV)/.installed
DATA ?= $(CURDIR)/.data
HOST ?= 127.0.0.1
PORT ?= 8000

# Integration tests run the real Docker stack under a project name of their own,
# so `down -v` can never touch the volumes of a HomeTeX you use.
TEST_PROJECT ?= hometex-test
TEST_PORT ?= 18787
TEST_PASSWORD ?= local-test-password-not-a-secret-0000
COMPOSE := docker compose --project-directory .. -f ../compose.yaml

.DEFAULT_GOAL := help
.PHONY: help install run tests tests-unit tests-integration format lint clean

help: ## List the commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

$(STAMP): requirements.txt
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --quiet --upgrade pip
	$(BIN)/pip install --quiet -r requirements.txt "ruff==$(RUFF_VERSION)"
	@touch $@

install: $(STAMP) ## Create .venv and install the dependencies and Ruff

run: $(STAMP) ## Run the Django dev server on HOST:PORT (first run needs HOMETEX_PASSWORD, 20+ characters)
	mkdir -p $(DATA)/spool
	HOMETEX_DATA=$(DATA) $(BIN)/python manage.py migrate --noinput
	HOMETEX_DATA=$(DATA) $(BIN)/python manage.py bootstrap
	HOMETEX_DATA=$(DATA) HOMETEX_SPOOL=$(DATA)/spool HOMETEX_STATIC=$(CURDIR)/../client/dist \
		$(BIN)/python manage.py runserver $(HOST):$(PORT)

tests: tests-unit tests-integration ## Run all tests

tests-unit: $(STAMP) ## Run the Django, DRF and validator tests
	@tmp=$$(mktemp -d) && trap 'rm -rf "$$tmp"' EXIT && \
		HOMETEX_DATA="$$tmp" HOMETEX_LOG_LEVEL=CRITICAL $(BIN)/python manage.py test -v 2

tests-integration: ## Build and start the Docker stack, run the Tectonic and smoke tests, restart, check persistence
	@export COMPOSE_PROJECT_NAME=$(TEST_PROJECT) HOMETEX_PORT=$(TEST_PORT) HOMETEX_PASSWORD=$(TEST_PASSWORD) \
		HOMETEX_TEST_URL=http://127.0.0.1:$(TEST_PORT); \
	trap 'status=$$?; [ $$status -eq 0 ] || $(COMPOSE) logs --no-color; $(COMPOSE) down -v --remove-orphans; exit $$status' EXIT; \
	set -e; \
	$(COMPOSE) up -d --build --wait; \
	docker run --rm --read-only --network none --user 10001:10001 --cap-drop ALL \
		--tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m -w /app \
		-v "$(CURDIR)/test_worker.py:/app/test_worker.py:ro" \
		$(TEST_PROJECT)-compiler python -m unittest -v test_worker; \
	../.github/scripts/wait-for-hometex.sh; \
	$(PYTHON) smoke.py; \
	$(COMPOSE) restart; \
	../.github/scripts/wait-for-hometex.sh; \
	$(PYTHON) smoke.py --check-persisted

format: $(STAMP) ## Sort imports and format the code with Ruff
	$(BIN)/ruff check --select I --fix .
	$(BIN)/ruff format .

lint: $(STAMP) ## Check lint rules and formatting with Ruff, as CI does
	$(BIN)/ruff check .
	$(BIN)/ruff format --check --diff .

clean: ## Remove .venv and the dev server's .data
	rm -rf $(VENV) $(DATA)
