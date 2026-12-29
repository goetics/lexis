.PHONY: check

SHELL := bash
UV_CACHE_DIR ?= /tmp/uv-cache

check:
	bash -n install.sh
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv lock --check
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv run --no-sync ruff format --check
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv run --no-sync ruff check
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv run --no-sync mypy --strict src
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv run --no-sync pytest -q
