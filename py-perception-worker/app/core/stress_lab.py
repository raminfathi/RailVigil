import math
import time
from typing import Tuple
import cv2
import numpy as np
from app.models.telemetry import StressConfig


class CabStressLab:
    """Injects realistic railway cab visual disturbances for robustness testing."""

    def __init__(self) -> None:
        self._start_t = time.monotonic()

    def apply(
        self, frame_bgr: np.ndarray, cfg: StressConfig
    ) -> Tuple[np.ndarray, bool]:
        """Returns (disturbed_frame, frame_dropped)."""
        if cfg.camera_drop:
            blank = np.zeros_like(frame_bgr)
            return blank, True

        out = frame_bgr
        t = time.monotonic() - self._start_t

        if cfg.tunnel_blackout:
            # Simulates sudden dark cab illumination (~15% ambient + sensor noise)
            dark = (out.astype(np.float32) * 0.16).astype(np.uint8)
            noise = np.random.normal(0, 5.0, dark.shape).astype(np.int16)
            out = np.clip(dark.astype(np.int16) + noise, 0, 255).astype(np.uint8)

        if cfg.bridge_strobe:
            # Simulates 6 Hz railway overhead mast / bridge shadow flickering
            mod = 0.30 + 0.70 * (0.5 * (1.0 + math.sin(2.0 * math.pi * 6.0 * t)))
            out = np.clip(out.astype(np.float32) * mod, 0, 255).astype(np.uint8)

        if cfg.sun_glare:
            # Simulates low-angle sun glare streak across upper-left windshield
            h, w = out.shape[:2]
            overlay = out.copy()
            cx = int(w * (0.25 + 0.15 * math.sin(t * 0.8)))
            cv2.circle(overlay, (cx, int(h * 0.25)), int(min(h, w) * 0.45), (235, 245, 255), -1)
            out = cv2.addWeighted(out, 0.65, overlay, 0.35, 0)

        if cfg.cab_vibration_blur:
            # Simulates high-speed track joint vibration directional motion blur
            k = 7
            kernel = np.zeros((k, k), dtype=np.float32)
            kernel[k // 2, :] = 1.0 / k
            out = cv2.filter2D(out, -1, kernel)

        return out, False