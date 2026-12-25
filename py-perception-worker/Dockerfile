FROM python:3.11-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 curl && rm -rf /var/lib/apt/lists/*

COPY py-perception-worker/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY py-perception-worker/ ./
RUN mkdir -p /app/models && curl -fsSL \
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task" \
    -o /app/models/face_landmarker.task

ENV PYTHONPATH=/app
CMD ["python", "-m", "app.main", "--source", "replay", "--headless", "--privacy", "--ws-url", "ws://go-vital-engine:8080/ws/perception", "--api-url", "http://go-vital-engine:8080"]