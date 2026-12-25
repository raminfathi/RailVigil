# Sample Video Data (Local Only — Git Ignored)

Place local test videos (`.mp4`, `.avi`, `.mov`, `.mkv`) inside this directory to benchmark `RailVigil` without a live webcam:

```bash
PYTHONPATH=py-perception-worker python -m app.main --source video --path sample_data/test.mp4 --loop
```

For labeled dataset benchmarking (e.g., **YawDD** or **UTA-RLDD**), organize clips into `alert/` and `drowsy/` subfolders and run:

```bash
python scripts/evaluate_dataset.py --dataset-dir sample_data/benchmark_clips --engine mediapipe
```

> **Privacy Note:** Video files and snapshots in `sample_data/` are automatically excluded by `.gitignore` so personal footage is never committed to Git.
