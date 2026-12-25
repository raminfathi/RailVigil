
# RailVigil — In-Cab Driver Vigilance, Vital Digital Sifa (UIC 641) & Functional Safety Platform

[![CI](https://github.com/raminfathi/RailVigil/actions/workflows/ci.yml/badge.svg)](https://github.com/raminfathi/RailVigil/actions/workflows/ci.yml)
[![Go](https://img.shields.io/badge/Go-1.22%20Vital%20Kernel-00ADD8?logo=go)](go-vital-engine)
[![Python](https://img.shields.io/badge/Python-3.11%2B%20MediaPipe%20CPU-3776AB?logo=python)](py-perception-worker)
[![React](https://img.shields.io/badge/React%20%2B%20TS-ETCS%20Cab%20DMI-61DAFB?logo=react)](web-cab-dmi)
[![Paper](https://img.shields.io/badge/IJRARE%202024-10.22068%2Fijrare.344-emerald)](https://doi.org/10.22068/ijrare.344)

**RailVigil** is a CPU-first, safety-critical railway cab vigilance system combining **non-vital AI biometric perception** (Python + MediaPipe 478-landmark CPU engine) with a **deterministic vital safety kernel** (Go + UIC 641 Digital Sifa + coupled braking physics + tamper-evident SHA-256 JRU black box).

> **Research Evolution (IJRARE 2024 → Production Safety Architecture):**  
> Companion software evolution to *"Train driver drowsiness detection using deep learning approach"* (Fakhri, **Fathi**, Mirabadi — *International Journal of Railway Research*, Vol. 11, Issue 1, pp. 28–36, 2024, `DOI: 10.22068/ijrare.344`). While the 2024 study benchmarked frame-level **YOLOv7 vs. YOLOv8** object detectors, `RailVigil` resolves three operational deployment gaps in real cabs: **(1)** personal anatomical eye calibration, **(2)** continuous temporal kinematics (`PERCLOS P80`, blink velocity, head-nods), and **(3)** EN 50126/50128-inspired **Vital vs. Non-Vital architectural separation** with fail-safe watchdog fallback.

---

## System Architecture (Vital / Non-Vital Separation)

```mermaid
flowchart LR
    CAM[Webcam / Test Video / Replay] --> QG[Quality Gate & Adaptive Night-Cab CLAHE]
    QG --> MP[MediaPipe 478-pt + Blendshapes<br/>or Optional YOLOv8-ONNX Adapter]
    MP --> BIO[Pose-Compensated nEAR, PERCLOS P80,<br/>Head-Nod, Yawn & Cockpit Gaze Zones]
    BIO --> XAI[Explainable Fatigue Engine 0-100 + Hysteresis]
    XAI -->|WebSocket 30Hz Non-Vital Telemetry| HUB

    subgraph Go Vital Safety Kernel [Go Fiber Deterministic Engine - Zero ML]
        HUB[WebSocket Hub + 1.5s Watchdog] --> SIFA[UIC 641 Adaptive Sifa<br/>Hold & Release / Ack + Fail-Safe]
        SIFA --> PHYS[Coupled Braking Physics<br/>Blind Travel & Stopping Distance]
        SIFA --> JRU[Hash-Chained SQLite JRU<br/>10s Pre-Event Ring Buffer]
        JRU --> HOOK[Async OCC Webhook / Telegram]
    end

    HUB -->|WebSocket 20Hz| DMI[React + TS ETCS Cab DMI<br/>Spacebar Pedal + Web Audio Horn + Stress Lab]
```

---

## Key Engineering Capabilities

### 1. Deterministic Vital Sifa & Watchdog Fail-Safe (`go-vital-engine`)
- **Authentic UIC 641 (`Zeit-Zeit-Sifa`):** Supports both **Hold & Periodic Release** (`30s` cycle + `2.5s` slumped-pedal fast trip) and **Tap-to-Acknowledge** simulator modes, with **Standstill Suppression** (`< 5 km/h`) and latched `PENALTY_EMERGENCY_BRAKE` requiring standstill manual reset.
- **Adaptive Fatigue & Speed Scaling:** Dynamically tightens vigilance hold intervals (`30s → 22s → 14s → 7.2s`) as `Fatigue Index` and train speed rise, and escalates immediately on confirmed microsleep (`≥ 1.2s`).
- **Fail-Safe Watchdog:** If the Python AI worker disconnects, freezes (`> 1.5s`), or loses face visibility (`CAMERA_OFFLINE` / `DEGRADED`), the Go kernel **never suspends safety**—it locks into deterministic classic `30s` UIC 641 Sifa supervision.

### 2. CPU-Optimized Biometric Perception & XAI (`py-perception-worker`)
- **Zero-Training CPU Inference:** Runs MediaPipe `FaceLandmarker` (`RunningMode.VIDEO` with 478 3D landmarks, 52 neural Blendshapes, and 4×4 facial transformation matrices) plus a pluggable `BasePerceptionEngine` (`YoloOnnxPerceptionEngine` via OpenCV DNN).
- **Pose-Compensated `nEAR` + 2-Stage Personal Calibration:** Normalizes raw EAR against the driver's calibrated `[EAR_closed, EAR_open]` range and corrects 2D perspective foreshortening when glancing down at the ETCS DMI.
- **Clinical Kinematics:** Computes time-weighted **PERCLOS P80** (60s rolling window excluding fast normal blinks), separates **Normal Blink (`<380ms`)**, **Heavy Blink (`380–1200ms`)**, and **Microsleep (`≥1200ms`)**, fuses `MAR + jawOpen` for yawn clusters, and detects rapid **Head-Nod** pitch drops while tolerating brief `<2.5s` **ETCS DMI Console** glances.
- **Privacy Wireframe HUD & Adaptive Night-Cab CLAHE:** Activates CLAHE + gamma recovery only in low luminance and includes a **Privacy Wireframe Mode** streaming zero raw face pixels.

### 3. Coupled Railway Braking Physics & Tamper-Evident JRU
- **Physical Risk Translation:** Couples microsleep duration and Sifa response delay to real rolling-stock braking curves (`REGIONAL_EMU 160 km/h`, `HIGHSPEED_ICE 250 km/h`, `HEAVY_FREIGHT 100 km/h` with `4.5s` pneumatic brake build-up), displaying **Blind Travel Meters** and **Total Stopping Distance**.
- **Hash-Chained SQLite JRU:** Records alarms, microsleeps, head-nods, and emergency brakes in SQLite (`modernc.org/sqlite`, zero-CGO) with **SHA-256 hash chaining** (`VerifyChain()` tamper check), **10-second pre-event waveform ring buffer**, JPEG incident snapshots, and `CSV / JSON` export.
- **Cab Lighting & Sensor Stress Lab:** Live fault injection (`Tunnel Blackout`, `6 Hz Bridge Strobe`, `Sun Glare`, `Cab Vibration Blur`, `Camera Drop`) directly from the web DMI.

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

### Option A: Local Development (3 Terminals or 1-Click Script)
1. **Setup Python Perception Worker & Download MediaPipe Asset:**
   ```bash
   python -m venv py-perception-worker/.venv
   # Activate venv, then:
   pip install -r py-perception-worker/requirements.txt
   python scripts/download_assets.py
   ```
2. **Start Go Vital Safety Engine:**
   ```bash
   cd go-vital-engine
   go mod tidy && go run ./cmd/server
   ```
3. **Start Python Perception Worker (`replay`, `video`, or `webcam`):**
   ```bash
   # Camera-free animated simulator:
   PYTHONPATH=py-perception-worker python -m app.main --source replay --headless --privacy --ws-url ws://127.0.0.1:8080/ws/perception
   ```
4. **Start React Cab DMI (`http://127.0.0.1:5173`):**
   ```bash
   cd web-cab-dmi && npm install && npm run dev
   ```
   *(Windows shortcut: run `.\scripts\run_all.ps1`)*

### Option B: Docker Compose
```bash
docker compose up --build
```
Open **`http://localhost:5173`**.

---

## Running Automated Tests
```bash
# Python biometrics, geometry, calibration & XAI tests
PYTHONPATH=py-perception-worker pytest py-perception-worker/tests -v

# Go Vital Sifa, braking physics & JRU SHA-256 tamper-detection tests
cd go-vital-engine && go test -v ./...

# Frontend strict TypeScript & Vite build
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
