# Phase 09 Observational Monitoring Benchmark Protocol

## 1. Purpose & Strict 3-Tier Separation

The Phase 09 refactor strictly separates what our automated tests verify from claims that require human-labeled video ground truth or cognitive/clinical validation:

| Dimension | Verification Status | Evidence Source |
|---|---|---|
| **Detector Accuracy** (real webcam landmarks/angles vs true physical pose) | `NOT VERIFIED` | Requires real camera recordings with external ground-truth labels; synthetic unit tests check math transforms only. |
| **Temporal Aggregation Correctness** (state continuity, gap caps, watermarks, medium windows) | `TESTED` | `backend/tests/test_monitoring_benchmark.py` (12 scenarios) + `backend/tests/test_monitoring_temporal_invariants.py` (19 invariants). |
| **Human Attention / Cheating Inference** | `NOT MEASURED` | Forbidden by system architecture. Outputs strictly report observable optical/hardware telemetry. |

---

## 2. 12 Benchmark Scenarios (`BM01`–`BM12`)

1. `BM01_NORMAL_FORWARD` — Continuous single-face forward pose (`0` anomalies).
2. `BM02_SUSTAINED_ABSENCE` — Sustained `NO_FACE` across `>= 10s` -> `PROLONGED_ABSENCE_SIGNAL`.
3. `BM03_BRIEF_ABSENCE_BELOW_THRESHOLD` — Short `< 10s` absence -> `0` anomalies.
4. `BM04_SUSTAINED_HEAD_AWAY` — Sustained head yaw/gaze away `>= 15s` -> `POSSIBLE_ATTENTION_DROP` (`head_away_or_gaze`).
5. `BM05_SUSTAINED_HEAD_DOWN` — Sustained head pitch down `>= 12s` -> `POSSIBLE_ATTENTION_DROP` (`head_down`, explicitly labeled as note-taking-sensitive).
6. `BM06_PROLONGED_EYE_CLOSURE` — Sustained `EYES_CLOSED >= 3.0s` -> `PROLONGED_EYE_CLOSURE` (never merges into off-screen gaze).
7. `BM07_PERSISTENT_MULTI_FACE` — `>= 2` `MULTIPLE_FACES_DETECTED` observations spaced `>= 0.4s` over `>= 1.5s` -> `MULTIPLE_PERSON_SIGNAL`.
8. `BM08_TRANSIENT_SINGLE_MULTI_FACE` — Single isolated frame with multiple faces -> `0` anomalies.
9. `BM09_LOW_VISIBILITY_EXCLUSION` — Dim lighting (`LOW_VISIBILITY`) -> `0` camera dropout anomalies; `0s` added to `observed_seconds` or target duration.
10. `BM10_CAMERA_OCCLUDED_HEURISTIC` — Sudden `>= 80%` edge-energy drop after `>= 6` baseline frames + `CAMERA_IMAGE_UNUSABLE` -> `CAMERA_QUALITY_WARNING` (`is_heuristic_only=True`).
11. `BM11_MISSING_DATA_GAP_CUT` — Telemetry dropout `> max_step_target` (`5.5s`) -> `0s` credited beyond gap.
12. `BM12_MEDIUM_WINDOW_REPEATED` — `>= 3` short `< 15s` micro-episodes within `W_med = 60s` (`D_med_min = 30s`) -> Medium-window `POSSIBLE_ATTENTION_DROP`.

---

## 3. Known Technical Limitations

- **2 FPS Sampling vs Eye Blinks:** Default `processingFps = 2` (500 ms period) misses fast physiological blinks (100–400 ms); therefore `PROLONGED_EYE_CLOSURE` tracks sustained multi-second eye closure only and does **not** measure blink rate or PERCLOS.
- **Uncalibrated Gaze Heuristics:** Webcam FOV, seating distance, and monitor aspect ratio are unknown without per-session screen calibration (`calibrated: false`).
- **Heuristic Confidences:** Geometry/ratio-derived confidence values include `confidence_basis` and are never treated as calibrated statistical probabilities.

---

## 4. Running the Benchmark Checks

Backend synthetic 12-scenario suite:
```bash
.\.venv\Scripts\python.exe -m pytest backend/tests/test_monitoring_benchmark.py -q
```

Frontend manifest & limitation check (`--dry-run`):
```bash
node frontend/scripts/benchmark-monitoring-video.mjs --dry-run
```

