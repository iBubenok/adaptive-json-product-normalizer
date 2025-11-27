PYTHON ?= python3
APP_MODULE ?= app.main:app

.PHONY: install test run

install:
	$(PYTHON) -m pip install -r requirements.txt

test:
	$(PYTHON) -m pytest

run:
	uvicorn $(APP_MODULE) --reload --host 0.0.0.0 --port 8000
