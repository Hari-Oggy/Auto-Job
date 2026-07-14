.PHONY: format lint job test

format:
	uvx  ruff format

lint:
	uvx ruff check .

job:
	uv run  run_portal_bot.py

test:
	uv run pytest
