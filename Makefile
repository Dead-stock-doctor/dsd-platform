# dsd-platform runs the whole system from the per-service repos (cloned next to this one).
#   make clone-all   clone (or update) every repo in repos.txt into ../
#   make up          start the stack from the pinned ghcr.io/dead-stock-doctor images
#   make up-dev      build every image from the clones instead (compose.dev.yml) and start it
#   make test-all    lint and test every repo, then this one
#   make load-demo   load the recorded seed-42 demo run (Learning curve: 10 days on and off)
#   make pin         pin the compose images to the commits the clones are on
# Profiles as before: PROFILES="--profile stretch --profile observability" make up

PROFILES ?=
COMPOSE := docker compose -f docker-compose.yml

.PHONY: clone-all up up-dev down pull test-all test lint load-demo pin evals observability

clone-all:
	sh scripts/repos.sh clone

pull:
	$(COMPOSE) $(PROFILES) pull

up:
	$(COMPOSE) $(PROFILES) up -d

up-dev:
	$(COMPOSE) -f compose.dev.yml $(PROFILES) up -d --build

down:
	$(COMPOSE) $(PROFILES) down

test-all:
	sh scripts/repos.sh test

test:
	uv run pytest -q

lint:
	uv run ruff check .

load-demo:
	uv run python scripts/seed.py --load-demo

pin:
	uv run python scripts/pin_images.py

# D61: agent evals on 10 fixed batches (fallbacks; ARGS="--mode real" for the models and Langfuse scores)
evals:
	uv run --group evals python scripts/eval_agents.py $(ARGS)

# D61: Prometheus :9090, Grafana :3000, Loki :3100 next to the stack
observability:
	$(COMPOSE) --profile observability up -d
