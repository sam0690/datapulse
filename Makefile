# DataPulse. `make help` lists everything.
# Dev: Postgres, Redis, S3 and Mailpit in Docker Compose; API, worker and web run on the host with reload.
# Prod: everything in Docker Compose behind Cloudflare Tunnel and Caddy (infra/compose/docker-compose.prod.yml, env in .env.prod).

DEV  := docker compose -f infra/compose/docker-compose.yml
PROD := docker compose -f infra/compose/docker-compose.prod.yml --env-file .env.prod
RUN  := .run

.DEFAULT_GOAL := help
.PHONY: help dev dev-up dev-down dev-infra dev-infra-down dev-migrate dev-seed storage-check storage-cors dev-status dev-logs \
        dev-api dev-worker dev-web test lint ci ci-quick _ci-guard autodeploy-on autodeploy-off autodeploy-logs \
        prod-check prod-build prod-up prod-down prod-restart prod-ps prod-logs prod-migrate prod-storage-check prod-storage-cors prod-backup prod-restore-drill

help: ## this list
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[1m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---- dev -------------------------------------------------------------------------------------------------

dev: dev-up ## alias for dev-up

dev-up: dev-infra dev-migrate ## start everything for development (infra in Docker, api + worker + web in the background)
	@mkdir -p $(RUN)
	@$(MAKE) --no-print-directory _start NAME=api    DIR=apps/api CMD="uv run uvicorn app.main:app --port 8000 --reload"
	@$(MAKE) --no-print-directory _start NAME=worker DIR=apps/api CMD="uv run arq app.workers.settings.WorkerSettings"
	@$(MAKE) --no-print-directory _start NAME=web    DIR=apps/web CMD="pnpm dev --port 3000"
	@printf "\nweb http://localhost:3000   api http://localhost:8000/docs   mail http://localhost:8025   logs: make dev-logs\n"

dev-down: ## stop api, worker and web, then the Docker infra (data is kept)
	@for n in web worker api; do \
	  if [ -f $(RUN)/$$n.pid ]; then kill -- -$$(cat $(RUN)/$$n.pid) 2>/dev/null || kill $$(cat $(RUN)/$$n.pid) 2>/dev/null || true; rm -f $(RUN)/$$n.pid; echo "stopped $$n"; fi; \
	done
	@$(DEV) stop

dev-infra: ## Postgres, Redis, S3, Mailpit only
	$(DEV) up -d --wait postgres redis s3 mailpit

dev-infra-down: ## stop the Docker infra (keeps data)
	$(DEV) stop

dev-migrate: ## apply database migrations
	cd apps/api && uv run alembic upgrade head

dev-seed: ## demo users, pipelines, incidents and tasks (safe to repeat)
	cd apps/api && PYTHONPATH=. uv run python scripts/seed_demo.py

dev-api: ## run the API in the foreground
	cd apps/api && uv run uvicorn app.main:app --port 8000 --reload

dev-worker: ## run the worker in the foreground (notifications, PDF export, reminders)
	cd apps/api && uv run arq app.workers.settings.WorkerSettings

dev-web: ## run the web app in the foreground
	cd apps/web && pnpm dev --port 3000

storage-check: ## try the storage in .env like the app does (put, get, browser upload, CORS). ORIGIN=http://localhost:3000
	cd apps/api && uv run python -m app.cli storage-check $${ORIGIN:-http://localhost:3000}

storage-cors: ## allow browser uploads from ORIGIN (needed once per bucket on B2)
	cd apps/api && uv run python -m app.cli storage-cors $${ORIGIN:-http://localhost:3000}

dev-status: ## what is running
	@$(DEV) ps --format 'table {{.Name}}\t{{.Status}}'
	@for n in api worker web; do \
	  if [ -f $(RUN)/$$n.pid ] && kill -0 $$(cat $(RUN)/$$n.pid) 2>/dev/null; then echo "$$n: running (pid $$(cat $(RUN)/$$n.pid))"; else echo "$$n: stopped"; fi; \
	done

dev-logs: ## follow api, worker and web logs
	@tail -n 40 -F $(RUN)/api.log $(RUN)/worker.log $(RUN)/web.log

# start NAME in DIR with CMD, detached, logging to .run/NAME.log (skips if already running)
_start:
	@if [ -f $(RUN)/$(NAME).pid ] && kill -0 $$(cat $(RUN)/$(NAME).pid) 2>/dev/null; then echo "$(NAME): already running"; else \
	  cd $(DIR) && setsid sh -c 'echo $$$$ > $(CURDIR)/$(RUN)/$(NAME).pid; exec $(CMD)' < /dev/null > $(CURDIR)/$(RUN)/$(NAME).log 2>&1 & echo "$(NAME): started"; fi

test: ## API tests, then web typecheck, lint and unit tests (needs the dev infra)
	cd apps/api && uv run ruff check . && uv run mypy . && uv run pytest -q
	cd apps/web && pnpm typecheck && pnpm lint && pnpm test

ci: _ci-guard dev-infra ## everything the GitHub workflow runs, locally: lint, types, API tests, web build, Playwright
	cd apps/api && uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
	cd apps/web && pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm test
	cd apps/web && pnpm gen:api && git diff --exit-code lib/api/schema.d.ts || { echo "lib/api/schema.d.ts is out of date: run pnpm gen:api and commit it"; exit 1; }
	cd apps/web && pnpm build
	cd apps/web && pnpm e2e
	@printf "\nci passed\n"

ci-quick: dev-infra ## ci without the web build and Playwright (a few minutes faster)
	cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
	cd apps/web && pnpm lint && pnpm typecheck && pnpm test

# `pnpm build` and `pnpm dev` share apps/web/.next: building under a running dev server breaks it
_ci-guard:
	@if [ -f $(RUN)/web.pid ] && kill -0 $$(cat $(RUN)/web.pid) 2>/dev/null; then echo "The dev web server is running and shares .next with the build. Run make dev-down first."; exit 1; fi

lint: ## fast checks only
	cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run mypy .
	cd apps/web && pnpm typecheck && pnpm lint

# ---- prod ------------------------------------------------------------------------------------------------

prod-check: ## fail early if .env.prod is missing or still has blanks
	@test -f .env.prod || { echo ".env.prod not found: cp .env.prod.example .env.prod and fill it in"; exit 1; }
	@! grep -Eq '^(TUNNEL_TOKEN|JWT_SECRET|STORAGE_ACCESS_KEY_ID|STORAGE_SECRET_ACCESS_KEY|STORAGE_BUCKET_ATTACHMENTS|STORAGE_BUCKET_EXPORTS|STORAGE_PUBLIC_ORIGIN|POSTGRES_PASSWORD)=$$' .env.prod || { echo ".env.prod has empty required values"; exit 1; }
	@! grep -q '^POSTGRES_PASSWORD=change-me' .env.prod || { echo "POSTGRES_PASSWORD is still the example value"; exit 1; }

prod-build: prod-check ## build the api and web images
	$(PROD) build

prod-up: prod-check ## build and start production (migrations run first, automatically)
	$(PROD) up -d --build
	@$(PROD) ps

AGENT := $(HOME)/Library/LaunchAgents/com.datapulse.autodeploy.plist

autodeploy-on: prod-check ## Mac only: deploy every main commit that passes CI, checked every 2 minutes
	@test "$$(uname)" = Darwin || { echo "run this on the production Mac"; exit 1; }
	@mkdir -p $(RUN) $(dir $(AGENT))
	@sed -e 's|@REPO@|$(CURDIR)|g' infra/launchd/autodeploy.plist > $(AGENT)
	@launchctl bootout gui/$$(id -u) $(AGENT) 2>/dev/null || true
	launchctl bootstrap gui/$$(id -u) $(AGENT)
	@echo "on. Log: make autodeploy-logs"

autodeploy-off: ## Mac only: stop deploying automatically
	launchctl bootout gui/$$(id -u) $(AGENT)
	rm -f $(AGENT)

autodeploy-logs: ## follow the automatic deploy log
	tail -n 50 -f $(RUN)/autodeploy.log

prod-down: ## stop production (data volumes are kept)
	$(PROD) down

prod-restart: prod-check ## restart api, worker and web without touching the database
	$(PROD) restart api worker web

prod-ps: ## production service status
	$(PROD) ps

prod-logs: ## follow production logs (S=api to pick a service)
	$(PROD) logs -f --tail 100 $(S)

prod-migrate: prod-check ## run migrations on their own
	$(PROD) run --rm migrate

prod-storage-check: prod-check ## check B2 from inside the production api container
	$(PROD) run --rm --no-deps api python -m app.cli storage-check https://$$(grep ^DOMAIN= .env.prod | cut -d= -f2)

prod-storage-cors: prod-check ## set CORS on the B2 buckets for your domain (once, and after a domain change)
	$(PROD) run --rm --no-deps api python -m app.cli storage-cors https://$$(grep ^DOMAIN= .env.prod | cut -d= -f2)

prod-backup: prod-check ## nightly-style database backup into ./backups
	PG_DOCKER=$$($(PROD) ps -q postgres) PGUSER=$$(grep ^POSTGRES_USER .env.prod | cut -d= -f2) PGDATABASE=$$(grep ^POSTGRES_DB .env.prod | cut -d= -f2) infra/scripts/backup.sh

prod-restore-drill: prod-check ## prove the latest backup restores (F=path to pick a file)
	PG_DOCKER=$$($(PROD) ps -q postgres) PGUSER=$$(grep ^POSTGRES_USER .env.prod | cut -d= -f2) PGDATABASE=$$(grep ^POSTGRES_DB .env.prod | cut -d= -f2) infra/scripts/restore-drill.sh $${F:-$$(ls -t backups/*.dump | head -1)}
