import argparse
import base64
import json
import math
from pathlib import Path
import time
from typing import Optional
import cv2
import numpy as np

from app.core.biometrics import ClinicalBiometricsAnalyzer
from app.core.calibration import CalibrationManager, CalibrationStage
from app.core.geometry import compensate_ear_for_pose, normalize_ear
from app.core.landmarker import MediaPipePerceptionEngine, RawPerceptionOutput
from app.core.quality_gate import SensorQualityGate
from app.core.stress_lab import CabStressLab
from app.core.xai_engine import ExplainableFatigueEngine
from app.ipc_client import PerceptionIPCClient
from app.models.telemetry import (
    BiometricFrame,
    FatigueLevel,
    HeadPose,
    LandmarkOverlay,
    PipelineLatency,
    QualityMetrics,
    SensorHealth,
    StressConfig,
)
from app.video_source import VideoSource

WORKER_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = WORKER_ROOT / "models" / "face_landmarker.task"
DEFAULT_PROFILES = WORKER_ROOT / "profiles"


def synthetic_replay_raw(t: float, width: int = 480, height: int = 360) -> RawPerceptionOutput:
    """Deterministic camera-free test scenario with animated synthetic wireframe landmarks."""
    phase = t % 22.0
    ear = 0.30 + 0.01 * math.sin(t * 2.0)
    blink_bs = 0.04
    mar = 0.14
    jaw_bs = 0.05
    pitch = 0.0
    yaw = 3.0 * math.sin(t * 0.7)

    if 0.0 <= (t % 3.5) <= 0.16:
        ear, blink_bs = 0.15, 0.85

    if 6.0 <= phase < 10.0:
        if (phase % 1.4) < 0.60:
            ear, blink_bs = 0.15, 0.88
    elif 10.0 <= phase < 12.2:
        ear, blink_bs = 0.12, 0.96
    elif 13.0 <= phase < 15.8:
        mar, jaw_bs = 0.62, 0.76
    elif 17.0 <= phase < 18.5:
        pitch = -18.0
    elif 18.5 <= phase < 20.0:
        pitch = -15.0

    # Generate animated wireframe landmarks so React Cab DMI shows live eye/mouth/head motion
    cx = width * 0.5 + yaw * 1.4
    cy = height * 0.5 - pitch * 1.8
    oval = [
        [cx + 68.0 * math.cos(2 * math.pi * i / 24), cy + 88.0 * math.sin(2 * math.pi * i / 24)]
        for i in range(24)
    ]

    def eye_poly(ex: float, ey: float) -> list:
        hh = max(1.5, 16.0 * ear)
        return [
            [ex - 15.0, ey],
            [ex - 6.0, ey - hh],
            [ex + 6.0, ey - hh],
            [ex + 15.0, ey],
            [ex + 6.0, ey + hh],
            [ex - 6.0, ey + hh],
        ]

    mh = max(2.0, 20.0 * mar)
    mouth_poly = [
        [cx - 20.0, cy + 38.0],
        [cx - 8.0, cy + 38.0 - mh],
        [cx, cy + 38.0 - mh],
        [cx + 8.0, cy + 38.0 - mh],
        [cx + 20.0, cy + 38.0],
        [cx + 8.0, cy + 38.0 + mh],
        [cx, cy + 38.0 + mh],
        [cx - 8.0, cy + 38.0 + mh],
    ]

    overlay = LandmarkOverlay(
        left_eye_pts=eye_poly(cx + 28.0, cy - 16.0),
        right_eye_pts=eye_poly(cx - 28.0, cy - 16.0),
        mouth_pts=mouth_poly,
        iris_centers=[[cx - 28.0, cy - 16.0], [cx + 28.0, cy - 16.0]],
        face_oval_pts=oval,
    )

    return RawPerceptionOutput(
        face_detected=True,
        raw_ear=ear,
        raw_mar=mar,
        pitch_deg=pitch,
        yaw_deg=yaw,
        roll_deg=0.0,
        eye_blink_bs=blink_bs,
        jaw_open_bs=jaw_bs,
        mouth_smile_bs=0.05,
        overlay=overlay,
    )
