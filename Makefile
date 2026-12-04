.PHONY: all lint test demo
all: lint test demo

lint:
	ruff check .
	ruff format --check .
	mypy
	scripts/check-hexagonal.sh

# La aceptación (15 sembrados, 0 falsos positivos en el limpio) corre también en make demo.
test:
	python -m pytest -q

demo:
	scripts/demo.sh
