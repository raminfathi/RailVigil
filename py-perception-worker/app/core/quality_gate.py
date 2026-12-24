from typing import Tuple
import cv2
import numpy as np
from app.models.telemetry import QualityMetrics, SensorHealth


class SensorQualityGate:
    """
    Monitors cabin illumination, contrast, and motion blur.
    Triggers Adaptive Night-Cab CLAHE only when luminance drops below threshold
    to preserve CPU cycles during normal daylight operation.
    """

    def __init__(
        self,
        low_light_thresh: float = 68.0,
        critical_dark_thresh: float = 18.0,
        blur_thresh: float = 22.0,
    ) -> None:
        self.low_light_thresh = low_light_thresh
        self.critical_dark_thresh = critical_dark_thresh
        self.blur_thresh = blur_thresh
        self._clahe = cv2.createCLAHE(clipLimit=2.6, tileGridSize=(8, 8))

    def process_frame(
        self, frame_bgr: np.ndarray, force_clahe: bool = False
    ) -> Tuple[np.ndarray, QualityMetrics]:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        lum_mean = float(np.mean(gray))
        contrast_std = float(np.std(gray))

        # Fast Laplacian variance on downscaled gray for cheap blur check
        small_gray = cv2.resize(gray, (160, 120), interpolation=cv2.INTER_AREA)
        blur_var = float(cv2.Laplacian(small_gray, cv2.CV_64F).var())

        need_clahe = force_clahe or (lum_mean < self.low_light_thresh)
        output_bgr = frame_bgr

        if need_clahe:
            ycrcb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2YCrCb)
            y_ch, cr, cb = cv2.split(ycrcb)
            y_eq = self._clahe.apply(y_ch)
            # Mild gamma boost in deep darkness
            if lum_mean < 40.0:
                lut = self._gamma_lut(0.72)
                y_eq = cv2.LUT(y_eq, lut)
            merged = cv2.merge((y_eq, cr, cb))
            output_bgr = cv2.cvtColor(merged, cv2.COLOR_YCrCb2BGR)

            # Recompute post-CLAHE luminance/contrast for gate confidence
            post_lum = float(np.mean(y_eq))
            post_std = float(np.std(y_eq))
        else:
            post_lum = lum_mean
            post_std = contrast_std

        health = SensorHealth.OK
        conf = 1.0

        if post_lum < self.critical_dark_thresh or post_std < 8.0:
            health = SensorHealth.DEGRADED
            conf = 0.20
        elif need_clahe:
            health = SensorHealth.LOW_LIGHT_CLAHE
            conf = 0.85 if blur_var >= self.blur_thresh else 0.65

        if blur_var < self.blur_thresh and health == SensorHealth.OK:
            health = SensorHealth.DEGRADED
            conf = 0.50

        metrics = QualityMetrics(
            luminance_mean=round(lum_mean, 2),
            contrast_std=round(contrast_std, 2),
            blur_laplacian_var=round(blur_var, 2),
            clahe_active=need_clahe,
            health=health,
            confidence=round(conf, 2),
        )
        return output_bgr, metrics

    @staticmethod
    def _gamma_lut(gamma: float) -> np.ndarray:
        inv = np.arange(256, dtype=np.float32) / 255.0
        table = np.clip((inv ** gamma) * 255.0, 0, 255).astype(np.uint8)
        return table