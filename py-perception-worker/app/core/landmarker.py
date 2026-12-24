from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
import time
from typing import Dict, List, Optional, Tuple
import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision
import numpy as np

from app.core.geometry import (
    FACE_OVAL_IDX,
    LEFT_EYE_IDX,
    LEFT_IRIS_CENTER,
    RIGHT_EYE_IDX,
    RIGHT_IRIS_CENTER,
    compute_ear,
    compute_mar,
    extract_pose_from_matrix,
    extract_pose_solvepnp,
    pick_points,
)
from app.models.telemetry import LandmarkOverlay


@dataclass
class RawPerceptionOutput:
    face_detected: bool
    raw_ear: float = 0.0
    raw_mar: float = 0.0
    pitch_deg: float = 0.0
    yaw_deg: float = 0.0
    roll_deg: float = 0.0
    eye_blink_bs: float = 0.0
    jaw_open_bs: float = 0.0
    mouth_smile_bs: float = 0.0
    blendshapes_top: Dict[str, float] = field(default_factory=dict)
    overlay: Optional[LandmarkOverlay] = None


class BasePerceptionEngine(ABC):
    """Pluggable interface enabling MediaPipe (CPU) or optional ONNX YOLOv8 backends."""

    @abstractmethod
    def process(self, frame_bgr: np.ndarray) -> RawPerceptionOutput:
        raise NotImplementedError

    def close(self) -> None:
        pass


class MediaPipePerceptionEngine(BasePerceptionEngine):
    """Zero-training CPU Face Landmarker (478 landmarks + 52 Blendshapes + 4x4 Pose)."""

    def __init__(self, model_path: Path) -> None:
        if not model_path.exists():
            raise FileNotFoundError(
                f"MediaPipe model not found at {model_path}. Run: python scripts/download_assets.py"
            )
        base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
        options = mp_vision.FaceLandmarkerOptions(
            base_options=base_options,
            running_mode=mp_vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=0.45,
            min_face_presence_confidence=0.45,
            min_tracking_confidence=0.45,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        self._landmarker = mp_vision.FaceLandmarker.create_from_options(options)
        self._last_ts_ms: int = 0

    def process(self, frame_bgr: np.ndarray) -> RawPerceptionOutput:
        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=np.ascontiguousarray(rgb),
        )

        # Strictly monotonic timestamp required by MediaPipe VIDEO mode
        ts_ms = int(time.monotonic() * 1000)
        if ts_ms <= self._last_ts_ms:
            ts_ms = self._last_ts_ms + 1
        self._last_ts_ms = ts_ms

        result = self._landmarker.detect_for_video(mp_image, ts_ms)
        if not result.face_landmarks:
            return RawPerceptionOutput(face_detected=False)

        lm_list = result.face_landmarks[0]
        norm_xy: List[Tuple[float, float]] = [(lm.x, lm.y) for lm in lm_list]
        px_xy: List[Tuple[float, float]] = [(lm.x * w, lm.y * h) for lm in lm_list]

        left_ear = compute_ear([px_xy[i] for i in LEFT_EYE_IDX])
        right_ear = compute_ear([px_xy[i] for i in RIGHT_EYE_IDX])
        raw_ear = 0.5 * (left_ear + right_ear)
        raw_mar = compute_mar(px_xy)

        if result.facial_transformation_matrixes:
            pitch, yaw, roll = extract_pose_from_matrix(
                result.facial_transformation_matrixes[0]
            )
        else:
            pitch, yaw, roll = extract_pose_solvepnp(px_xy, w, h)

        bs_map: Dict[str, float] = {}
        if result.face_blendshapes:
            for cat in result.face_blendshapes[0]:
                bs_map[cat.category_name] = float(cat.score)

        eye_blink_bs = 0.5 * (
            bs_map.get("eyeBlinkLeft", 0.0) + bs_map.get("eyeBlinkRight", 0.0)
        )
        jaw_open_bs = bs_map.get("jawOpen", 0.0)
        mouth_smile_bs = 0.5 * (
            bs_map.get("mouthSmileLeft", 0.0) + bs_map.get("mouthSmileRight", 0.0)
        )

        top_keys = (
            "eyeBlinkLeft",
            "eyeBlinkRight",
            "eyeSquintLeft",
            "eyeSquintRight",
            "jawOpen",
        )
        top_bs = {k: round(bs_map.get(k, 0.0), 3) for k in top_keys}

        iris_pts = []
        if len(px_xy) >= 478:
            iris_pts = [
                [px_xy[RIGHT_IRIS_CENTER][0], px_xy[RIGHT_IRIS_CENTER][1]],
                [px_xy[LEFT_IRIS_CENTER][0], px_xy[LEFT_IRIS_CENTER][1]],
            ]

        overlay = LandmarkOverlay(
            left_eye_pts=pick_points(norm_xy, LEFT_EYE_IDX, w, h),
            right_eye_pts=pick_points(norm_xy, RIGHT_EYE_IDX, w, h),
            mouth_pts=pick_points(norm_xy, (78, 82, 13, 312, 308, 317, 14, 87), w, h),
            iris_centers=iris_pts,
            face_oval_pts=pick_points(norm_xy, FACE_OVAL_IDX, w, h),
        )

        return RawPerceptionOutput(
            face_detected=True,
            raw_ear=raw_ear,
            raw_mar=raw_mar,
            pitch_deg=pitch,
            yaw_deg=yaw,
            roll_deg=roll,
            eye_blink_bs=eye_blink_bs,
            jaw_open_bs=jaw_open_bs,
            mouth_smile_bs=mouth_smile_bs,
            blendshapes_top=top_bs,
            overlay=overlay,
        )

    def close(self) -> None:
        self._landmarker.close()