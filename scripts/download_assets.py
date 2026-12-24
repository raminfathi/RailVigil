#!/usr/bin/env python3
"""Download required zero-training CPU inference assets for RailVigil."""

from pathlib import Path
import urllib.request
import sys

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "py-perception-worker" / "models"
MODEL_PATH = MODEL_DIR / "face_landmarker.task"

MEDIAPIPE_FACE_LANDMARKER_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_landmarker/face_landmarker/float16/1/face_landmarker.task"
)


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1_000_000:
        print(f"[OK] Model already exists: {dest} ({dest.stat().st_size / 1e6:.2f} MB)")
        return

    print(f"[DL] Downloading MediaPipe Face Landmarker from:\n     {url}")
    try:
        urllib.request.urlretrieve(url, dest)
        size_mb = dest.stat().st_size / 1e6
        print(f"[OK] Saved to {dest} ({size_mb:.2f} MB)")
    except Exception as exc:
        print(f"[ERR] Download failed: {exc}", file=sys.stderr)
        print(
            "Manual fallback: download 'face_landmarker.task' from Google MediaPipe Models "
            f"and place it at:\n  {dest}",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    download_file(MEDIAPIPE_FACE_LANDMARKER_URL, MODEL_PATH)