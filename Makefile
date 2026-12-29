# Each package is tested in its own pytest run: every service has a top-level `app` package.
PKGS := contracts libs/dsd_common $(sort $(wildcard services/*))

.PHONY: up down test lint schemas sync evals observability

sync:
	uv sync --all-packages

up:
	docker compose up -d --build

down:
	docker compose down

test:
	@set -e; for d in $(PKGS); do echo "== $$d"; (cd $$d && uv run pytest -q); done

lint:
	uv run ruff check .

schemas:
	uv run python -m dsd_contracts.export

# D61: agent evals on 10 fixed batches (fallbacks; add ARGS="--mode real" for the models and Langfuse scores)
evals:
	uv run --all-packages python scripts/eval_agents.py $(ARGS)

# D61: Prometheus :9090, Grafana :3000, Loki :3100 next to the stack
observability:
	docker compose --profile observability up -d --build
