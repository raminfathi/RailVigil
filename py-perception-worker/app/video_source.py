from pathlib import Path
import sys
import time
from typing import Optional, Tuple
import cv2
import numpy as np


class VideoSource:
    """Unified capture source supporting Webcam, looping Test Video files, or Replay."""

    def __init__(
        self,
        mode: str,
        video_path: Optional[Path] = None,
        cam_index: int = 0,
        target_width: int = 480,
        target_height: int = 360,
        loop: bool = True,
    ) -> None:
        self.mode = mode
        self.video_path = video_path
        self.cam_index = cam_index
        self.target_width = target_width
        self.target_height = target_height
        self.loop = loop
        self._cap: Optional[cv2.VideoCapture] = None
        self._native_fps: float = 30.0
        self._last_frame_t: float = 0.0
        self._pending_frame: Optional[np.ndarray] = None

        if mode == "webcam":
            self._open_webcam(cam_index)
        elif mode == "video":
            if video_path is None or not video_path.exists():
                raise FileNotFoundError(f"Video file not found: {video_path}")
            self._cap = cv2.VideoCapture(str(video_path))
            if not self._cap.isOpened():
                raise RuntimeError(f"Cannot decode video file: {video_path}")
            fps = self._cap.get(cv2.CAP_PROP_FPS)
            self._native_fps = fps if 5.0 <= fps <= 120.0 else 30.0
        elif mode == "replay":
            self._native_fps = 30.0
        else:
            raise ValueError(f"Unsupported source mode: {mode}")

    def _open_webcam(self, cam_index: int) -> None:
        backends = (
            [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]
            if sys.platform.startswith("win")
            else [cv2.CAP_ANY]
        )
        for backend in backends:
            cap = cv2.VideoCapture(cam_index, backend)
            if not cap.isOpened():
                cap.release()
                continue
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            cap.set(cv2.CAP_PROP_FPS, 30)

            for _ in range(10):
                ok, frame = cap.read()
                if ok and frame is not None and frame.size > 0:
                    self._cap = cap
                    self._pending_frame = frame
                    return
                time.sleep(0.05)
            cap.release()

        raise RuntimeError(
            f"Webcam index {cam_index} did not deliver frames on any backend.\n"
            "Check Windows Camera privacy settings / physical shutter, try '--cam-index 1', "
            "or run '--source video --path sample_data\\test.mp4 --loop' or '--source replay'."
        )

    def read(self, pace_video: bool = True) -> Tuple[bool, Optional[np.ndarray]]:
        if self.mode == "replay":
            if pace_video:
                time.sleep(1.0 / 30.0)
            return True, None

        if self._pending_frame is not None:
            frame = self._pending_frame
            self._pending_frame = None
        else:
            assert self._cap is not None
            if self.mode == "video" and pace_video and self._last_frame_t > 0:
                target_dt = 1.0 / self._native_fps
                elapsed = time.monotonic() - self._last_frame_t
                if elapsed < target_dt:
                    time.sleep(target_dt - elapsed)

            ok = False
            frame = None
            attempts = 10 if self.mode == "webcam" else 1
            for _ in range(attempts):
                ok, frame = self._cap.read()
                if ok and frame is not None:
                    break
                if self.mode == "video" and self.loop:
                    self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, frame = self._cap.read()
                    if ok and frame is not None:
                        break
                if self.mode == "webcam":
                    time.sleep(0.03)

            if not ok or frame is None:
                print(f"[WARN] VideoSource({self.mode}) ended or failed to read frame.")
                return False, None

        self._last_frame_t = time.monotonic()
        if frame.shape[1] != self.target_width or frame.shape[0] != self.target_height:
            frame = cv2.resize(
                frame,
                (self.target_width, self.target_height),
                interpolation=cv2.INTER_AREA,
            )
        return True, frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
    def reconnect_webcam(self) -> bool:
        if self.mode != "webcam":
            return False
        self.close()
        try:
            self._open_webcam(self.cam_index)
            print("[INFO] Webcam reconnected successfully.")
            return True
        except RuntimeError:
            self._cap = None
            return False