def compose_preview_frame(
    raw_bgr: np.ndarray,
    enhanced_bgr: np.ndarray,
    tel: BiometricFrame,
    view_mode: str,
) -> np.ndarray:
    """Builds clean video/wireframe preview frame (zero raw face pixels in PRIVACY_WIREFRAME)."""
    h, w = enhanced_bgr.shape[:2]

    if view_mode == "PRIVACY_WIREFRAME":
        canvas = np.full((h, w, 3), (27, 16, 11), dtype=np.uint8)
    elif view_mode == "CLAHE_SPLIT":
        canvas = enhanced_bgr.copy()
        mid = w // 2
        canvas[:, :mid] = raw_bgr[:, :mid]
        cv2.line(canvas, (mid, 0), (mid, h), (255, 200, 0), 1)
        cv2.putText(canvas, "RAW", (8, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 180, 180), 1)
        cv2.putText(canvas, "CLAHE", (mid + 8, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 230, 180), 1)
    else:
        canvas = enhanced_bgr.copy()

    if tel.overlay is not None and tel.face_detected:
        if view_mode == "PRIVACY_WIREFRAME" and tel.overlay.face_oval_pts:
            oval = np.array(tel.overlay.face_oval_pts, dtype=np.int32)
            cv2.polylines(canvas, [oval], True, (75, 130, 185), 1, cv2.LINE_AA)

        eye_color = (0, 60, 255) if tel.microsleep_active else (0, 230, 130)
        for pts in (tel.overlay.left_eye_pts, tel.overlay.right_eye_pts):
            if pts:
                cv2.polylines(canvas, [np.array(pts, dtype=np.int32)], True, eye_color, 1, cv2.LINE_AA)

        if tel.overlay.mouth_pts:
            m_color = (0, 180, 255) if tel.yawn_active else (170, 170, 170)
            cv2.polylines(canvas, [np.array(tel.overlay.mouth_pts, dtype=np.int32)], True, m_color, 1, cv2.LINE_AA)

        for cx, cy in tel.overlay.iris_centers:
            cv2.circle(canvas, (int(cx), int(cy)), 2, (255, 220, 0), -1, cv2.LINE_AA)

    return canvas


