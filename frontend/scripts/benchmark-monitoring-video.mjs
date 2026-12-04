#!/usr/bin/env node
/**
 * Phase 09 Observational Monitoring Video Benchmark Harness CLI.
 *
 * Enforces strict separation between:
 *  - detector_accuracy ("NOT VERIFIED" without labeled video ground truth)
 *  - temporal_aggregation_correctness (tested in backend pytest suite)
 *  - attention_inference ("NOT MEASURED" - observational telemetry only)
 */

const SCENARIOS = [
  {
    id: "BM01_NORMAL_FORWARD",
    observable_label: "FACE_PRESENT / HEAD_FORWARD",
  },
  {
    id: "BM02_SUSTAINED_ABSENCE",
    observable_label: "PROLONGED_ABSENCE_SIGNAL",
  },
  {
    id: "BM03_BRIEF_ABSENCE_BELOW_THRESHOLD",
    observable_label: "NO_ANOMALY_BELOW_THRESHOLD",
  },
  {
    id: "BM04_SUSTAINED_HEAD_AWAY",
    observable_label: "POSSIBLE_ATTENTION_DROP (away)",
  },
  {
    id: "BM05_SUSTAINED_HEAD_DOWN",
    observable_label: "POSSIBLE_ATTENTION_DROP (head_down)",
  },
  {
    id: "BM06_PROLONGED_EYE_CLOSURE",
    observable_label: "PROLONGED_EYE_CLOSURE",
  },
  {
    id: "BM07_PERSISTENT_MULTI_FACE",
    observable_label: "MULTIPLE_PERSON_SIGNAL",
  },
  {
    id: "BM08_TRANSIENT_SINGLE_MULTI_FACE",
    observable_label: "TRANSIENT_MULTI_FACE_IGNORED",
  },
  {
    id: "BM09_LOW_VISIBILITY_EXCLUSION",
    observable_label: "LOW_VISIBILITY_EXCLUDED",
  },
  {
    id: "BM10_CAMERA_OCCLUDED_HEURISTIC",
    observable_label: "CAMERA_QUALITY_WARNING (heuristic)",
  },
  {
    id: "BM11_MISSING_DATA_GAP_CUT",
    observable_label: "MISSING_GAP_ZERO_CREDIT",
  },
  {
    id: "BM12_MEDIUM_WINDOW_REPEATED",
    observable_label: "MEDIUM_WINDOW_POSSIBLE_ATTENTION_DROP",
  },
]

const args = process.argv.slice(2)
const isDryRun = args.includes("--dry-run")

const output = {
  protocol_version: "phase09_v1",
  mode: isDryRun ? "dry-run" : "manifest",
  detector_accuracy: "NOT VERIFIED",
  temporal_aggregation_correctness:
    "NOT VERIFIED (run pytest backend/tests/test_monitoring_benchmark.py)",
  attention_inference: "NOT MEASURED",
  limitations: [
    "2 FPS MediaPipe sampling cannot measure blink rate (blinks/min) or clinical PERCLOS.",
    "Iris/gaze offsets remain uncalibrated estimates unless per-user calibration is performed.",
    "Heuristic confidence scores are not calibrated probabilities.",
    "Observational telemetry never concludes human attention, distraction, or cheating.",
  ],
  scenario_count: SCENARIOS.length,
  scenarios: SCENARIOS,
}

console.log(JSON.stringify(output, null, 2))
