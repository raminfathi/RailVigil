import json
import queue
import select
import threading
import time
from typing import Any, Dict, Optional
import urllib.request
import websocket

from app.models.telemetry import CalibrationProfile


class PerceptionIPCClient:
    """
    Non-blocking threaded WebSocket client streaming BiometricFrames to Go Vital Engine
    and receiving downstream control commands (Stress Lab, Calibration, View Mode).
    """

    def __init__(self, ws_url: str, api_base_url: str = "http://localhost:8080") -> None:
        self.ws_url = ws_url
        self.api_base_url = api_base_url.rstrip("/")
        self._send_q: "queue.Queue[str]" = queue.Queue(maxsize=2)
        self.cmd_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self._stop_evt = threading.Event()
        self._connected = threading.Event()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def publish_json(self, json_str: str, priority: bool = False) -> None:
        """Drop oldest unsent packet if socket lags so CPU inference stays at 30+ FPS."""
        if self._send_q.full():
            if not priority:
                return
            try:
                self._send_q.get_nowait()
            except queue.Empty:
                pass
        try:
            self._send_q.put_nowait(json_str)
        except queue.Full:
            pass

    def fetch_driver_profile(self, driver_id: str) -> Optional[CalibrationProfile]:
        try:
            req = urllib.request.Request(
                f"{self.api_base_url}/api/profiles",
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                items = json.loads(resp.read().decode("utf-8"))
            if not isinstance(items, list):
                return None
            for item in items:
                if item.get("driver_id") == driver_id:
                    return CalibrationProfile(
                        driver_id=driver_id,
                        calibrated=True,
                        ear_open=float(item.get("ear_open", 0.30)),
                        ear_closed=float(item.get("ear_closed", 0.14)),
                        neutral_pitch_deg=float(item.get("neutral_pitch_deg", 0.0)),
                        neutral_yaw_deg=float(item.get("neutral_yaw_deg", 0.0)),
                        neutral_roll_deg=float(item.get("neutral_roll_deg", 0.0)),
                        created_at_unix=float(item.get("updated_at_ms", 0)) / 1000.0,
                    )
        except Exception:
            pass
        return None

    def sync_driver_profile_async(self, prof: CalibrationProfile) -> None:
        def _post() -> None:
            try:
                payload = json.dumps(
                    {
                        "driver_id": prof.driver_id,
                        "ear_open": prof.ear_open,
                        "ear_closed": prof.ear_closed,
                        "neutral_pitch_deg": prof.neutral_pitch_deg,
                        "neutral_yaw_deg": prof.neutral_yaw_deg,
                        "neutral_roll_deg": prof.neutral_roll_deg,
                        "updated_at_ms": int(time.time() * 1000),
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    f"{self.api_base_url}/api/profiles",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                urllib.request.urlopen(req, timeout=2.5).close()
            except Exception:
                pass

        threading.Thread(target=_post, daemon=True).start()

    def _run_loop(self) -> None:
        last_err_t = 0.0
        while not self._stop_evt.is_set():
            ws: Optional[websocket.WebSocket] = None
            try:
                ws = websocket.create_connection(
                    self.ws_url,
                    timeout=3.0,
                    http_no_proxy=["localhost", "127.0.0.1", "go-vital-engine"],
                )
                ws.settimeout(0.5)
                self._connected.set()
                print(f"[IPC] Connected to Go Vital Engine: {self.ws_url}")

                while not self._stop_evt.is_set():
                    try:
                        msg = self._send_q.get(timeout=0.03)
                        ws.send(msg)
                    except queue.Empty:
                        pass

                    while ws.sock is not None:
                        readable, _, _ = select.select([ws.sock], [], [], 0.005)
                        if not readable:
                            break
                        try:
                            rx = ws.recv()
                            if rx:
                                self.cmd_queue.put(json.loads(rx))
                            else:
                                break
                        except (websocket.WebSocketTimeoutException, TimeoutError):
                            break
            except Exception as exc:
                self._connected.clear()
                now = time.monotonic()
                if (now - last_err_t) > 5.0:
                    last_err_t = now
                    print(f"[IPC WARN] Disconnected ({type(exc).__name__}: {exc}); retrying...")
                time.sleep(1.5)
            finally:
                self._connected.clear()
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass

    def close(self) -> None:
        self._stop_evt.set()
        try:
            self._thread.join(timeout=1.5)
        except KeyboardInterrupt:
            pass