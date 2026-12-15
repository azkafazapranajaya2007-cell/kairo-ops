.PHONY: run test lint format check

run:
	uvicorn kairo_ops.adapters.inbound.api_ws:app --host 0.0.0.0 --port 8000 --reload

test:
	pytest -v

lint:
	ruff check src tests
	mypy src tests

format:
	ruff format src tests

check: format lint test
