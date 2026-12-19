PY := .venv/bin/python
MANAGE := $(PY) manage.py

.PHONY: help install services dev migrate test e2e lint format check seed assets prune image

help:            ## Show targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install:         ## Create venv and install pinned dev dependencies
	python3 -m venv .venv
	.venv/bin/pip install -q --upgrade pip pip-tools
	.venv/bin/pip-sync requirements/dev.txt
	npm ci
	mkdir -p var/staticfiles var/ephemeris var/geonames

services:        ## Start Postgres, Valkey and Mailpit
	docker compose up -d

migrate:         ## Apply migrations
	$(MANAGE) migrate

seed:            ## Download ephemeris, seed themes, legal docs and knowledge base
	$(MANAGE) fetch_ephemeris
	$(MANAGE) seed_themes
	$(MANAGE) seed_legal
	$(MANAGE) seed_hd_kb
	$(MANAGE) seed_astro_kb

assets:          ## Build CSS/JS once
	npm run build

dev: services migrate  ## Run the dev server (assets watcher runs via `npm run dev` in another shell)
	$(MANAGE) runserver

test:            ## Run the test suite (excluding browser e2e)
	.venv/bin/pytest -m "not e2e"

e2e:             ## Browser end-to-end tests (needs `npm run build` + `playwright install chromium-headless-shell`)
	.venv/bin/pytest -m e2e tests_e2e

lint:            ## Lint + import contracts + types
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .
	.venv/bin/lint-imports
	npx tsc --noEmit

format:          ## Auto-format
	.venv/bin/ruff check --fix .
	.venv/bin/ruff format .

check:           ## Django system checks + missing migrations
	$(MANAGE) check
	$(MANAGE) makemigrations --check --dry-run

prune:           ## Apply retention: purge deleted + unclaimed people/charts, then old activity (run daily)
	$(MANAGE) purge_deleted
	$(MANAGE) purge_unclaimed
	$(MANAGE) prune_activity

image:           ## Build the production Docker image
	docker build -t cosmocritica .
