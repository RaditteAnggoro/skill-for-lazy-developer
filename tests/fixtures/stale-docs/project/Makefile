PYTHON ?= python3

.PHONY: install test lint format docs clean

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTHON) -m unittest discover -s tests -v

lint:
	ruff check feedsync scripts tests

format:
	ruff format feedsync scripts tests

docs:
	npm run docs:build

clean:
	rm -rf build digests site/out *.egg-info
