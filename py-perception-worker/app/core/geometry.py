import math
from typing import Iterable, List, Sequence, Tuple
import cv2
import numpy as np

# Canonical MediaPipe 478 Face Landmarker Indices
RIGHT_EYE_IDX = (33, 160, 158, 133, 153, 144)
LEFT_EYE_IDX = (362, 385, 387, 263, 373, 380)
# Inner mouth corners (78, 308) + 3 vertical pairs
INNER_MOUTH_IDX = (78, 308, 82, 87, 13, 14, 312, 317)
RIGHT_IRIS_CENTER = 468
LEFT_IRIS_CENTER = 473

# Subset of Face Oval indices for clean AR / Privacy Wireframe rendering
FACE_OVAL_IDX = (
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288,
    397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136,
    172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109,
)

# 6-point canonical 3D face model (mm) for solvePnP fallback
MODEL_3D_POINTS = np.array(
    [
        (0.0, 0.0, 0.0),          # Nose tip (1)
        (0.0, -63.6, -12.5),      # Chin (152)
        (-43.3, 32.7, -26.0),     # Left eye left corner (33)
        (43.3, 32.7, -26.0),      # Right eye right corner (263)
        (-28.9, -28.9, -24.1),    # Left mouth corner (61)
        (28.9, -28.9, -24.1),     # Right mouth corner (291)
    ],
    dtype=np.float64,
)
PNP_LANDMARK_IDS = (1, 152, 33, 263, 61, 291)


def _dist2d(p1: Sequence[float], p2: Sequence[float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def compute_ear(points_6: Sequence[Sequence[float]]) -> float:
    """Compute Soukupova & Cech Eye Aspect Ratio from 6 ordered points."""
    if len(points_6) != 6:
        raise ValueError("EAR requires exactly 6 landmarks")
    p1, p2, p3, p4, p5, p6 = points_6
    horiz = _dist2d(p1, p4)
    if horiz < 1e-6:
        return 0.0
    v1 = _dist2d(p2, p6)
    v2 = _dist2d(p3, p5)
    return float((v1 + v2) / (2.0 * horiz))


def compute_mar(landmarks_xy: Sequence[Sequence[float]]) -> float:
    """Compute inner-lip Mouth Aspect Ratio resistant to outer lip thickness."""
    c_l = landmarks_xy[INNER_MOUTH_IDX[0]]
    c_r = landmarks_xy[INNER_MOUTH_IDX[1]]
    width = _dist2d(c_l, c_r)
    if width < 1e-6:
        return 0.0
    v1 = _dist2d(landmarks_xy[INNER_MOUTH_IDX[2]], landmarks_xy[INNER_MOUTH_IDX[3]])
    v2 = _dist2d(landmarks_xy[INNER_MOUTH_IDX[4]], landmarks_xy[INNER_MOUTH_IDX[5]])
    v3 = _dist2d(landmarks_xy[INNER_MOUTH_IDX[6]], landmarks_xy[INNER_MOUTH_IDX[7]])
    return float((v1 + v2 + v3) / (3.0 * width))


def extract_pose_from_matrix(matrix_4x4: np.ndarray) -> Tuple[float, float, float]:
    """
    Extract (pitch_deg, yaw_deg, roll_deg) directly from MediaPipe's 4x4 facial
    transformation matrix without Euler gimbal ambiguity.
    """
    R = np.asarray(matrix_4x4[:3, :3], dtype=np.float64)
    fx, fy, fz = float(R[0, 2]), float(R[1, 2]), float(R[2, 2])
    pitch_rad = math.atan2(fy, max(math.hypot(fx, fz), 1e-6))
    yaw_rad = math.atan2(fx, fz if abs(fz) > 1e-6 else 1e-6)
    roll_rad = math.atan2(float(R[0, 1]), float(R[1, 1]))
    return (
        math.degrees(pitch_rad),
        math.degrees(yaw_rad),
        math.degrees(roll_rad),
    )


def extract_pose_solvepnp(
    landmarks_px: Sequence[Tuple[float, float]], frame_w: int, frame_h: int
) -> Tuple[float, float, float]:
    """Fallback geometric 3D pose estimation using cv2.solvePnP."""
    image_pts = np.array(
        [landmarks_px[idx] for idx in PNP_LANDMARK_IDS], dtype=np.float64
    )
    focal_length = float(frame_w)
    cam_matrix = np.array(
        [
            [focal_length, 0.0, frame_w / 2.0],
            [0.0, focal_length, frame_h / 2.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    dist_coeffs = np.zeros((4, 1), dtype=np.float64)
    ok, rvec, _ = cv2.solvePnP(
        MODEL_3D_POINTS,
        image_pts,
        cam_matrix,
        dist_coeffs,
        flags=cv2.SOLVEPNP_ITERATIVE,
    )
    if not ok:
        return (0.0, 0.0, 0.0)
    rmat, _ = cv2.Rodrigues(rvec)
    angles, _, _, _, _, _ = cv2.RQDecomp3x3(rmat)
    return (float(angles[0]), float(angles[1]), float(angles[2]))


def compensate_ear_for_pose(
    raw_ear: float, rel_pitch_deg: float, rel_yaw_deg: float
) -> float:
    """
    Compensate 2D projected EAR for head pitch & yaw perspective foreshortening.
    """
    clamped_pitch = max(-35.0, min(35.0, rel_pitch_deg))
    clamped_yaw = max(-40.0, min(40.0, rel_yaw_deg))
    cos_pitch = max(math.cos(math.radians(clamped_pitch)), 0.72)
    cos_yaw = max(math.cos(math.radians(clamped_yaw)), 0.70)
    return float(raw_ear * (cos_yaw / cos_pitch))


def normalize_ear(ear: float, ear_closed: float, ear_open: float) -> float:
    """Normalize EAR into [0.0, 1.0] personal eyelid aperture."""
    span = max(ear_open - ear_closed, 0.04)
    val = (ear - ear_closed) / span
    return float(max(0.0, min(1.0, val)))


def pick_points(
    landmarks_norm: Sequence[Sequence[float]],
    indices: Iterable[int],
    frame_w: int,
    frame_h: int,
) -> List[List[float]]:
    return [
        [float(landmarks_norm[i][0] * frame_w), float(landmarks_norm[i][1] * frame_h)]
        for i in indices
    ]