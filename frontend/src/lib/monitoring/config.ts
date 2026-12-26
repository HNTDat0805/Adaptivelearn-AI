/**
 * Centralized configuration for client-side MediaPipe FaceLandmarker monitoring.
 * Reads public environment overrides (import.meta.env.VITE_MEDIAPIPE_*) and
 * supports merging centralized backend /api/v1/monitoring/config thresholds.
 */

export interface MediaPipeMonitoringConfig {
  enabled: boolean
  monitoringContext?: "ONLINE_CLASSROOM" | "ASSESSMENT_ATTEMPT"
  modelAssetPath: string
  modelFallbackAssetPath: string
  wasmBasePath: string
  wasmFallbackBasePath: string
  schemaVersion: string
  modelVersion: string
  clientProcessingVersion: string
  processingFps: number
  minFps: number
  maxInferenceTimeMs: number
  lowSpecCpuCoresThreshold: number
  lowSpecMemoryGbThreshold: number
  minFaceDetectionConfidence: number
  minFacePresenceConfidence: number
  minTrackingConfidence: number
  maxFacesToDetect: number
  multiFaceMinConsecutiveFrames: number
  multiFaceMinSustainedMs: number
  multiFaceOverlapIouThreshold: number
  multiFaceMinAreaRatio: number
  headAwayLossGraceMs: number
  absenceRecoveryMinFrames: number
  headYawThresholdDegrees: number
  headPitchThresholdDegrees: number
  offScreenGazeThresholdRatio: number
  offScreenSustainedMs: number
  noFaceSustainedMs: number
  eyeBlinkThreshold: number
  prolongedEyeClosureMs: number
  darkFrameVarianceThreshold: number
  darkFrameMeanThreshold: number
  heartbeatIntervalMs: number
  opticalPresenceHeartbeatMs: number
  multiFaceRepeatMs: number
  headDownThresholdSeconds: number
  gazeHysteresisFrames: number
}

export interface ServerMonitoringConfigDTO {
  mediapipe_enabled: boolean
  processing_fps: number
  face_absence_threshold_seconds: number
  off_screen_gaze_threshold_seconds: number
  head_down_threshold_seconds?: number
  eye_closure_threshold_seconds?: number
  head_yaw_threshold_degrees: number
  head_pitch_threshold_degrees: number
  confidence_threshold: number
  retention_days: number
  default_schema_version?: string
  supported_schema_versions?: string[]
  default_model_version?: string
  supported_model_versions?: string[]
  default_client_processing_version?: string
  supported_client_processing_versions?: string[]
}

function readEnvString(key: string, fallback: string): string {
  try {
    const env = (import.meta as { env?: Record<string, string | undefined> })
      .env
    const val = env?.[key]
    return val?.trim() ? val.trim() : fallback
  } catch {
    return fallback
  }
}

function readEnvNumber(
  key: string,
  fallback: number,
  min: number,
  max: number,
): number {
  const raw = readEnvString(key, "")
  if (!raw) return fallback
  const parsed = Number(raw)
  if (!Number.isFinite(parsed)) return fallback
  return Math.max(min, Math.min(max, parsed))
}

function readEnvBoolean(key: string, fallback: boolean): boolean {
  const raw = readEnvString(key, "").toLowerCase()
  if (raw === "true" || raw === "1") return true
  if (raw === "false" || raw === "0") return false
  return fallback
}

