.PHONY: setup-py test-py test-go build-web test-all run-webcam run-video run-replay run-yolo eval-demo benchmark-headless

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

test-go:
	cd go-vital-engine && go test -v ./...

build-web:
	cd web-cab-dmi && npm run build

test-all: test-py test-go build-web

run-webcam:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source webcam --privacy --ws-url ws://127.0.0.1:8080/ws/perception

run-video:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source video --path $(VIDEO) --loop --ws-url ws://127.0.0.1:8080/ws/perception

run-replay:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source replay --privacy --ws-url ws://127.0.0.1:8080/ws/perception

run-yolo:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source webcam --engine yolo-onnx --onnx-weights $(ONNX) --ws-url ws://127.0.0.1:8080/ws/perception

eval-demo:
	PYTHONPATH=py-perception-worker $(PY) scripts/evaluate_dataset.py --synthetic-demo

benchmark-headless:
	PYTHONPATH=py-perception-worker $(PY) -m app.main --source video --path $(VIDEO) --headless --max-frames 300
