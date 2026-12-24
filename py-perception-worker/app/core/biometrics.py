from collections import deque
from dataclasses import dataclass
import time
from typing import Deque, Optional, Tuple
from app.models.telemetry import CabGazeZone, EyeClosureClass


@dataclass
class BiometricSnapshot:
    perclos_p80: float
    blink_rate_bpm: float
    heavy_blink_count_60s: int
    last_blink_duration_ms: float
    eye_state: EyeClosureClass
    active_closure_ms: float
    microsleep_active: bool
    microsleep_count_session: int
    yawn_active: bool
    yawns_per_min: float
    head_nod_detected: bool
    gaze_zone: CabGazeZone
    distraction_duration_s: float


class ClinicalBiometricsAnalyzer:
    """
    Temporal physiological state analyzer computing NHTSA PERCLOS P80,
    eyelid closure kinematics, yawn bursts, cockpit gaze zones, and head nods.
    """

    WINDOW_SEC = 60.0
    P80_APERTURE_THRESH = 0.20          # >= 80% closed
    CLOSE_START_THRESH = 0.28
    REOPEN_HYSTERESIS_THRESH = 0.45
    NORMAL_BLINK_MAX_S = 0.38
    MICROSLEEP_MIN_S = 1.20
    YAWN_MIN_DURATION_S = 1.40

    def __init__(self) -> None:
        self._last_ts: Optional[float] = None

        # Eye closure state machine
        self._eyes_closed: bool = False
        self._closure_start_ts: float = 0.0
        self._last_blink_dur_ms: float = 0.0
        self._last_completed_class: EyeClosureClass = EyeClosureClass.OPEN
        self._microsleep_counted_this_episode: bool = False
        self._microsleep_count_session: int = 0

        # Rolling 60s windows
        # (timestamp, dt, is_p80_closed)
        self._perclos_samples: Deque[Tuple[float, float, bool]] = deque()
        # (timestamp, duration_s, is_heavy)
        self._blink_events: Deque[Tuple[float, float, bool]] = deque()
        # Yawn tracking
        self._yawn_start_ts: Optional[float] = None
        self._yawn_counted_this_episode: bool = False
        self._yawn_events: Deque[float] = deque()

        # Head-Nod & Gaze tracking
        # (timestamp, rel_pitch_deg)
        self._pitch_history: Deque[Tuple[float, float]] = deque()
        self._last_nod_ts: float = -10.0
        self._off_track_start_ts: Optional[float] = None
        self._dmi_glance_start_ts: Optional[float] = None

    def update(
        self,
        aperture: float,
        mar: float,
        jaw_open_bs: float,
        smile_bs: float,
        rel_pitch_deg: float,
        rel_yaw_deg: float,
        face_detected: bool,
        now_s: Optional[float] = None,
    ) -> BiometricSnapshot:
        t = now_s if now_s is not None else time.monotonic()
        dt = 0.033 if self._last_ts is None else max(0.001, min(0.25, t - self._last_ts))
        self._last_ts = t

        self._prune(t)

        if not face_detected:
            # Pause active microsleep timing gently without fabricating closures
            return self._snapshot(
                t=t,
                eye_state=self._last_completed_class,
                active_closure_ms=0.0,
                microsleep_active=False,
                yawn_active=False,
                head_nod=False,
                gaze_zone=CabGazeZone.UNKNOWN,
                distraction_s=0.0,
            )

        # 1. Eyelid Closure State Machine (with hysteresis)
        active_closure_ms = 0.0
        microsleep_active = False
        current_eye_state = EyeClosureClass.OPEN

        if not self._eyes_closed and aperture <= self.CLOSE_START_THRESH:
            self._eyes_closed = True
            self._closure_start_ts = t
            self._microsleep_counted_this_episode = False
        elif self._eyes_closed and aperture >= self.REOPEN_HYSTERESIS_THRESH:
            dur_s = max(0.0, t - self._closure_start_ts)
            self._eyes_closed = False
            self._last_blink_dur_ms = dur_s * 1000.0
            if dur_s >= 0.07:
                is_heavy = self.NORMAL_BLINK_MAX_S <= dur_s < self.MICROSLEEP_MIN_S
                if dur_s >= self.MICROSLEEP_MIN_S:
                    self._last_completed_class = EyeClosureClass.MICROSLEEP
                elif is_heavy:
                    self._last_completed_class = EyeClosureClass.HEAVY_BLINK
                else:
                    self._last_completed_class = EyeClosureClass.NORMAL_BLINK
                self._blink_events.append((t, dur_s, is_heavy))
            current_eye_state = self._last_completed_class

        if self._eyes_closed:
            dur_s = max(0.0, t - self._closure_start_ts)
            active_closure_ms = dur_s * 1000.0
            if dur_s >= self.MICROSLEEP_MIN_S:
                microsleep_active = True
                current_eye_state = EyeClosureClass.MICROSLEEP
                if not self._microsleep_counted_this_episode:
                    self._microsleep_counted_this_episode = True
                    self._microsleep_count_session += 1
            elif dur_s >= self.NORMAL_BLINK_MAX_S:
                current_eye_state = EyeClosureClass.HEAVY_BLINK
            else:
                current_eye_state = EyeClosureClass.NORMAL_BLINK

        # 2. PERCLOS P80 tracking (time-weighted)
        is_p80 = aperture <= self.P80_APERTURE_THRESH
        self._perclos_samples.append((t, dt, is_p80))

        # 3. Yawn Detector (MAR + jawOpen fusion, smile suppressed)
        is_yawn_frame = (mar > 0.48 and jaw_open_bs > 0.40 and smile_bs < 0.45)
        yawn_active = False
        if is_yawn_frame:
            if self._yawn_start_ts is None:
                self._yawn_start_ts = t
                self._yawn_counted_this_episode = False
            elif (t - self._yawn_start_ts) >= self.YAWN_MIN_DURATION_S:
                yawn_active = True
                if not self._yawn_counted_this_episode:
                    self._yawn_counted_this_episode = True
                    self._yawn_events.append(t)
        else:
            self._yawn_start_ts = None
            self._yawn_counted_this_episode = False

        # 4. Head-Nod Detector (sudden downward pitch drop)
        self._pitch_history.append((t, rel_pitch_deg))
        head_nod = False
        if len(self._pitch_history) >= 3 and (t - self._last_nod_ts) > 3.0:
            # Compare current pitch against max pitch in previous 0.6s
            recent_max_pitch = max(
                p for ts, p in self._pitch_history if (t - ts) <= 0.65
            )
            drop_deg = recent_max_pitch - rel_pitch_deg
            if drop_deg >= 12.0 and rel_pitch_deg <= -10.0:
                head_nod = True
                self._last_nod_ts = t

        # 5. Cab Cockpit Gaze Zones (tolerant to short ETCS DMI glances)
        gaze_zone, distraction_s = self._classify_gaze(t, rel_pitch_deg, rel_yaw_deg)

        return self._snapshot(
            t=t,
            eye_state=current_eye_state,
            active_closure_ms=active_closure_ms,
            microsleep_active=microsleep_active,
            yawn_active=yawn_active,
            head_nod=head_nod,
            gaze_zone=gaze_zone,
            distraction_s=distraction_s,
        )

    def _classify_gaze(
        self, t: float, rel_pitch_deg: float, rel_yaw_deg: float
    ) -> Tuple[CabGazeZone, float]:
        # Straight ahead track corridor
        if abs(rel_yaw_deg) <= 18.0 and -12.0 <= rel_pitch_deg <= 16.0:
            self._off_track_start_ts = None
            self._dmi_glance_start_ts = None
            return CabGazeZone.WINDSHIELD_TRACK, 0.0

        # Looking down toward ETCS DMI console (normal up to 2.5s)
        if abs(rel_yaw_deg) <= 22.0 and -28.0 <= rel_pitch_deg < -12.0:
            if self._dmi_glance_start_ts is None:
                self._dmi_glance_start_ts = t
            dmi_dur = t - self._dmi_glance_start_ts
            if dmi_dur <= 2.5:
                self._off_track_start_ts = None
                return CabGazeZone.ETCS_DMI_CONSOLE, 0.0
            # Prolonged downward look -> distraction / head droop
            if self._off_track_start_ts is None:
                self._off_track_start_ts = self._dmi_glance_start_ts + 2.5
            return CabGazeZone.DISTRACTION_PROLONGED, max(0.0, t - self._off_track_start_ts)

        # Side mirror / platform observation or far turn
        self._dmi_glance_start_ts = None
        if self._off_track_start_ts is None:
            self._off_track_start_ts = t
        off_dur = t - self._off_track_start_ts
        if off_dur <= 3.0 and abs(rel_yaw_deg) <= 38.0:
            return CabGazeZone.SIDE_OBSERVATION, off_dur
        return CabGazeZone.DISTRACTION_PROLONGED, off_dur

    def _prune(self, t: float) -> None:
        cutoff = t - self.WINDOW_SEC
        while self._perclos_samples and self._perclos_samples[0][0] < cutoff:
            self._perclos_samples.popleft()
        while self._blink_events and self._blink_events[0][0] < cutoff:
            self._blink_events.popleft()
        while self._yawn_events and self._yawn_events[0] < cutoff:
            self._yawn_events.popleft()
        while self._pitch_history and self._pitch_history[0][0] < (t - 1.5):
            self._pitch_history.popleft()

    def _snapshot(
        self,
        t: float,
        eye_state: EyeClosureClass,
        active_closure_ms: float,
        microsleep_active: bool,
        yawn_active: bool,
        head_nod: bool,
        gaze_zone: CabGazeZone,
        distraction_s: float,
    ) -> BiometricSnapshot:
        total_dt = sum(dt for _, dt, _ in self._perclos_samples)
        p80_dt = sum(dt for _, dt, closed in self._perclos_samples if closed)
        # Subtract confirmed normal fast blinks (<0.38s) so natural blinking doesn't inflate PERCLOS
        normal_blink_dt = sum(
            dur for _, dur, is_heavy in self._blink_events if not is_heavy and dur < self.NORMAL_BLINK_MAX_S
        )
        effective_p80_dt = max(0.0, p80_dt - normal_blink_dt)
        perclos_pct = (effective_p80_dt / total_dt * 100.0) if total_dt > 1.0 else 0.0

        # Calculate window coverage for BPM scaling (stabilizes early in session)
        span = max(10.0, min(self.WINDOW_SEC, total_dt))
        scale = 60.0 / span
        blink_rate_bpm = len(self._blink_events) * scale
        heavy_count = sum(1 for _, _, heavy in self._blink_events if heavy)
        yawns_per_min = len(self._yawn_events) * scale

        return BiometricSnapshot(
            perclos_p80=round(min(100.0, perclos_pct), 2),
            blink_rate_bpm=round(blink_rate_bpm, 1),
            heavy_blink_count_60s=heavy_count,
            last_blink_duration_ms=round(self._last_blink_dur_ms, 1),
            eye_state=eye_state,
            active_closure_ms=round(active_closure_ms, 1),
            microsleep_active=microsleep_active,
            microsleep_count_session=self._microsleep_count_session,
            yawn_active=yawn_active,
            yawns_per_min=round(yawns_per_min, 1),
            head_nod_detected=head_nod,
            gaze_zone=gaze_zone,
            distraction_duration_s=round(distraction_s, 2),
        )