# RailVigil — In-Cab Driver Vigilance, Vital Digital Sifa (UIC 641) & Functional Safety Platform

[![CI](https://github.com/raminfathi/RailVigil/actions/workflows/ci.yml/badge.svg)](https://github.com/raminfathi/RailVigil/actions/workflows/ci.yml)
[![Go](https://img.shields.io/badge/Go-1.22%2B%20Vital%20Kernel-00ADD8?logo=go)](go-vital-engine)
[![Python](https://img.shields.io/badge/Python-3.11%2B%20MediaPipe%20CPU-3776AB?logo=python)](py-perception-worker)
[![React](https://img.shields.io/badge/React%20%2B%20TS-ETCS%20Cab%20DMI-61DAFB?logo=react)](web-cab-dmi)
[![Prometheus](https://img.shields.io/badge/Observability-Prometheus%20%2Fmetrics-E6522C?logo=prometheus)](go-vital-engine/internal/hub/metrics.go)
[![Paper](https://img.shields.io/badge/IJRARE%202024-10.22068%2Fijrare.344-10B981)](https://doi.org/10.22068/ijrare.344)

**RailVigil** is a CPU-first, safety-critical railway cab vigilance system combining **non-vital AI biometric perception** (Python + MediaPipe 478-landmark CPU engine or optional YOLOv8-ONNX adapter) with a **deterministic vital safety kernel** (Go + UIC 641 Digital Sifa + Auto Station-to-Station braking physics + tamper-evident SHA-256 JRU black box + Prometheus observability).

> **Research Evolution (IJRARE 2024 → Production Safety Architecture):**  
> Companion software evolution to *"Train driver drowsiness detection using deep learning approach"* (Fakhri, **Fathi**, Mirabadi — *International Journal of Railway Research*, Vol. 11, Issue 1, pp. 28–36, 2024, `DOI: 10.22068/ijrare.344`). While the 2024 study benchmarked frame-level **YOLOv7 vs. YOLOv8** object detectors, `RailVigil` resolves three operational deployment gaps in real cabs: **(1)** personal anatomical eye calibration with multi-driver profiles, **(2)** continuous temporal kinematics (`PERCLOS P80`, blink velocity, head-nods, cockpit gaze zones), and **(3)** EN 50126/50128-inspired **Vital vs. Non-Vital architectural separation** with deterministic fail-safe watchdog fallback.

---

## Live ETCS Cab DMI Showcase

### 1. Main Cab DMI — Privacy Wireframe, Cockpit Gaze Radar, XAI Fatigue & Auto Cab Run
![RailVigil ETCS Cab DMI Dashboard](docs/images/cab_dmi_dashboard.png)

### 2. Night-Cab CLAHE Stress Lab & Latched Emergency Brake Intervention
![RailVigil Tunnel Blackout CLAHE Split & Emergency Brake](docs/images/cab_dmi_clahe_stress.png)

### 3. Tamper-Evident SHA-256 JRU Black Box & Incident Replay
![RailVigil JRU Forensic Black Box Modal](docs/images/jru_forensic_modal.png)

---

## System Architecture (Vital / Non-Vital Separation)

```mermaid
flowchart LR
    subgraph NONVITAL["Non-Vital Perception Worker (Python CPU)"]
        CAM["Webcam / Test Video / Replay"] --> SL["Cab Stress Lab<br/>Blackout, Strobe, Glare, Blur, Drop"]
        SL --> QG["Quality Gate & Adaptive Night-Cab CLAHE"]
        QG --> MP["MediaPipe 478-pt CPU + Blendshapes<br/>or Pluggable YOLOv8-ONNX Adapter"]
        MP --> BIO["Pose-Compensated nEAR, PERCLOS P80,<br/>Head-Nod, Yawn & Cockpit Gaze Zones"]
        BIO --> XAI["Explainable Fatigue Engine 0-100 + Hysteresis"]
    end

    XAI -->|"WebSocket 30Hz Non-Vital Telemetry"| HUB

    subgraph VITAL["Go Vital Safety Kernel (Go Fiber Deterministic Engine - Zero ML)"]
        HUB["WebSocket Hub + 1.5s Watchdog"] --> SIFA["UIC 641 Adaptive Sifa<br/>Hold & Release / Ack + Fail-Safe"]
        SIFA --> PHYS["Coupled Braking Physics &<br/>Auto Station-to-Station Journey"]
        SIFA --> JRU["Hash-Chained SQLite JRU<br/>10s Pre-Event Ring Buffer + Profiles"]
        JRU --> HOOK["Async OCC Webhook / Telegram"]
        HUB --> PROM["Prometheus /metrics Exposition"]
    end

    HUB -->|"WebSocket 20Hz + Nginx/Vite Proxy"| DMI["React + TS ETCS Cab DMI<br/>Gaze Radar + Latency HUD + Spacebar Pedal + Web Audio"]
```

---

## Key Engineering Capabilities

### 1. Deterministic Vital Sifa & Watchdog Fail-Safe (`go-vital-engine`)
- **Authentic UIC 641 (`Zeit-Zeit-Sifa`):** Supports both **Hold & Periodic Release** (`30s` baseline cycle + `2.5s` unpressed-pedal slump trip) and **Tap-to-Acknowledge** simulator modes, with **Standstill Suppression** (`< 5 km/h`) and latched `PENALTY_EMERGENCY_BRAKE` requiring standstill manual reset.
- **Adaptive Fatigue & Speed Scaling:** Dynamically tightens vigilance hold intervals (`30s → 22s → 14s → 7.2s`) as `Fatigue Index` and train speed rise, and escalates immediately on confirmed microsleep (`≥ 1.2s`).
- **Fail-Safe Watchdog:** If the Python AI worker disconnects, freezes (`> 1.5s`), drops frames (`CAMERA_OFFLINE`), or loses driver visibility (`NO_FACE` / `DEGRADED`), the Go kernel **never suspends safety**—it automatically locks into deterministic classic `30s` UIC 641 Sifa supervision.
- **Industrial Prometheus Observability (`GET /metrics`):** Exposes real-time gauges & counters (`railvigil_sifa_state`, `railvigil_fatigue_index`, `railvigil_perclos_p80`, `railvigil_failsafe_active`, `railvigil_perception_inference_ms`, `railvigil_jru_events_total`, and 4-stage CPU latency metrics) in standard Prometheus exposition format.

### 2. CPU-Optimized Biometric Perception & XAI (`py-perception-worker`)
- **Pluggable CPU Engines (`--engine mediapipe | yolo-onnx`):** Runs MediaPipe `FaceLandmarker` (`RunningMode.VIDEO` with 478 3D landmarks, 52 neural Blendshapes, and 4×4 facial transformation matrices) or the OpenCV DNN `YoloOnnxPerceptionEngine` adapter (`--onnx-weights best.onnx`) with zero PyTorch runtime dependency.
- **Pose-Compensated `nEAR` & Guided 8s Two-Stage Calibration:** Normalizes raw EAR against each driver's calibrated `[EAR_closed, EAR_open]` baseline, corrects 2D perspective foreshortening when glancing down at the ETCS DMI, streams live stage progress directly into the React Cab DMI overlay, and syncs multi-driver profiles (`/api/profiles`) with Go SQLite.
- **Clinical Kinematics & Cockpit Gaze Radar:** Computes time-weighted **PERCLOS P80** (60s rolling window excluding fast natural blinks), classifies **Normal Blink (`<380ms`)**, **Heavy Blink (`380–1200ms`)**, and **Microsleep (`≥1200ms`)**, fuses `MAR + jawOpen` (smile-suppressed) for yawn clusters, detects rapid **Head-Nod** pitch drops, and maps head orientation live onto a 4-zone **Cockpit Gaze Radar HUD** (`WINDSHIELD`, `ETCS DMI`, `L/R MIRROR`, `OFF-TRACK`).
- **Privacy Wireframe HUD & Adaptive Night-Cab CLAHE:** Activates CLAHE + gamma recovery only in low luminance and streams zero raw face pixels in **Privacy Wireframe Mode**.

### 3. Coupled Braking Physics, Auto Journey & Tamper-Evident JRU
- **Auto Station-to-Station Journey Mode (`Auto Cab Run`):** Runs a full multi-station railway corridor (`Station Dwell 0 km/h` → `Departure Acceleration` → `Mainline Cruise` → `Curve Speed Restriction` → `ETCS Parabolic Braking Approach` → `Next Station Dwell`), dynamically demonstrating **Standstill Suppression** and **speed-coupled Sifa timers** alongside rolling-stock braking curves (`REGIONAL_EMU 160 km/h`, `HIGHSPEED_ICE 250 km/h`, `HEAVY_FREIGHT 100 km/h`).
- **Hash-Chained SQLite JRU & Official Incident Reports:** Records alarms, microsleeps, head-nods, and emergency brakes in SQLite (`modernc.org/sqlite`, zero-CGO) with **SHA-256 hash chaining** (`VerifyChain()` tamper check), **10-second pre-event waveform ring buffer**, JPEG incident snapshots, `CSV / JSON` export, and 1-click printable **Forensic Incident Report (`.md`)** downloads.
- **Cab Lighting & Sensor Stress Lab:** Live fault injection (`Tunnel Blackout`, `6 Hz Bridge Strobe`, `Sun Glare`, `Cab Vibration Blur`, `Force Night CLAHE`, `Camera Drop`) working seamlessly across `webcam`, `video`, and `replay` modes.

---

## Verified CPU Benchmark (`Intel Core i7-4800MQ`, No GPU)

Measured live on a 4th-gen Haswell laptop CPU (`480×360` input, MediaPipe `VIDEO` mode + XNNPACK CPU delegate):

| Metric | Measured Result |
| :--- | :--- |
| **MediaPipe Inference Latency** | **21.3 – 23.6 ms / frame** |
| **End-to-End Pipeline Throughput** | **30.1 – 35.2 FPS** |
| **Go Vital Safety Cycle** | **20 Hz deterministic tick (`< 0.5 ms`)** |

---

## Quickstart

### Option A: Windows 1-Click Launcher
```powershell
.\scripts\run_all.ps1
# Or with live webcam / custom test video / YOLOv8 ONNX weights:
.\scripts\run_all.ps1 -Source webcam
.\scripts\run_all.ps1 -Source video -VideoPath sample_data\test.mp4
.\scripts\run_all.ps1 -Source webcam -Engine yolo-onnx -OnnxWeights py-perception-worker\models\best.onnx
```

### Option B: Local Development (3 Terminals)
1. **Setup Python Perception Worker & Download MediaPipe Asset:**
   ```bash
   python -m venv py-perception-worker/.venv
   # Activate venv, then:
   pip install -r py-perception-worker/requirements.txt
   python scripts/download_assets.py
   ```
2. **Start Go Vital Safety Engine (`:8080` + `/metrics`):**
   ```bash
   cd go-vital-engine
   go mod tidy && go run ./cmd/server
   ```
3. **Start Python Perception Worker (`replay`, `video`, or `webcam`):**
   ```bash
   # Camera-free animated simulator with Stress Lab & Guided Calibration:
   PYTHONPATH=py-perception-worker python -m app.main --source replay --headless --privacy --ws-url ws://127.0.0.1:8080/ws/perception

   # Optional YOLOv8 ONNX backend:
   PYTHONPATH=py-perception-worker python -m app.main --source webcam --engine yolo-onnx --onnx-weights py-perception-worker/models/best.onnx --ws-url ws://127.0.0.1:8080/ws/perception
   ```
4. **Start React Cab DMI (`http://127.0.0.1:5173`):**
   ```bash
   cd web-cab-dmi && npm install && npm run dev
   ```

### Option C: Docker Compose (Nginx Reverse-Proxied Production Stack)
```bash
docker compose up --build
```
Open **`http://localhost:5173`** — Nginx serves the SPA and transparently proxies `/api/*`, `/metrics`, and `/ws/*` to `go-vital-engine:8080`, so the stack works cleanly both locally and on remote cloud/Linux servers without hardcoding `localhost`.

---

## Dataset Evaluation & Scientific Benchmarking (`YawDD` / `UTA-RLDD`)

Evaluate **Accuracy, Precision, Recall, Specificity, F1-Score, False Alarms/Hour**, and **P50/P95/P99 CPU Latency** on any labeled video folder (`alert/` and `drowsy/`) or run the built-in 6-scenario synthetic validation:

```bash
# Built-in 6-scenario synthetic clinical validation:
python scripts/evaluate_dataset.py --synthetic-demo

# Evaluate real labeled video datasets (MediaPipe CPU or YOLOv8-ONNX):
python scripts/evaluate_dataset.py --dataset-dir data/yawdd --engine mediapipe --markdown-out docs/benchmark_report.md
python scripts/evaluate_dataset.py --dataset-dir data/yawdd --engine yolo-onnx --onnx-weights py-perception-worker/models/best.onnx --json-out docs/benchmark_yolo.json
```

---

## Running Automated Tests
```bash
# Python biometrics, calibration, replay stress lab, CLI wiring & benchmark tests
PYTHONPATH=py-perception-worker pytest py-perception-worker/tests -v

# Go Vital Sifa, Auto Journey braking physics, Prometheus metrics & JRU SHA-256 tamper tests
cd go-vital-engine && go test -v ./...

# Frontend strict TypeScript & Vite production build
cd web-cab-dmi && npm run build
```

---

## Citation

```bibtex
@article{fakhri2024train,
  title={Train driver drowsiness detection using deep learning approach},
  author={Fakhri, Parsa and Fathi, Ramin and Mirabadi, Ahmad},
  journal={International Journal of Railway Research (IJRARE)},
  volume={11},
  number={1},
  pages={28--36},
  year={2024},
  doi={10.22068/ijrare.344}
}
```
