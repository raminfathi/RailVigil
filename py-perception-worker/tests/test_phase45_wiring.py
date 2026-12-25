from pathlib import Path
import sys
import pytest

from app.core.calibration import CalibrationManager, CalibrationStage
from app.core.quality_gate import SensorQualityGate
from app.core.stress_lab import CabStressLab
from app.main import (
    build_parser,
    create_perception_engine,
    render_synthetic_cab_frame,
    synthetic_replay_raw,
)
from app.models.telemetry import CalibrationProfile, SensorHealth, StressConfig

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from evaluate_dataset import run_synthetic_demo_evaluation


def test_replay_mode_stress_lab_blackout_and_camera_drop():
    raw = synthetic_replay_raw(1.0, width=480, height=360)
    synth_frame = render_synthetic_cab_frame(raw, 480, 360)
    stress = CabStressLab()
    gate = SensorQualityGate()

    # Normal daylight synthetic frame should pass with OK health and CLAHE off
    normal_frame, dropped = stress.apply(synth_frame, StressConfig())
    assert dropped is False
    _, q_ok = gate.process_frame(normal_frame)
    assert q_ok.health == SensorHealth.OK
    assert q_ok.clahe_active is False

    # Tunnel blackout should trigger Adaptive Night CLAHE
    dark_frame, dropped = stress.apply(synth_frame, StressConfig(tunnel_blackout=True))
    assert dropped is False
    _, q_dark = gate.process_frame(dark_frame)
    assert q_dark.clahe_active is True
    assert q_dark.health in (SensorHealth.LOW_LIGHT_CLAHE, SensorHealth.DEGRADED)

    # Camera drop should signal dropped=True so Go Watchdog enters Fail-Safe mode
    _, dropped = stress.apply(synth_frame, StressConfig(camera_drop=True))
    assert dropped is True


def test_replay_guided_calibration_and_driver_switch(tmp_path: Path):
    mgr = CalibrationManager(tmp_path, driver_id="driver_01")
    mgr.start(now_s=0.0)

    # Simulate Stage 1 + Stage 2 using synthetic_replay_raw guided by calibration stage
    for i in range(16):
        t = i * 0.3
        raw = synthetic_replay_raw(t, cal_stage=mgr.stage)
        stage, _ = mgr.update(raw.raw_ear, raw.pitch_deg, raw.yaw_deg, raw.roll_deg, raw.face_detected, now_s=t)
    assert stage == CalibrationStage.CLOSE_EYES_BASELINE

    for j in range(14):
        t = 4.8 + j * 0.3
        raw = synthetic_replay_raw(t, cal_stage=mgr.stage)
        stage, _ = mgr.update(raw.raw_ear, raw.pitch_deg, raw.yaw_deg, raw.roll_deg, raw.face_detected, now_s=t)
    assert stage == CalibrationStage.COMPLETE
    assert mgr.profile.calibrated is True

    # Switch to driver_02 with remote profile override, then back to saved driver_01
    remote_p2 = CalibrationProfile(
        driver_id="driver_02", calibrated=True, ear_open=0.33, ear_closed=0.12
    )
    prof2 = mgr.switch_driver("driver_02", remote_profile=remote_p2)
    assert prof2.driver_id == "driver_02"
    assert prof2.ear_open == 0.33

    prof1 = mgr.switch_driver("driver_01")
    assert prof1.driver_id == "driver_01"
    assert prof1.calibrated is True


def test_cli_yolo_onnx_wiring(tmp_path: Path):
    args = build_parser().parse_args(
        ["--source", "webcam", "--engine", "yolo-onnx", "--onnx-weights", "custom.onnx", "--onnx-imgsz", "320"]
    )
    assert args.engine == "yolo-onnx"
    assert args.onnx_weights == "custom.onnx"
    assert args.onnx_imgsz == 320

    with pytest.raises(FileNotFoundError, match="YOLOv8 ONNX weights not found"):
        create_perception_engine(
            engine_name="yolo-onnx",
            mediapipe_model=tmp_path / "face_landmarker.task",
            onnx_weights=tmp_path / "missing.onnx",
        )


def test_synthetic_dataset_benchmark_pipeline():
    report = run_synthetic_demo_evaluation(fatigue_threshold=50.0)
    assert report.clips_total == 6
    assert report.tp == 3
    assert report.tn == 3
    assert report.fp == 0
    assert report.fn == 0
    assert report.accuracy == 1.0
    assert report.f1_score == 1.0
    assert report.false_alarms_per_hour == 0.0
    assert report.p95_latency_ms >= 0.0