export function getDefaultMediaPipeConfig(): MediaPipeMonitoringConfig {
  return {
    enabled: readEnvBoolean("VITE_MEDIAPIPE_ENABLED", true),
    monitoringContext: "ASSESSMENT_ATTEMPT",
    modelAssetPath: readEnvString(
      "VITE_MEDIAPIPE_MODEL_PATH",
      "/models/face_landmarker.task",
    ),
    modelFallbackAssetPath: readEnvString(
      "VITE_MEDIAPIPE_MODEL_FALLBACK_PATH",
      "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
    ),
    wasmBasePath: readEnvString("VITE_MEDIAPIPE_WASM_PATH", "/mediapipe/wasm"),
    wasmFallbackBasePath: readEnvString(
      "VITE_MEDIAPIPE_WASM_FALLBACK_PATH",
      "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3/wasm",
    ),
    schemaVersion: readEnvString("VITE_MONITORING_SCHEMA_VERSION", "1.0"),
    modelVersion: readEnvString(
      "VITE_MEDIAPIPE_MODEL_VERSION",
      "face_landmarker_float16_v1",
    ),
    clientProcessingVersion: readEnvString(
      "VITE_MONITORING_CLIENT_PROCESSING_VERSION",
      "mediapipe_cv_v1",
    ),
    processingFps: readEnvNumber("VITE_MEDIAPIPE_FPS", 2, 0.2, 15),
    minFps: readEnvNumber("VITE_MEDIAPIPE_MIN_FPS", 0.5, 0.2, 5),
    maxInferenceTimeMs: readEnvNumber(
      "VITE_MEDIAPIPE_MAX_INFERENCE_MS",
      180,
      30,
      2000,
    ),
    lowSpecCpuCoresThreshold: readEnvNumber(
      "VITE_MEDIAPIPE_LOW_SPEC_CPU_CORES",
      2,
      1,
      16,
    ),
    lowSpecMemoryGbThreshold: readEnvNumber(
      "VITE_MEDIAPIPE_LOW_SPEC_MEMORY_GB",
      2,
      1,
      32,
    ),
    minFaceDetectionConfidence: readEnvNumber(
      "VITE_MEDIAPIPE_MIN_CONFIDENCE",
      0.5,
      0.1,
      0.99,
    ),
    minFacePresenceConfidence: 0.65,
    minTrackingConfidence: 0.65,
    maxFacesToDetect: 4,
    multiFaceMinConsecutiveFrames: readEnvNumber(
      "VITE_MEDIAPIPE_MULTI_FACE_MIN_FRAMES",
      3,
      1,
      10,
    ),
    multiFaceMinSustainedMs: readEnvNumber(
      "VITE_MEDIAPIPE_MULTI_FACE_SUSTAINED_MS",
      1500,
      0,
      10000,
    ),
    multiFaceOverlapIouThreshold: readEnvNumber(
      "VITE_MEDIAPIPE_MULTI_FACE_IOU",
      0.3,
      0.1,
      0.9,
    ),
    multiFaceMinAreaRatio: readEnvNumber(
      "VITE_MEDIAPIPE_MULTI_FACE_MIN_AREA",
      0.008,
      0.001,
      0.2,
    ),
    headAwayLossGraceMs: readEnvNumber(
      "VITE_MEDIAPIPE_HEAD_AWAY_LOSS_GRACE_MS",
      2000,
      0,
      15000,
    ),
    absenceRecoveryMinFrames: readEnvNumber(
      "VITE_MEDIAPIPE_ABSENCE_RECOVERY_FRAMES",
      3,
      1,
      6,
    ),
    headYawThresholdDegrees: readEnvNumber(
      "VITE_MEDIAPIPE_HEAD_YAW_DEG",
      18,
      5,
      75,
    ),
    headPitchThresholdDegrees: readEnvNumber(
      "VITE_MEDIAPIPE_HEAD_PITCH_DEG",
      20,
      5,
      75,
    ),
    offScreenGazeThresholdRatio: 0.32,
    offScreenSustainedMs: 4000,
    noFaceSustainedMs: 3000,
    eyeBlinkThreshold: readEnvNumber(
      "VITE_MEDIAPIPE_EYE_BLINK_THRESHOLD",
      0.65,
      0.3,
      0.95,
    ),
    prolongedEyeClosureMs: readEnvNumber(
      "VITE_MEDIAPIPE_PROLONGED_EYE_CLOSURE_MS",
      3000,
      1000,
      30000,
    ),
    darkFrameVarianceThreshold: 12,
    darkFrameMeanThreshold: 10,
    heartbeatIntervalMs: 10000,
    opticalPresenceHeartbeatMs: 4000,
    multiFaceRepeatMs: 1500,
    headDownThresholdSeconds: 12,
    gazeHysteresisFrames: 2,
  }
}

export function mergeServerMonitoringConfig(
  base: MediaPipeMonitoringConfig,
  serverCfg?: Partial<ServerMonitoringConfigDTO> | null,
): MediaPipeMonitoringConfig {
  if (!serverCfg) return base
  return {
    ...base,
    enabled: serverCfg.mediapipe_enabled ?? base.enabled,
    processingFps: serverCfg.processing_fps
      ? Math.max(base.minFps, Math.min(15, serverCfg.processing_fps))
      : base.processingFps,
    minFaceDetectionConfidence:
      typeof serverCfg.confidence_threshold === "number"
        ? Math.max(0.1, Math.min(0.99, serverCfg.confidence_threshold))
        : base.minFaceDetectionConfidence,
    headYawThresholdDegrees:
      typeof serverCfg.head_yaw_threshold_degrees === "number"
        ? serverCfg.head_yaw_threshold_degrees
        : base.headYawThresholdDegrees,
    headPitchThresholdDegrees:
      typeof serverCfg.head_pitch_threshold_degrees === "number"
        ? serverCfg.head_pitch_threshold_degrees
        : base.headPitchThresholdDegrees,
    noFaceSustainedMs:
      typeof serverCfg.face_absence_threshold_seconds === "number"
        ? Math.max(1000, serverCfg.face_absence_threshold_seconds * 1000)
        : base.noFaceSustainedMs,
    offScreenSustainedMs:
      typeof serverCfg.off_screen_gaze_threshold_seconds === "number"
        ? Math.max(1000, serverCfg.off_screen_gaze_threshold_seconds * 1000)
        : base.offScreenSustainedMs,
    headDownThresholdSeconds:
      typeof serverCfg.head_down_threshold_seconds === "number"
        ? Math.max(1, serverCfg.head_down_threshold_seconds)
        : base.headDownThresholdSeconds,
    prolongedEyeClosureMs:
      typeof serverCfg.eye_closure_threshold_seconds === "number"
        ? Math.max(1000, serverCfg.eye_closure_threshold_seconds * 1000)
        : base.prolongedEyeClosureMs,
    schemaVersion:
      serverCfg.default_schema_version?.trim() || base.schemaVersion,
    modelVersion: serverCfg.default_model_version?.trim() || base.modelVersion,
    clientProcessingVersion:
      serverCfg.default_client_processing_version?.trim() ||
      base.clientProcessingVersion,
  }
}
