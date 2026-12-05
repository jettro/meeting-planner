.DEFAULT_GOAL := help

# The commit the server image is built from (design_versioning.md R7); compose
# passes it on as a build argument, and a host run reads git itself.
export GIT_COMMIT ?= $(shell git rev-parse --short HEAD 2>/dev/null)

SERVICES := meeting-service location-service nomnom-service

.PHONY: help sync lint format typecheck test check \
        run-meeting run-location run-nomnom \
        run-meeting-mcp run-location-mcp run-nomnom-mcp \
        guard-eval run-server \
        gui-install gui-dev gui-build gui-lint \
        up down build logs ps clean reset console talk agent-demo agent-demo-stop \
        release-major release-minor release-patch

help: ## Show this help
	@echo "Usage: make <target>"
	@echo ""
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z0-9_-]+:.*##/ {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

## --- Local development (uv) -------------------------------------------------

sync: ## Install/sync all workspace packages into the shared .venv
	uv sync --all-packages

lint: ## Run ruff checks across all services
	uv run ruff check services agents server scripts

format: ## Auto-format and auto-fix code with ruff
	uv run ruff format services agents server scripts
	uv run ruff check --fix services agents server scripts

typecheck: ## Run mypy across all services
	uv run mypy services agents server scripts

test: ## Run the full pytest suite
	uv run pytest services agents server scripts

check: lint typecheck test ## Run lint + typecheck + test (CI-equivalent)

run-meeting: ## Run meeting-service locally with uv (http://localhost:8001)
	uv run --package meeting-service uvicorn meeting_service.main:app --reload --port 8001

run-location: ## Run location-service locally with uv (http://localhost:8002)
	uv run --package location-service uvicorn location_service.main:app --reload --port 8002

run-nomnom: ## Run nomnom-service locally with uv (http://localhost:8003)
	uv run --package nomnom-service uvicorn nomnom_service.main:app --reload --port 8003

run-meeting-mcp: ## Run meeting-service's MCP server locally with uv (http://localhost:8101/mcp)
	uv run --package meeting-service uvicorn meeting_service.mcp_server:mcp_app --reload --port 8101

run-location-mcp: ## Run location-service's MCP server locally with uv (http://localhost:8102/mcp)
	uv run --package location-service uvicorn location_service.mcp_server:mcp_app --reload --port 8102

run-nomnom-mcp: ## Run nomnom-service's MCP server locally with uv (http://localhost:8103/mcp)
	uv run --package nomnom-service uvicorn nomnom_service.mcp_server:mcp_app --reload --port 8103

## --- Agent team (akgents) ----------------------------------------------------

# A run on the host reaches the MCP servers on their published ports, while the
# defaults in settings.py name the compose services. Shell variables win over
# `uv run --env-file`, so these override .env without editing it. The API key
# comes from .env and is never echoed here.
HOST_ENV := CATALOG_PATH=agents/catalog \
            PYDANTIC_AI_NO_BANNER=1 \
            MEETING_MCP_URL=http://localhost:8101/mcp \
            LOCATION_MCP_URL=http://localhost:8102/mcp \
            NOMNOM_MCP_URL=http://localhost:8103/mcp

guard-eval: ## Run the chat guard's evaluation set against the real model (needs .env)
	@PYDANTIC_AI_NO_BANNER=1 uv run --env-file .env --package meeting-agents python -m meeting_agents.guard_eval

# The server reaches the MCP servers and the three APIs on their published
# ports when it runs on the host. CORS lets in
# the Vite dev server, which is a different origin by construction.
# MCP is switched on deliberately: the server's /admin/catalog routes let any
# signed-in user write an MCP card, and an MCP card can run a command here.
SERVER_HOST_ENV := $(HOST_ENV) \
                   AKGENTIC_MCP_ENABLED=true \
                   EVENT_STORE_PATH=data/events \
                   WORKSPACES_ROOT=data/workspaces \
                   MEETING_SERVICE_URL=http://localhost:8001 \
                   LOCATION_SERVICE_URL=http://localhost:8002 \
                   NOMNOM_SERVICE_URL=http://localhost:8003 \
                   CORS_ORIGINS=http://localhost:5173

