# Sample Test Videos (Gitignored for Privacy)

Place any `.mp4` / `.avi` / `.mkv` test videos inside this directory (they are automatically ignored by `.gitignore`).

Recommended public / academic drowsiness & driver face test sources:
1. **YawDD (Yawning Detection Dataset)** — University of Ottawa (public research videos of normal driving, talking, yawning, with/without glasses).
2. **UTA-RLDD (Real-Life Drowsiness Dataset)** — Alert, Low Vigilant, Drowsy states.
3. **NTHU-DDD** — Includes infrared/night-cab illumination and glasses scenarios.
4. **Royalty-Free / CC0 clips** (e.g., Pexels / Mixkit searching `"driver face"`, `"person yawning close up"`, `"sleepy eyes"`).

Run with:
`python -m app.main --source video --path ../sample_data/test_driver.mp4 --loop`