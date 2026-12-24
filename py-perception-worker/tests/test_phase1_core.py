from pathlib import Path
import numpy as np

from app.core.biometrics import ClinicalBiometricsAnalyzer
from app.core.calibration import CalibrationManager, CalibrationStage
from app.core.geometry import (
    compensate_ear_for_pose,
    compute_ear,
    extract_pose_from_matrix,
    normalize_ear,
)
from app.core.quality_gate import SensorQualityGate
from app.core.stress_lab import CabStressLab
from app.core.xai_engine import ExplainableFatigueEngine
from app.models.telemetry import (
    CabGazeZone,
    EyeClosureClass,
    FatigueLevel,
    SensorHealth,
    StressConfig,
)


def test_ear_geometry_open_vs_closed():
    open_eye = [(0, 0), (1, 1.5), (3, 1.5), (4, 0), (3, -1.5), (1, -1.5)]
    closed_eye = [(0, 0), (1, 0.2), (3, 0.2), (4, 0), (3, -0.2), (1, -0.2)]
    assert compute_ear(open_eye) > 0.65
    assert compute_ear(closed_eye) < 0.15


def test_pose_compensation_and_normalization():
    raw_ear_looking_down = 0.26
    comp = compensate_ear_for_pose(raw_ear_looking_down, rel_pitch_deg=-25.0, rel_yaw_deg=0.0)
    assert comp > raw_ear_looking_down

    assert normalize_ear(0.14, 0.14, 0.30) == 0.0
    assert normalize_ear(0.30, 0.14, 0.30) == 1.0
    assert 0.45 < normalize_ear(0.22, 0.14, 0.30) < 0.55


def test_pose_matrix_identity():
    eye4 = np.eye(4, dtype=np.float64)
    p, y, r = extract_pose_from_matrix(eye4)
    assert abs(p) < 1e-5 and abs(y) < 1e-5 and abs(r) < 1e-5


def test_calibration_two_stages(tmp_path: Path):
    mgr = CalibrationManager(tmp_path, driver_id="driver_test")
    mgr.start(now_s=0.0)
    for i in range(16):  # 15 * 0.3 = 4.5s -> completes Stage 1
        stage, _ = mgr.update(0.32, -2.0, 1.0, 0.0, True, now_s=i * 0.3)
    assert stage == CalibrationStage.CLOSE_EYES_BASELINE

    for j in range(14):  # 4.8s -> 8.7s (elapsed 3.9s >= 3.5s) -> completes Stage 2
        stage, _ = mgr.update(0.13, -2.0, 1.0, 0.0, True, now_s=4.8 + j * 0.3)
    assert stage == CalibrationStage.COMPLETE
    assert mgr.profile.calibrated is True
    assert 0.28 <= mgr.profile.ear_open <= 0.34
    assert 0.11 <= mgr.profile.ear_closed <= 0.16


def test_blink_heavy_blink_and_microsleep_classification():
    bio = ClinicalBiometricsAnalyzer()
    t = 0.0
    bio.update(0.9, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=t)
    t += 0.05
    bio.update(0.1, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=t)
    t += 0.18
    snap = bio.update(0.9, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=t)
    assert snap.eye_state == EyeClosureClass.NORMAL_BLINK
    assert snap.microsleep_count_session == 0

    t += 0.5
    bio.update(0.1, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=t)
    t += 0.60
    snap = bio.update(0.9, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=t)
    assert snap.eye_state == EyeClosureClass.HEAVY_BLINK
    assert snap.heavy_blink_count_60s == 1

    t += 0.5
    bio.update(0.1, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=t)
    t += 1.30
    snap = bio.update(0.1, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=t)
    assert snap.microsleep_active is True
    assert snap.eye_state == EyeClosureClass.MICROSLEEP
    assert snap.microsleep_count_session == 1


def test_cockpit_dmi_glance_vs_prolonged_distraction_and_head_nod():
    bio = ClinicalBiometricsAnalyzer()
    # Gradual intentional glance down toward ETCS DMI -> allowed, NOT a head-nod
    bio.update(0.9, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=0.0)
    bio.update(0.9, 0.1, 0.0, 0.0, -5.0, 0.0, True, now_s=0.6)
    bio.update(0.9, 0.1, 0.0, 0.0, -10.0, 0.0, True, now_s=1.2)
    snap_dmi = bio.update(0.9, 0.1, 0.0, 0.0, -15.0, 0.0, True, now_s=1.8)
    assert snap_dmi.gaze_zone == CabGazeZone.ETCS_DMI_CONSOLE
    assert snap_dmi.head_nod_detected is False

    # Sudden rapid head-nod drop within 0.30s -> triggers HEAD_NOD
    bio.update(0.9, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=2.5)
    bio.update(0.9, 0.1, 0.0, 0.0, -4.0, 0.0, True, now_s=2.65)
    snap_nod = bio.update(0.9, 0.1, 0.0, 0.0, -17.0, 0.0, True, now_s=2.80)
    assert snap_nod.head_nod_detected is True

    # Prolonged looking away (> 3.0s) -> triggers distraction
    bio.update(0.9, 0.1, 0.0, 0.0, 0.0, 32.0, True, now_s=4.0)
    snap_side = bio.update(0.9, 0.1, 0.0, 0.0, 0.0, 32.0, True, now_s=5.0)
    assert snap_side.gaze_zone == CabGazeZone.SIDE_OBSERVATION
    snap_dist = bio.update(0.9, 0.1, 0.0, 0.0, 0.0, 32.0, True, now_s=7.5)
    assert snap_dist.gaze_zone == CabGazeZone.DISTRACTION_PROLONGED


def test_xai_escalation_on_microsleep():
    bio = ClinicalBiometricsAnalyzer()
    xai = ExplainableFatigueEngine()
    bio.update(0.1, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=0.0)
    snap = bio.update(0.1, 0.1, 0.0, 0.0, 0.0, 0.0, True, now_s=1.35)
    score, level, breakdown = xai.evaluate(snap, now_s=1.35)
    assert level == FatigueLevel.CRITICAL_DROWSINESS
    assert breakdown.microsleep_pts >= 40.0
    assert breakdown.dominant_factor == "MICROSLEEP"
    assert score > 0.0


def test_night_cab_clahe_and_stress_lab():
    rng = np.random.default_rng(42)
    day_img = rng.integers(90, 180, size=(120, 160, 3), dtype=np.uint8)
    gate = SensorQualityGate()
    _, q_day = gate.process_frame(day_img)
    assert q_day.clahe_active is False

    stress = CabStressLab()
    dark_img, dropped = stress.apply(day_img, StressConfig(tunnel_blackout=True))
    assert dropped is False
    enhanced, q_night = gate.process_frame(dark_img)
    assert q_night.clahe_active is True
    assert q_night.health in (SensorHealth.LOW_LIGHT_CLAHE, SensorHealth.DEGRADED)
    assert enhanced.mean() > dark_img.mean()
