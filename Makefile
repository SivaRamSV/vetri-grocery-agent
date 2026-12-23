.PHONY: setup run test evals screens
VENV = .venv/bin

setup:          ## create .venv and install everything for development
	python3 -m venv .venv
	$(VENV)/pip install -q --upgrade pip
	$(VENV)/pip install -q -e ".[postgres,dev]"

run:            ## start the app on http://localhost:8000
	$(VENV)/vetri serve --open

test:           ## check the code
	$(VENV)/ruff check .
	$(VENV)/pytest

evals:          ## check the live model on tricky messages (needs a Google Cloud login)
	$(VENV)/python -m evals.run

screens:        ## rebuild the React app after changing it
	cd frontend && npm install && npm run typecheck && npm run build
