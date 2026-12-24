.PHONY: setup-py test-py run-webcam run-replay benchmark-headless

PYTHON ?= python3
VENV := py-perception-worker/.venv
PIP := $(VENV)/bin/pip
PY := $(VENV)/bin/python

setup-py:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r py-perception-worker/requirements.txt
	$(PY) scripts/download_assets.py

test-py:
	PYTHONPATH=py-perception-worker $(VENV)/bin/pytest py-perception-worker/tests -v

run-webcam:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source webcam --privacy

run-video:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source video --path $(VIDEO) --loop

run-replay:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source replay

benchmark-headless:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source video --path $(VIDEO) --headless --max-frames 300