def draw_standalone_hud(
    preview: np.ndarray,
    tel: BiometricFrame,
    cal_msg: str,
    view_mode: str,
    stress_cfg: StressConfig,
) -> np.ndarray:
    canvas = preview.copy()
    h, w = canvas.shape[:2]

    level_colors = {
        FatigueLevel.ALERT: (40, 180, 60),
        FatigueLevel.MILD_FATIGUE: (0, 190, 240),
        FatigueLevel.HIGH_FATIGUE: (0, 120, 255),
        FatigueLevel.CRITICAL_DROWSINESS: (30, 30, 235),
    }
    banner_col = level_colors[tel.fatigue_level]
    cv2.rectangle(canvas, (0, 0), (w, 46), (18, 22, 32), -1)
    cv2.rectangle(canvas, (0, 0), (6, 46), banner_col, -1)

    cv2.putText(
        canvas,
        f"RailVigil | {tel.fatigue_level.value} ({tel.fatigue_index:.0f}/100) | {tel.latency.fps:.1f} FPS",
        (14, 18),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.48,
        (240, 245, 255),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"PERCLOS:{tel.perclos_p80:.1f}%  nEAR:{tel.aperture_fused:.2f}  Gaze:{tel.gaze_zone.value}  Sensor:{tel.quality.health.value}",
        (14, 37),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.38,
        (180, 200, 220),
        1,
        cv2.LINE_AA,
    )

    cv2.rectangle(canvas, (0, h - 38), (w, h), (18, 22, 32), -1)
    cv2.putText(
        canvas,
        f"XAI Top: {tel.xai.dominant_factor} | {cal_msg[:48]}",
        (8, h - 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.36,
        (140, 220, 255),
        1,
        cv2.LINE_AA,
    )
    active_stress = [k for k, v in stress_cfg.model_dump().items() if v]
    stress_txt = ",".join(active_stress) if active_stress else "NONE"
    cv2.putText(
        canvas,
        f"[C]Cal [V]View:{view_mode[:7]} [1-5]Stress:{stress_txt} [Q]Quit",
        (8, h - 7),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.35,
        (165, 175, 190),
        1,
        cv2.LINE_AA,
    )
    return canvas


def encode_jpeg_b64(frame_bgr: np.ndarray, quality: int = 65) -> str:
    ok, buf = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return ""
    return base64.b64encode(buf.tobytes()).decode("ascii")


def run(args: argparse.Namespace) -> None:
    source = VideoSource(
        mode=args.source,
        video_path=Path(args.path) if args.path else None,
        cam_index=args.cam_index,
        target_width=args.width,
        target_height=args.height,
        loop=args.loop,
    )
    engine: Optional[MediaPipePerceptionEngine] = None
    if args.source != "replay":
        engine = MediaPipePerceptionEngine(Path(args.model))

    ipc: Optional[PerceptionIPCClient] = None
    if args.ws_url:
        ipc = PerceptionIPCClient(args.ws_url, api_base_url=args.api_url)

    quality_gate = SensorQualityGate()
    stress_lab = CabStressLab()
    cal_mgr = CalibrationManager(DEFAULT_PROFILES, driver_id=args.driver_id)
    biometrics = ClinicalBiometricsAnalyzer()
    xai_engine = ExplainableFatigueEngine()

    stress_cfg = StressConfig()
    view_modes = ["AR_OVERLAY", "CLAHE_SPLIT", "PRIVACY_WIREFRAME"]
    view_idx = 2 if args.privacy else 0

    seq = 0
    fps_ema = 0.0
    fps_samples = []
    inf_samples = []
    last_print_t = time.monotonic()
    last_jpeg_t = 0.0
    last_reconnect_t = 0.0
    prev_cal_stage = cal_mgr.stage

    try:
        while True:
            # Handle remote commands from Go/React
            if ipc is not None:
                while not ipc.cmd_queue.empty():
                    cmd = ipc.cmd_queue.get_nowait()
                    ctype = cmd.get("type")
                    payload = cmd.get("payload") or {}
                    if ctype == "START_CALIBRATION":
                        cal_mgr.start()
                    elif ctype == "SET_VIEW_MODE":
                        m = payload.get("mode")
                        if m in view_modes:
                            view_idx = view_modes.index(m)
                    elif ctype == "SET_STRESS":
                        for field in StressConfig.model_fields:
                            if field in payload:
                                setattr(stress_cfg, field, bool(payload[field]))

            t0 = time.perf_counter()
            pace = (not args.headless) or (args.source == "replay" and args.max_frames == 0)
            ok, frame = source.read(pace_video=pace)
            now_s = time.monotonic()

            if not ok:
                if args.source == "webcam":
                    # Stay online for Go Fail-Safe Watchdog & try reconnecting every 2s
                    if (now_s - last_reconnect_t) >= 2.0:
                        last_reconnect_t = now_s
                        source.reconnect_webcam()
                    frame = None
                else:
                    break
            t_cap = time.perf_counter()

            if args.source == "replay":
                raw_out = synthetic_replay_raw(now_s, args.width, args.height)
                q_metrics = QualityMetrics(luminance_mean=120.0, health=SensorHealth.OK, confidence=1.0)
                enhanced = np.full((args.height, args.width, 3), (27, 16, 11), dtype=np.uint8)
                raw_stressed = enhanced
                t_prep = t_inf = time.perf_counter()
            elif frame is None:
                enhanced = np.full((args.height, args.width, 3), (20, 20, 26), dtype=np.uint8)
                raw_stressed = enhanced
                q_metrics = QualityMetrics(health=SensorHealth.CAMERA_OFFLINE, confidence=0.0)
                raw_out = RawPerceptionOutput(face_detected=False)
                t_prep = t_inf = time.perf_counter()
                time.sleep(0.1)
            else:
                assert engine is not None
                raw_stressed, dropped = stress_lab.apply(frame, stress_cfg)
                if dropped:
                    enhanced = raw_stressed
                    q_metrics = QualityMetrics(health=SensorHealth.CAMERA_OFFLINE, confidence=0.0)
                    t_prep = time.perf_counter()
                    raw_out = RawPerceptionOutput(face_detected=False)
                    t_inf = time.perf_counter()
                else:
                    enhanced, q_metrics = quality_gate.process_frame(
                        raw_stressed, force_clahe=stress_cfg.force_clahe
                    )
                    t_prep = time.perf_counter()
                    raw_out = engine.process(enhanced)
                    t_inf = time.perf_counter()

            cal_stage, _ = cal_mgr.update(
                raw_ear=raw_out.raw_ear,
                pitch_deg=raw_out.pitch_deg,
                yaw_deg=raw_out.yaw_deg,
                roll_deg=raw_out.roll_deg,
                face_detected=raw_out.face_detected,
                now_s=now_s,
            )
            if (
                ipc is not None
                and prev_cal_stage != CalibrationStage.COMPLETE
                and cal_stage == CalibrationStage.COMPLETE
            ):
                ipc.sync_driver_profile_async(cal_mgr.profile)
            prev_cal_stage = cal_stage

            prof = cal_mgr.profile
            rel_pitch = raw_out.pitch_deg - prof.neutral_pitch_deg
            rel_yaw = raw_out.yaw_deg - prof.neutral_yaw_deg
            rel_roll = raw_out.roll_deg - prof.neutral_roll_deg

            comp_ear = compensate_ear_for_pose(raw_out.raw_ear, rel_pitch, rel_yaw)
            n_ear = normalize_ear(comp_ear, prof.ear_closed, prof.ear_open)

            bs_aperture = max(0.0, min(1.0, 1.0 - raw_out.eye_blink_bs))
            fused_aperture = (
                0.62 * n_ear + 0.38 * bs_aperture
                if prof.calibrated
                else 0.45 * n_ear + 0.55 * bs_aperture
            )

            bio = biometrics.update(
                aperture=fused_aperture,
                mar=raw_out.raw_mar,
                jaw_open_bs=raw_out.jaw_open_bs,
                smile_bs=raw_out.mouth_smile_bs,
                rel_pitch_deg=rel_pitch,
                rel_yaw_deg=rel_yaw,
                face_detected=raw_out.face_detected,
                now_s=now_s,
            )
            fatigue_idx, fatigue_lvl, xai = xai_engine.evaluate(bio, now_s=now_s)
            t_end = time.perf_counter()

            total_ms = (t_end - t0) * 1000.0
            inst_fps = 1000.0 / max(total_ms, 0.5)
            fps_ema = inst_fps if fps_ema == 0.0 else (0.9 * fps_ema + 0.1 * inst_fps)
            inf_ms = (t_inf - t_prep) * 1000.0

            fps_samples.append(inst_fps)
            inf_samples.append(inf_ms)

            latency = PipelineLatency(
                capture_ms=round((t_cap - t0) * 1000.0, 2),
                preprocess_ms=round((t_prep - t_cap) * 1000.0, 2),
                inference_ms=round(inf_ms, 2),
                analytics_ms=round((t_end - t_inf) * 1000.0, 2),
                total_ms=round(total_ms, 2),
                fps=round(fps_ema, 1),
            )

            tel = BiometricFrame(
                timestamp_ms=int(time.time() * 1000),
                seq=seq,
                face_detected=raw_out.face_detected,
                calibrated=prof.calibrated,
                raw_ear=round(raw_out.raw_ear, 4),
                pose_compensated_ear=round(comp_ear, 4),
                near_normalized=round(n_ear, 3),
                aperture_fused=round(fused_aperture, 3),
                raw_mar=round(raw_out.raw_mar, 3),
                jaw_open_bs=round(raw_out.jaw_open_bs, 3),
                eye_blink_bs=round(raw_out.eye_blink_bs, 3),
                perclos_p80=bio.perclos_p80,
                blink_rate_bpm=bio.blink_rate_bpm,
                heavy_blink_count_60s=bio.heavy_blink_count_60s,
                last_blink_duration_ms=bio.last_blink_duration_ms,
                eye_state=bio.eye_state,
                active_closure_ms=bio.active_closure_ms,
                microsleep_active=bio.microsleep_active,
                microsleep_count_session=bio.microsleep_count_session,
                yawn_active=bio.yawn_active,
                yawns_per_min=bio.yawns_per_min,
                head_nod_detected=bio.head_nod_detected,
                gaze_zone=bio.gaze_zone,
                distraction_duration_s=bio.distraction_duration_s,
                head_pose=HeadPose(
                    pitch_deg=round(raw_out.pitch_deg, 1),
                    yaw_deg=round(raw_out.yaw_deg, 1),
                    roll_deg=round(raw_out.roll_deg, 1),
                    rel_pitch_deg=round(rel_pitch, 1),
                    rel_yaw_deg=round(rel_yaw, 1),
                    rel_roll_deg=round(rel_roll, 1),
                ),
                quality=q_metrics,
                fatigue_index=fatigue_idx,
                fatigue_level=fatigue_lvl,
                xai=xai,
                latency=latency,
                overlay=raw_out.overlay,
                blendshapes_top=raw_out.blendshapes_top,
            )

            preview = compose_preview_frame(raw_stressed, enhanced, tel, view_modes[view_idx])

            if ipc is not None:
                payload_dict = tel.model_dump(exclude={"overlay"})
                if (now_s - last_jpeg_t) >= 0.066:  # ~15 FPS JPEG stream
                    last_jpeg_t = now_s
                    payload_dict["frame_jpeg_b64"] = encode_jpeg_b64(preview, quality=65)
                ipc.publish_json(json.dumps(payload_dict))

            seq += 1

            if (now_s - last_print_t) >= 1.0:
                last_print_t = now_s
                ipc_tag = f" | IPC={'ON' if (ipc and ipc.connected) else 'OFF'}" if ipc else ""
                print(
                    f"[seq={seq:05d}] FPS={tel.latency.fps:5.1f} | inf={tel.latency.inference_ms:5.1f}ms | "
                    f"nEAR={tel.aperture_fused:.2f} | PERCLOS={tel.perclos_p80:5.1f}% | "
                    f"Fatigue={tel.fatigue_index:5.1f} ({tel.fatigue_level.value}) | "
                    f"Top={tel.xai.dominant_factor}{ipc_tag}"
                )

            if not args.headless:
                hud = draw_standalone_hud(
                    preview, tel, cal_mgr.status_message, view_modes[view_idx], stress_cfg
                )
                cv2.imshow("RailVigil Phase 1/3 - CPU Biometric Engine", hud)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                elif key == ord("c"):
                    cal_mgr.start()
                elif key == ord("v"):
                    view_idx = (view_idx + 1) % len(view_modes)
                elif key == ord("1"):
                    stress_cfg.tunnel_blackout = not stress_cfg.tunnel_blackout
                elif key == ord("2"):
                    stress_cfg.bridge_strobe = not stress_cfg.bridge_strobe
                elif key == ord("3"):
                    stress_cfg.sun_glare = not stress_cfg.sun_glare
                elif key == ord("4"):
                    stress_cfg.cab_vibration_blur = not stress_cfg.cab_vibration_blur
                elif key == ord("5"):
                    stress_cfg.camera_drop = not stress_cfg.camera_drop

            if args.max_frames and seq >= args.max_frames:
                break
    except KeyboardInterrupt:
        print("\n[INFO] Stopped by user.")
    finally:
        if ipc is not None:
            ipc.close()
        source.close()
        if engine is not None:
            engine.close()
        if not args.headless:
            cv2.destroyAllWindows()

    if fps_samples:
        print(
            f"\n--- Benchmark Summary ({len(fps_samples)} frames) ---\n"
            f"Mean Throughput : {sum(fps_samples) / len(fps_samples):.1f} FPS\n"
            f"Mean Inference  : {sum(inf_samples) / len(inf_samples):.2f} ms/frame\n"
        )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="RailVigil CPU Biometric Perception Worker")
    p.add_argument("--source", choices=("webcam", "video", "replay"), default="webcam")
    p.add_argument("--path", type=str, default=None)
    p.add_argument("--cam-index", type=int, default=0)
    p.add_argument("--width", type=int, default=480)
    p.add_argument("--height", type=int, default=360)
    p.add_argument("--loop", action="store_true")
    p.add_argument("--driver-id", type=str, default="default_driver")
    p.add_argument("--model", type=str, default=str(DEFAULT_MODEL))
    p.add_argument("--privacy", action="store_true")
    p.add_argument("--headless", action="store_true")
    p.add_argument("--max-frames", type=int, default=0)
    p.add_argument("--ws-url", type=str, default="", help="e.g. ws://localhost:8080/ws/perception")
    p.add_argument("--api-url", type=str, default="http://localhost:8080")
    return p


if __name__ == "__main__":
    run(build_parser().parse_args())