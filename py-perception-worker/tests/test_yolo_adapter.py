import numpy as np
from app.adapters.yolo_onnx import decode_yolov8_drowsiness_tensor


def test_yolov8_onnx_tensor_decoder():
    # Shape (1, 4 + 4 classes, 3 anchor boxes)
    tensor = np.zeros((1, 8, 3), dtype=np.float32)
    # Box 1 predicts class 2 ('eyes_closed') with confidence 0.89
    tensor[0, 4 + 2, 1] = 0.89
    detected, label, conf = decode_yolov8_drowsiness_tensor(tensor, conf_thresh=0.35)
    assert detected is True
    assert label == "eyes_closed"
    assert abs(conf - 0.89) < 1e-4