import time
from typing import Optional, Tuple
from app.core.biometrics import BiometricSnapshot
from app.models.telemetry import FatigueLevel, XaiBreakdown


class ExplainableFatigueEngine:
    """
    Fuses acute triggers (microsleep, head-nod) and cumulative drift (PERCLOS P80,
    heavy blinks, yawns, distraction) with asymmetric smoothing & hysteresis
    to prevent alarm chattering in the cab.
    """

    def __init__(self) -> None:
        self._smoothed_score: float = 0.0
        self._nod_hold_until: float = 0.0
        self._level: FatigueLevel = FatigueLevel.ALERT

    def evaluate(
        self, bio: BiometricSnapshot, now_s: Optional[float] = None
    ) -> Tuple[float, FatigueLevel, XaiBreakdown]:
        t = now_s if now_s is not None else time.monotonic()

        if bio.head_nod_detected:
            self._nod_hold_until = t + 8.0

        # 1. Additive XAI component contributions (capped cleanly)
        # PERCLOS P80: >= 15% is clinically significant, >= 35% severe
        perclos_pts = min(40.0, (bio.perclos_p80 / 35.0) * 40.0)
        heavy_blink_pts = min(18.0, bio.heavy_blink_count_60s * 4.5)
        microsleep_pts = 45.0 if bio.microsleep_active else min(20.0, bio.microsleep_count_session * 10.0)
        head_nod_pts = 22.0 if t <= self._nod_hold_until else 0.0
        yawn_pts = min(16.0, bio.yawns_per_min * 6.0 + (4.0 if bio.yawn_active else 0.0))
        gaze_pts = (
            min(15.0, max(0.0, bio.distraction_duration_s - 2.0) * 4.0)
            if bio.distraction_duration_s > 2.0
            else 0.0
        )

        raw_total = min(
            100.0,
            perclos_pts + heavy_blink_pts + microsleep_pts + head_nod_pts + yawn_pts + gaze_pts,
        )

        # Asymmetric attack/decay filter: rises quickly on hazard, decays smoothly on recovery
        if raw_total >= self._smoothed_score:
            alpha = 0.55 if bio.microsleep_active else 0.30
        else:
            alpha = 0.08
        self._smoothed_score = (1.0 - alpha) * self._smoothed_score + alpha * raw_total
        score = round(min(100.0, max(0.0, self._smoothed_score)), 1)

        # Hysteresis state transitions
        if score >= 75.0 or bio.microsleep_active:
            self._level = FatigueLevel.CRITICAL_DROWSINESS
        elif score >= 50.0 and self._level != FatigueLevel.CRITICAL_DROWSINESS:
            self._level = FatigueLevel.HIGH_FATIGUE
        elif self._level == FatigueLevel.CRITICAL_DROWSINESS and score < 65.0:
            self._level = FatigueLevel.HIGH_FATIGUE
        elif score >= 25.0 and self._level == FatigueLevel.ALERT:
            self._level = FatigueLevel.MILD_FATIGUE
        elif self._level == FatigueLevel.HIGH_FATIGUE and score < 42.0:
            self._level = FatigueLevel.MILD_FATIGUE
        elif self._level == FatigueLevel.MILD_FATIGUE and score < 18.0:
            self._level = FatigueLevel.ALERT
 
        factors = {
            "PERCLOS_P80": perclos_pts,
            "HEAVY_BLINKS": heavy_blink_pts,
            "MICROSLEEP": microsleep_pts,
            "HEAD_NOD": head_nod_pts,
            "YAWN_CLUSTER": yawn_pts,
            "GAZE_DISTRACTION": gaze_pts,
        }
        dominant = max(factors, key=factors.get)
        if factors[dominant] < 1.0:
            dominant = "NONE"

        xai = XaiBreakdown(
            perclos_pts=round(perclos_pts, 1),
            heavy_blink_pts=round(heavy_blink_pts, 1),
            microsleep_pts=round(microsleep_pts, 1),
            head_nod_pts=round(head_nod_pts, 1),
            yawn_pts=round(yawn_pts, 1),
            gaze_distraction_pts=round(gaze_pts, 1),
            total_score=score,
            dominant_factor=dominant,
        )
        return score, self._level, xai