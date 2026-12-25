from pathlib import Path
from typing import Dict, Tuple
import cv2
import numpy as np

from app.core.landmarker import BasePerceptionEngine, RawPerceptionOutput


def decode_yolov8_drowsiness_tensor(
    raw_output: np.ndarray,
    conf_thresh: float = 0.35,
    class_map: Dict[int, str] | None = None,
) -> Tuple[bool, str, float]:
    """
    Decodes standard YOLOv8 ONNX output tensor of shape (1, 4 + C, N)
    into (face_detected, top_class_label, confidence).
    """
    if class_map is None:
        class_map = {0: "awake", 1: "drowsy", 2: "eyes_closed", 3: "yawn"}

    arr = np.squeeze(raw_output, axis=0)
    if arr.ndim != 2 or arr.shape[0] < 5:
        return False, "unknown", 0.0

    # Transpose (4 + C, N) -> (N, 4 + C)
    preds = arr.T
    class_scores = preds[:, 4:]
    if class_scores.size == 0:
        return False, "unknown", 0.0

    best_cls_per_box = np.argmax(class_scores, axis=1)
    best_conf_per_box = np.max(class_scores, axis=1)
    top_idx = int(np.argmax(best_conf_per_box))
    top_conf = float(best_conf_per_box[top_idx])

    if top_conf < conf_thresh:
        return False, "unknown", top_conf

    cls_id = int(best_cls_per_box[top_idx])
    return True, class_map.get(cls_id, "awake"), top_conf


class YoloOnnxPerceptionEngine(BasePerceptionEngine):
    """
    Optional YOLOv8 ONNX adapter (honoring Fakhri, Fathi, Mirabadi - IJRARE 2024)
    using OpenCV DNN CPU runtime (no PyTorch dependency required).
    """

    def __init__(self, onnx_path: Path, input_size: int = 320, conf_thresh: float = 0.35) -> None:
        if not onnx_path.exists():
            raise FileNotFoundError(f"ONNX weights not found: {onnx_path}")
        self.net = cv2.dnn.readNetFromONNX(str(onnx_path))
        self.input_size = input_size
        self.conf_thresh = conf_thresh

    def process(self, frame_bgr: np.ndarray) -> RawPerceptionOutput:
        blob = cv2.dnn.blobFromImage(
            frame_bgr,
            scalefactor=1.0 / 255.0,
            size=(self.input_size, self.input_size),
            swapRB=True,
            crop=False,
        )
        self.net.setInput(blob)
        outputs = self.net.forward()
        detected, label, conf = decode_yolov8_drowsiness_tensor(
            outputs, conf_thresh=self.conf_thresh
        )
        if not detected:
            return RawPerceptionOutput(face_detected=False)

        # Map discrete YOLOv8 classification labels to continuous biometric proxies
        ear = 0.30
        blink_bs = 0.05
        mar = 0.15
        jaw_bs = 0.05
        if label in ("eyes_closed", "drowsy"):
            ear = 0.13
            blink_bs = max(0.80, conf)
        elif label == "yawn":
            mar = 0.62
            jaw_bs = max(0.75, conf)

        return RawPerceptionOutput(
            face_detected=True,
            raw_ear=ear,
            raw_mar=mar,
            eye_blink_bs=blink_bs,
            jaw_open_bs=jaw_bs,
            blendshapes_top={"yolo_label_conf": round(conf, 3)},
        )