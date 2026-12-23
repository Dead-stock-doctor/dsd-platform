# Each package is tested in its own pytest run: every service has a top-level `app` package.
PKGS := contracts libs/dsd_common $(sort $(wildcard services/*))

.PHONY: up down test lint schemas sync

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
