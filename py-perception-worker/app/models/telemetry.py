from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class EyeClosureClass(str, Enum):
    OPEN = "OPEN"
    NORMAL_BLINK = "NORMAL_BLINK"
    HEAVY_BLINK = "HEAVY_BLINK"
    MICROSLEEP = "MICROSLEEP"


class CabGazeZone(str, Enum):
    WINDSHIELD_TRACK = "WINDSHIELD_TRACK"
    ETCS_DMI_CONSOLE = "ETCS_DMI_CONSOLE"
    SIDE_OBSERVATION = "SIDE_OBSERVATION"
    DISTRACTION_PROLONGED = "DISTRACTION_PROLONGED"
    UNKNOWN = "UNKNOWN"


class SensorHealth(str, Enum):
    OK = "OK"
    LOW_LIGHT_CLAHE = "LOW_LIGHT_CLAHE"
    DEGRADED = "DEGRADED"
    NO_FACE = "NO_FACE"
    CAMERA_OFFLINE = "CAMERA_OFFLINE"


class FatigueLevel(str, Enum):
    ALERT = "ALERT"
    MILD_FATIGUE = "MILD_FATIGUE"
    HIGH_FATIGUE = "HIGH_FATIGUE"
    CRITICAL_DROWSINESS = "CRITICAL_DROWSINESS"


class CalibrationProfile(BaseModel):
    driver_id: str = "default_driver"
    calibrated: bool = False
    ear_open: float = 0.30
    ear_closed: float = 0.14
    neutral_pitch_deg: float = 0.0
    neutral_yaw_deg: float = 0.0
    neutral_roll_deg: float = 0.0
    baseline_blink_ms: float = 210.0
    created_at_unix: float = 0.0


class StressConfig(BaseModel):
    tunnel_blackout: bool = False
    bridge_strobe: bool = False
    sun_glare: bool = False
    cab_vibration_blur: bool = False
    camera_drop: bool = False
    force_clahe: bool = False


class QualityMetrics(BaseModel):
    luminance_mean: float = 0.0
    contrast_std: float = 0.0
    blur_laplacian_var: float = 0.0
    clahe_active: bool = False
    health: SensorHealth = SensorHealth.OK
    confidence: float = 1.0


class HeadPose(BaseModel):
    pitch_deg: float = 0.0
    yaw_deg: float = 0.0
    roll_deg: float = 0.0
    rel_pitch_deg: float = 0.0
    rel_yaw_deg: float = 0.0
    rel_roll_deg: float = 0.0


class XaiBreakdown(BaseModel):
    perclos_pts: float = 0.0
    heavy_blink_pts: float = 0.0
    microsleep_pts: float = 0.0
    head_nod_pts: float = 0.0
    yawn_pts: float = 0.0
    gaze_distraction_pts: float = 0.0
    total_score: float = Field(default=0.0, ge=0.0, le=100.0)
    dominant_factor: str = "NONE"


class PipelineLatency(BaseModel):
    capture_ms: float = 0.0
    preprocess_ms: float = 0.0
    inference_ms: float = 0.0
    analytics_ms: float = 0.0
    total_ms: float = 0.0
    fps: float = 0.0


class LandmarkOverlay(BaseModel):
    left_eye_pts: List[List[float]] = Field(default_factory=list)
    right_eye_pts: List[List[float]] = Field(default_factory=list)
    mouth_pts: List[List[float]] = Field(default_factory=list)
    iris_centers: List[List[float]] = Field(default_factory=list)
    face_oval_pts: List[List[float]] = Field(default_factory=list)


class BiometricFrame(BaseModel):
    timestamp_ms: int
    seq: int
    driver_id: str = "default_driver"
    perception_engine: str = "mediapipe-cpu"
    face_detected: bool
    calibrated: bool
    calibration_stage: str = "IDLE"
    calibration_progress: float = 0.0
    calibration_message: str = ""
    raw_ear: float = 0.0
    pose_compensated_ear: float = 0.0
    near_normalized: float = 1.0  # 0.0 = closed, 1.0 = open
    aperture_fused: float = 1.0   # nEAR + neural eyeBlink blendshape fusion
    raw_mar: float = 0.0
    jaw_open_bs: float = 0.0
    eye_blink_bs: float = 0.0
    perclos_p80: float = 0.0      # 0..100 %
    blink_rate_bpm: float = 0.0
    heavy_blink_count_60s: int = 0
    last_blink_duration_ms: float = 0.0
    eye_state: EyeClosureClass = EyeClosureClass.OPEN
    active_closure_ms: float = 0.0
    microsleep_active: bool = False
    microsleep_count_session: int = 0
    yawn_active: bool = False
    yawns_per_min: float = 0.0
    head_nod_detected: bool = False
    gaze_zone: CabGazeZone = CabGazeZone.UNKNOWN
    distraction_duration_s: float = 0.0
    head_pose: HeadPose = Field(default_factory=HeadPose)
    quality: QualityMetrics = Field(default_factory=QualityMetrics)
    fatigue_index: float = 0.0
    fatigue_level: FatigueLevel = FatigueLevel.ALERT
    xai: XaiBreakdown = Field(default_factory=XaiBreakdown)
    latency: PipelineLatency = Field(default_factory=PipelineLatency)
    overlay: Optional[LandmarkOverlay] = None
    blendshapes_top: Dict[str, float] = Field(default_factory=dict)