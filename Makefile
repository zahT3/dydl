.PHONY: test lint clean install dev

test:
	python3 -m unittest discover -s tests -v

lint:
	python3 -m py_compile src/dydl/*.py

install:
	uv tool install --force .

dev:
	uv venv -q .venv && uv pip install -q -e .

clean:
	rm -rf dist build .venv src/*.egg-info
	find . -name __pycache__ -type d -exec rm -rf {} +
