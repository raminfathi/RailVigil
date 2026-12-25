from enum import Enum
import json
from pathlib import Path
import time
from typing import List, Optional, Tuple
import numpy as np
from app.models.telemetry import CalibrationProfile


class CalibrationStage(str, Enum):
    IDLE = "IDLE"
    LOOK_STRAIGHT_OPEN = "LOOK_STRAIGHT_OPEN"
    CLOSE_EYES_BASELINE = "CLOSE_EYES_BASELINE"
    COMPLETE = "COMPLETE"


class CalibrationManager:
    """
    8-second two-stage driver baseline calibration:
      Stage 1 (4.5s): Look straight ahead naturally -> captures EAR_open + neutral Head Pose
      Stage 2 (3.5s): Close eyes comfortably       -> captures EAR_closed
    """

    STAGE1_SEC = 4.5
    STAGE2_SEC = 3.5

    def __init__(self, profiles_dir: Path, driver_id: str = "default_driver") -> None:
        self.profiles_dir = profiles_dir
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        self.driver_id = driver_id
        self.stage: CalibrationStage = CalibrationStage.IDLE
        self._stage_start: float = 0.0
        self._open_ears: List[float] = []
        self._closed_ears: List[float] = []
        self._pitches: List[float] = []
        self._yaws: List[float] = []
        self._rolls: List[float] = []
        self.status_message: str = "Using default baseline (press [C] to calibrate)"
        self.profile: CalibrationProfile = self.load_or_default(driver_id)

    def _profile_path(self, driver_id: str) -> Path:
        safe = "".join(c for c in driver_id if c.isalnum() or c in ("_", "-")) or "default_driver"
        return self.profiles_dir / f"{safe}.json"

    def load_or_default(self, driver_id: str) -> CalibrationProfile:
        path = self._profile_path(driver_id)
        if path.exists():
            try:
                prof = CalibrationProfile.model_validate_json(path.read_text(encoding="utf-8"))
                self.status_message = f"Loaded profile '{prof.driver_id}' (open={prof.ear_open:.2f}, closed={prof.ear_closed:.2f})"
                return prof
            except Exception:
                pass
        return CalibrationProfile(driver_id=driver_id, calibrated=False)

    def save_profile(self, profile: CalibrationProfile) -> None:
        path = self._profile_path(profile.driver_id)
        path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")

    def switch_driver(
        self,
        driver_id: str,
        remote_profile: Optional[CalibrationProfile] = None,
    ) -> CalibrationProfile:
        safe = "".join(c for c in driver_id.strip() if c.isalnum() or c in ("_", "-")) or "default_driver"
        self.driver_id = safe
        self.stage = CalibrationStage.IDLE
        self._open_ears.clear()
        self._closed_ears.clear()
        self._pitches.clear()
        self._yaws.clear()
        self._rolls.clear()

        if remote_profile is not None and remote_profile.driver_id == safe:
            self.profile = remote_profile
            self.save_profile(remote_profile)
            self.status_message = (
                f"Loaded profile '{remote_profile.driver_id}' "
                f"(open={remote_profile.ear_open:.2f}, closed={remote_profile.ear_closed:.2f})"
            )
            return self.profile

        self.profile = self.load_or_default(safe)
        if not self.profile.calibrated:
            self.status_message = f"Driver '{safe}': default baseline (click Calibrate)"
        return self.profile

    def start(self, now_s: Optional[float] = None) -> None:
        t = now_s if now_s is not None else time.monotonic()
        self.stage = CalibrationStage.LOOK_STRAIGHT_OPEN
        self._stage_start = t
        self._open_ears.clear()
        self._closed_ears.clear()
        self._pitches.clear()
        self._yaws.clear()
        self._rolls.clear()
        self.status_message = "CALIBRATION 1/2: Look ahead naturally (4.5s)..."

    @property
    def is_running(self) -> bool:
        return self.stage in (
            CalibrationStage.LOOK_STRAIGHT_OPEN,
            CalibrationStage.CLOSE_EYES_BASELINE,
        )

    def update(
        self,
        raw_ear: float,
        pitch_deg: float,
        yaw_deg: float,
        roll_deg: float,
        face_detected: bool,
        now_s: Optional[float] = None,
    ) -> Tuple[CalibrationStage, float]:
        """Returns (current_stage, progress_0_to_1)."""
        if not self.is_running:
            return self.stage, 1.0 if self.profile.calibrated else 0.0

        t = now_s if now_s is not None else time.monotonic()
        elapsed = t - self._stage_start

        if self.stage == CalibrationStage.LOOK_STRAIGHT_OPEN:
            if face_detected and raw_ear > 0.05:
                self._open_ears.append(raw_ear)
                self._pitches.append(pitch_deg)
                self._yaws.append(yaw_deg)
                self._rolls.append(roll_deg)

            prog = min(1.0, elapsed / self.STAGE1_SEC)
            self.status_message = (
                f"CALIBRATION 1/2: Look at track & blink naturally ({max(0.0, self.STAGE1_SEC - elapsed):.1f}s)"
            )
            if elapsed >= self.STAGE1_SEC:
                self.stage = CalibrationStage.CLOSE_EYES_BASELINE
                self._stage_start = t
            return self.stage, prog * 0.5

        # Stage 2: Close eyes gently
        if face_detected and raw_ear > 0.01:
            self._closed_ears.append(raw_ear)

        prog = min(1.0, elapsed / self.STAGE2_SEC)
        self.status_message = (
            f"CALIBRATION 2/2: Keep eyes CLOSED gently ({max(0.0, self.STAGE2_SEC - elapsed):.1f}s)"
        )
        if elapsed >= self.STAGE2_SEC:
            self._finalize()
            return self.stage, 1.0
        return self.stage, 0.5 + prog * 0.5

    def _finalize(self) -> None:
        if len(self._open_ears) < 10 or len(self._closed_ears) < 10:
            self.stage = CalibrationStage.IDLE
            self.status_message = "Calibration failed: insufficient face frames"
            return

        # Use 75th percentile for open eyes (ignores occasional blinks during Stage 1)
        ear_open = float(np.percentile(self._open_ears, 75))
        # Use 25th percentile for closed eyes
        ear_closed = float(np.percentile(self._closed_ears, 25))

        if (ear_open - ear_closed) < 0.04:
            self.stage = CalibrationStage.IDLE
            self.status_message = "Calibration rejected: open/closed EAR too close; retry [C]"
            return

        self.profile = CalibrationProfile(
            driver_id=self.driver_id,
            calibrated=True,
            ear_open=round(ear_open, 4),
            ear_closed=round(ear_closed, 4),
            neutral_pitch_deg=round(float(np.median(self._pitches)), 2),
            neutral_yaw_deg=round(float(np.median(self._yaws)), 2),
            neutral_roll_deg=round(float(np.median(self._rolls)), 2),
            created_at_unix=time.time(),
        )
        self.save_profile(self.profile)
        self.stage = CalibrationStage.COMPLETE
        self.status_message = (
            f"Calibrated OK (open={ear_open:.3f}, closed={ear_closed:.3f})"
        )