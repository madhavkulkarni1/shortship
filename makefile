.PHONY: test lint typecheck seed demo demo-live eval

test:
	pytest

lint:
	ruff check src tests

typecheck:
	mypy

seed:
	python -m shortship.persistence.seed

demo:
	LLM_PROVIDER=fake python -m shortship.simulator.demo

demo-live:
	LLM_PROVIDER=gemini python -m shortship.simulator.demo

eval:
	python -m shortship.evals.run --config $(CONFIG) --split $(SPLIT)