run-server: ## Run the team server on the host (http://localhost:8200); needs `make up`
	@$(SERVER_HOST_ENV) uv run --env-file .env --package meeting-server python -m meeting_server.app

## --- Browser client (npm) ----------------------------------------------------

gui-install: ## Install the SPA's node dependencies
	cd gui && npm install

gui-dev: ## Run the SPA in dev mode (http://localhost:5173); needs the server on 8200
	cd gui && npm run dev

gui-build: ## Type-check and build the SPA into gui/dist
	cd gui && npm run build

gui-lint: ## Lint the SPA
	cd gui && npm run lint

## --- Releases (design_versioning.md) ----------------------------------------

# One version for the whole demo. Each target checks everything, bumps every
# component, turns CHANGELOG.md's Unreleased into the release, commits and tags
# vX.Y.Z - locally. It never pushes; it prints the command. A patch refuses a
# Stored teams entry unless ALLOW_STORED_CHANGE=1.
release-major: ## Release a major version: may break stored teams
	@uv run python scripts/release.py major --preflight
	@$(MAKE) --no-print-directory check gui-build
	@uv run python scripts/release.py major

release-minor: ## Release a minor version: a bigger feature, old teams restore
	@uv run python scripts/release.py minor --preflight
	@$(MAKE) --no-print-directory check gui-build
	@uv run python scripts/release.py minor

release-patch: ## Release a patch: a fix that changes nothing stored
	@uv run python scripts/release.py patch --preflight
	@$(MAKE) --no-print-directory check gui-build
	@uv run python scripts/release.py patch

## --- Docker Compose ----------------------------------------------------------

build: ## Build all Docker images
	docker compose build

up: ## Start all services in the background (detached)
	docker compose up -d

down: ## Stop and remove all containers (keep data volumes)
	docker compose down

logs: ## Tail logs from all running containers
	docker compose logs -f

ps: ## Show status of the compose stack
	docker compose ps

# The framework's own client (console/README.md). It reads the mounted
# config.json at startup, so a configuration change needs a restart of this
# container - but never a rebuild.
console: ## Open the Akgentic console (http://localhost:8400)
	docker compose up -d console
	@echo "Console on http://localhost:8400 - talking to the server on 8200"
	@command -v open >/dev/null && open http://localhost:8400 || true

# The talk's slides (talk/design_slides.md S9): served from localhost, never
# opened as a file, so a demo slide's iframe gets the planner's login cookie.
talk: ## Serve the talk's slides (http://localhost:8500)
	python3 talk/serve.py

# The first agent, run on a slide (talk/design_agent_demo.md): ttyd in the compose
# stack, so `make up` and `make down` start and stop it with the rest. It is on
# localhost only. These targets rebuild or stop just the terminal; the first also
# removes a container from before it was in compose, which would hold the port.
agent-demo: ## (Re)build and start the talk's terminal (http://localhost:8600)
	-@docker rm -f agent-demo >/dev/null 2>&1
	docker compose up -d --build agent-demo
	@echo "Terminal on http://localhost:8600 - make help shows the steps"

agent-demo-stop: ## Stop the talk's terminal
	docker compose stop agent-demo

clean: ## Stop containers and remove volumes (destroys SQLite data!)
	docker compose down -v

# Everything the running system has ever written lives in one of three places:
# the named volumes, the SQLite files a local `make run-*` leaves in the repo
# root, and `data/` - the event store of a host-run server, which is where
# every meeting's record lives. Wiping only the volumes leaves a stale
# local database behind, which is confusing precisely when you are trying to
# start clean. The seed data comes back by itself on the next start.
reset: clean ## Wipe ALL data (volumes, local *.db, event store); stack stays down
	rm -f meeting.db location.db nomnom.db
	rm -f $(foreach s,$(SERVICES),services/$(s)/*.db)
	rm -rf data
	@echo "All data removed. 'make up' starts again from the seed data."
