#!/usr/bin/env python3
"""
RailVigil Scientific Benchmark & Dataset Evaluation Script
==========================================================
Evaluates the full CPU perception + temporal biometrics + XAI pipeline against
labeled driver vigilance video datasets (e.g., YawDD, UTA-RLDD) organized as:

    <dataset_dir>/
      alert/   (*.mp4, *.avi, *.mov, *.mkv)
      drowsy/  (*.mp4, *.avi, *.mov, *.mkv)

Outputs Accuracy, Precision, Recall, Specificity, F1-Score, False Alarms/Hour,
and P50/P95/P99 CPU inference latency (ms), bridging the IJRARE 2024 YOLOv7/v8
research benchmark directly to RailVigil's temporal clinical pipeline.

Usage:
    # Quick verification without external videos:
    python scripts/evaluate_dataset.py --synthetic-demo

    # Evaluate real YawDD / UTA-RLDD video folder:
    python scripts/evaluate_dataset.py --dataset-dir data/yawdd --engine mediapipe
    python scripts/evaluate_dataset.py --dataset-dir data/yawdd --engine yolo-onnx --onnx-weights models/best.onnx
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import sys
import time
from typing import Dict, List, Optional, Sequence, Tuple
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WORKER_DIR = ROOT / "py-perception-worker"
if str(WORKER_DIR) not in sys.path:
    sys.path.insert(0, str(WORKER_DIR))

from app.core.biometrics import ClinicalBiometricsAnalyzer
from app.core.geometry import compensate_ear_for_pose, normalize_ear
from app.core.landmarker import BasePerceptionEngine, RawPerceptionOutput
from app.core.quality_gate import SensorQualityGate
from app.core.xai_engine import ExplainableFatigueEngine
from app.main import DEFAULT_MODEL, create_perception_engine

VIDEO_EXTS = {".mp4", ".avi", ".mkv", ".mov", ".webm"}


@dataclass
class ClipEvaluation:
    clip_name: str
    ground_truth: str  # "alert" | "drowsy"
    predicted: str     # "alert" | "drowsy"
    duration_sec: float
    frames_processed: int
    peak_fatigue_index: float
    max_perclos_p80: float
    microsleep_count: int
    alarm_episodes: int
    mean_inf_ms: float


@dataclass
class DatasetBenchmarkReport:
    engine: str
    fatigue_threshold: float
    clips_total: int
    tp: int
    fp: int
    tn: int
    fn: int
    accuracy: float
    precision: float
    recall: float
    specificity: float
    f1_score: float
    false_alarms_per_hour: float
    alert_hours_evaluated: float
    mean_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    effective_fps: float
    clips: List[ClipEvaluation]


def compute_evaluation_metrics(
    clips: Sequence[ClipEvaluation],
    all_latencies_ms: Sequence[float],
    engine: str,
    fatigue_threshold: float,
) -> DatasetBenchmarkReport:
    tp = sum(1 for c in clips if c.ground_truth == "drowsy" and c.predicted == "drowsy")
    fn = sum(1 for c in clips if c.ground_truth == "drowsy" and c.predicted == "alert")
    tn = sum(1 for c in clips if c.ground_truth == "alert" and c.predicted == "alert")
    fp = sum(1 for c in clips if c.ground_truth == "alert" and c.predicted == "drowsy")

    total = max(1, tp + fp + tn + fn)
    accuracy = (tp + tn) / total
    precision = tp / max(1, tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / max(1, tp + fn) if (tp + fn) > 0 else 0.0
    specificity = tn / max(1, tn + fp) if (tn + fp) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    alert_sec = sum(c.duration_sec for c in clips if c.ground_truth == "alert")
    alert_hours = alert_sec / 3600.0
    false_alarm_episodes = sum(c.alarm_episodes for c in clips if c.ground_truth == "alert")
    fa_per_hour = (false_alarm_episodes / alert_hours) if alert_hours > 1e-6 else 0.0

    if all_latencies_ms:
        arr = np.asarray(all_latencies_ms, dtype=np.float64)
        mean_ms = float(np.mean(arr))
        p50_ms = float(np.percentile(arr, 50))
        p95_ms = float(np.percentile(arr, 95))
        p99_ms = float(np.percentile(arr, 99))
        eff_fps = 1000.0 / max(mean_ms, 0.1)
    else:
        mean_ms = p50_ms = p95_ms = p99_ms = eff_fps = 0.0

    return DatasetBenchmarkReport(
        engine=engine,
        fatigue_threshold=fatigue_threshold,
        clips_total=len(clips),
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        accuracy=round(accuracy, 4),
        precision=round(precision, 4),
        recall=round(recall, 4),
        specificity=round(specificity, 4),
        f1_score=round(f1, 4),
        false_alarms_per_hour=round(fa_per_hour, 2),
        alert_hours_evaluated=round(alert_hours, 4),
        mean_latency_ms=round(mean_ms, 2),
        p50_latency_ms=round(p50_ms, 2),
        p95_latency_ms=round(p95_ms, 2),
        p99_latency_ms=round(p99_ms, 2),
        effective_fps=round(eff_fps, 1),
        clips=list(clips),
    )


def evaluate_video_clip(
    video_path: Path,
    ground_truth: str,
    engine: BasePerceptionEngine,
    fatigue_threshold: float,
    width: int = 480,
    height: int = 360,
    max_frames: int = 0,
) -> Tuple[ClipEvaluation, List[float]]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video clip: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not (5.0 <= fps <= 120.0):
        fps = 30.0
    dt = 1.0 / fps

    quality_gate = SensorQualityGate()
    biometrics = ClinicalBiometricsAnalyzer()
    xai_engine = ExplainableFatigueEngine()

    latencies_ms: List[float] = []
    peak_fatigue = 0.0
    max_perclos = 0.0
    microsleep_count = 0
    alarm_episodes = 0
    in_alarm = False
    sim_t = 0.0
    frames = 0

    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if frame.shape[1] != width or frame.shape[0] != height:
                frame = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)

            t0 = time.perf_counter()
            enhanced, _ = quality_gate.process_frame(frame)
            raw_out = engine.process(enhanced)
            inf_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(inf_ms)

            comp_ear = compensate_ear_for_pose(raw_out.raw_ear, raw_out.pitch_deg, raw_out.yaw_deg)
            n_ear = normalize_ear(comp_ear, 0.14, 0.30)
            bs_ap = max(0.0, min(1.0, 1.0 - raw_out.eye_blink_bs))
            fused = 0.45 * n_ear + 0.55 * bs_ap

            bio = biometrics.update(
                aperture=fused,
                mar=raw_out.raw_mar,
                jaw_open_bs=raw_out.jaw_open_bs,
                smile_bs=raw_out.mouth_smile_bs,
                rel_pitch_deg=raw_out.pitch_deg,
                rel_yaw_deg=raw_out.yaw_deg,
                face_detected=raw_out.face_detected,
                now_s=sim_t,
            )
            fatigue_idx, _, _ = xai_engine.evaluate(bio, now_s=sim_t)

            peak_fatigue = max(peak_fatigue, fatigue_idx)
            max_perclos = max(max_perclos, bio.perclos_p80)
            microsleep_count = max(microsleep_count, bio.microsleep_count_session)

            triggered = fatigue_idx >= fatigue_threshold or bio.microsleep_active
            if triggered and not in_alarm:
                alarm_episodes += 1
                in_alarm = True
            elif not triggered and fatigue_idx < (fatigue_threshold - 8.0):
                in_alarm = False

            sim_t += dt
            frames += 1
            if max_frames and frames >= max_frames:
                break
    finally:
        cap.release()

    predicted = "drowsy" if (peak_fatigue >= fatigue_threshold or microsleep_count > 0) else "alert"
    clip_eval = ClipEvaluation(
        clip_name=video_path.name,
        ground_truth=ground_truth,
        predicted=predicted,
        duration_sec=round(frames * dt, 2),
        frames_processed=frames,
        peak_fatigue_index=round(peak_fatigue, 1),
        max_perclos_p80=round(max_perclos, 1),
        microsleep_count=microsleep_count,
        alarm_episodes=alarm_episodes,
        mean_inf_ms=round(float(np.mean(latencies_ms)) if latencies_ms else 0.0, 2),
    )
    return clip_eval, latencies_ms


def run_synthetic_demo_evaluation(fatigue_threshold: float = 50.0) -> DatasetBenchmarkReport:
    """
    Runs 6 deterministic synthetic 20-second driver scenarios (3 alert, 3 drowsy)
    through the real ClinicalBiometricsAnalyzer + ExplainableFatigueEngine so the
    evaluation framework can be verified in CI or without external video datasets.
    """
    scenarios = [
        ("alert_daylight_normal_blinks", "alert", "normal"),
        ("alert_etcs_dmi_glances", "alert", "dmi_glances"),
        ("alert_speaking_smiling", "alert", "talking"),
        ("drowsy_microsleep_episode", "drowsy", "microsleep"),
        ("drowsy_heavy_blinks_and_yawn", "drowsy", "heavy_yawn"),
        ("drowsy_head_nod_and_perclos", "drowsy", "head_nod"),
    ]
    fps = 30.0
    dt = 1.0 / fps
    clips: List[ClipEvaluation] = []
    all_lat: List[float] = []

    for name, gt, pattern in scenarios:
        bio_eng = ClinicalBiometricsAnalyzer()
        xai_eng = ExplainableFatigueEngine()
        peak_f = 0.0
        max_p = 0.0
        micro_cnt = 0
        alarms = 0
        in_alarm = False
        clip_lat: List[float] = []

        for step in range(int(20.0 * fps)):
            t = step * dt
            ear = 0.30
            blink_bs = 0.04
            mar = 0.14
            jaw_bs = 0.05
            smile_bs = 0.05
            pitch = 0.0
            yaw = 2.0 * math.sin(t)

            # Natural 160ms blinks every 3.5s
            if (t % 3.5) <= 0.16:
                ear, blink_bs = 0.15, 0.85

            if pattern == "dmi_glances" and (5.0 <= t <= 6.8 or 13.0 <= t <= 14.8):
                pitch = -16.0
            elif pattern == "talking" and (4.0 <= t <= 16.0):
                mar = 0.42
                jaw_bs = 0.35
                smile_bs = 0.65
            elif pattern == "microsleep" and (8.0 <= t <= 9.8):
                ear, blink_bs = 0.11, 0.96
            elif pattern == "heavy_yawn":
                if (t % 2.2) <= 0.72 and t >= 3.0:
                    ear, blink_bs = 0.13, 0.90
                if 5.0 <= t <= 7.4 or 12.0 <= t <= 14.4:
                    mar, jaw_bs = 0.64, 0.78
            elif pattern == "head_nod":
                if (t % 1.8) <= 0.65 and t >= 2.0:
                    ear, blink_bs = 0.13, 0.90
                if 9.0 <= t <= 9.45:
                    pitch = -18.5

            t0 = time.perf_counter()
            comp = compensate_ear_for_pose(ear, pitch, yaw)
            n_ear = normalize_ear(comp, 0.14, 0.30)
            fused = 0.62 * n_ear + 0.38 * (1.0 - blink_bs)
            snap = bio_eng.update(fused, mar, jaw_bs, smile_bs, pitch, yaw, True, now_s=t)
            score, _, _ = xai_eng.evaluate(snap, now_s=t)
            lat_ms = (time.perf_counter() - t0) * 1000.0
            clip_lat.append(lat_ms)
            all_lat.append(lat_ms)

            peak_f = max(peak_f, score)
            max_p = max(max_p, snap.perclos_p80)
            micro_cnt = max(micro_cnt, snap.microsleep_count_session)

            trig = score >= fatigue_threshold or snap.microsleep_active
            if trig and not in_alarm:
                alarms += 1
                in_alarm = True
            elif not trig and score < (fatigue_threshold - 8.0):
                in_alarm = False

        pred = "drowsy" if (peak_f >= fatigue_threshold or micro_cnt > 0) else "alert"
        clips.append(
            ClipEvaluation(
                clip_name=name,
                ground_truth=gt,
                predicted=pred,
                duration_sec=20.0,
                frames_processed=int(20.0 * fps),
                peak_fatigue_index=round(peak_f, 1),
                max_perclos_p80=round(max_p, 1),
                microsleep_count=micro_cnt,
                alarm_episodes=alarms,
                mean_inf_ms=round(float(np.mean(clip_lat)), 3),
            )
        )

    return compute_evaluation_metrics(
        clips=clips,
        all_latencies_ms=all_lat,
        engine="synthetic-clinical-pipeline",
        fatigue_threshold=fatigue_threshold,
    )


def render_markdown_report(report: DatasetBenchmarkReport) -> str:
    lines = [
        f"# RailVigil Dataset Benchmark Report (`{report.engine}`)",
        "",
        "## Aggregate Classification & Real-Time Performance",
        "| Metric | Value |",
        "| :--- | :--- |",
        f"| Clips Evaluated | **{report.clips_total}** (TP={report.tp}, TN={report.tn}, FP={report.fp}, FN={report.fn}) |",
        f"| Accuracy | **{report.accuracy * 100:.2f}%** |",
        f"| Precision | **{report.precision * 100:.2f}%** |",
        f"| Recall (Sensitivity) | **{report.recall * 100:.2f}%** |",
        f"| Specificity | **{report.specificity * 100:.2f}%** |",
        f"| F1-Score | **{report.f1_score * 100:.2f}%** |",
        f"| False Alarms / Hour (Alert Clips) | **{report.false_alarms_per_hour:.2f} / hr** ({report.alert_hours_evaluated:.3f} hr) |",
        f"| CPU Latency (Mean / P50 / P95 / P99) | **{report.mean_latency_ms:.2f} / {report.p50_latency_ms:.2f} / {report.p95_latency_ms:.2f} / {report.p99_latency_ms:.2f} ms** |",
        f"| Effective Throughput | **{report.effective_fps:.1f} FPS** |",
        "",
        "## Per-Clip Breakdown",
        "| Clip | Truth | Pred | Peak Fatigue | Max PERCLOS | Microsleeps | Mean ms |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for c in report.clips:
        lines.append(
            f"| `{c.clip_name}` | {c.ground_truth} | {c.predicted} | {c.peak_fatigue_index:.1f} | "
            f"{c.max_perclos_p80:.1f}% | {c.microsleep_count} | {c.mean_inf_ms:.2f} |"
        )
    return "\n".join(lines) + "\n"


def discover_dataset_clips(dataset_dir: Path) -> List[Tuple[Path, str]]:
    found: List[Tuple[Path, str]] = []
    for label in ("alert", "drowsy"):
        sub = dataset_dir / label
        if not sub.exists():
            continue
        for p in sorted(sub.rglob("*")):
            if p.is_file() and p.suffix.lower() in VIDEO_EXTS:
                found.append((p, label))
    return found


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="RailVigil Labeled Video Dataset Benchmark (YawDD / UTA-RLDD)")
    p.add_argument("--dataset-dir", type=str, default=None, help="Directory with alert/ and drowsy/ video subfolders")
    p.add_argument("--synthetic-demo", action="store_true", help="Run built-in 6-scenario synthetic clinical validation")
    p.add_argument("--engine", choices=("mediapipe", "yolo-onnx"), default="mediapipe")
    p.add_argument("--model", type=str, default=str(DEFAULT_MODEL))
    p.add_argument("--onnx-weights", type=str, default=None)
    p.add_argument("--fatigue-threshold", type=float, default=50.0)
    p.add_argument("--max-frames-per-clip", type=int, default=0)
    p.add_argument("--json-out", type=str, default=None)
    p.add_argument("--markdown-out", type=str, default=None)
    return p


def main() -> None:
    args = build_parser().parse_args()

    if args.synthetic_demo:
        report = run_synthetic_demo_evaluation(fatigue_threshold=args.fatigue_threshold)
    else:
        if not args.dataset_dir:
            print("[ERR] Provide --dataset-dir <path> (with alert/ and drowsy/ folders) or use --synthetic-demo.", file=sys.stderr)
            sys.exit(2)
        ds_path = Path(args.dataset_dir)
        clip_paths = discover_dataset_clips(ds_path)
        if not clip_paths:
            print(f"[ERR] No video clips found under {ds_path}/alert or {ds_path}/drowsy.", file=sys.stderr)
            sys.exit(2)

        engine, engine_label = create_perception_engine(
            engine_name=args.engine,
            mediapipe_model=Path(args.model),
            onnx_weights=Path(args.onnx_weights) if args.onnx_weights else None,
        )
        clips: List[ClipEvaluation] = []
        all_lat: List[float] = []
        try:
            for idx, (clip_p, gt) in enumerate(clip_paths, start=1):
                print(f"[{idx}/{len(clip_paths)}] Evaluating ({gt}): {clip_p.name}")
                ev, lats = evaluate_video_clip(
                    video_path=clip_p,
                    ground_truth=gt,
                    engine=engine,
                    fatigue_threshold=args.fatigue_threshold,
                    max_frames=args.max_frames_per_clip,
                )
                clips.append(ev)
                all_lat.extend(lats)
        finally:
            engine.close()

        report = compute_evaluation_metrics(
            clips=clips,
            all_latencies_ms=all_lat,
            engine=engine_label,
            fatigue_threshold=args.fatigue_threshold,
        )

    md = render_markdown_report(report)
    print("\n" + md)

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")
        print(f"[OK] Saved JSON benchmark report to {out_p}")

    if args.markdown_out:
        out_m = Path(args.markdown_out)
        out_m.parent.mkdir(parents=True, exist_ok=True)
        out_m.write_text(md, encoding="utf-8")
        print(f"[OK] Saved Markdown benchmark report to {out_m}")


if __name__ == "__main__":
    main()
