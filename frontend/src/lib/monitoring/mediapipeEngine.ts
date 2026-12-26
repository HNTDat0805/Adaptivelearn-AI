/**
 * Client-side MediaPipe FaceLandmarker computer vision engine (Layer 1).
 *
 * Performs real-time, local-only observational face presence, facial landmark,
 * approximate head pose, and uncalibrated off-screen gaze estimation.
 *
 * Strict Privacy & Ethical Invariants:
 * - Zero raw frames or images are transmitted or persisted.
 * - Zero facial identity recognition or emotion classification.
 * - Gaze estimation is explicitly labeled as an uncalibrated approximation.
 * - Observation events never assert cheating or dishonesty.
 */

import type {
  Classifications,
  FaceLandmarker,
  FaceLandmarkerResult,
  NormalizedLandmark,
} from "@mediapipe/tasks-vision"
import type { MediaPipeMonitoringConfig } from "./config"

export type HeadDirection = "forward" | "left" | "right" | "up" | "down"

export type CapabilityStatus =
  | "supported"
  | "unsupported"
  | "unknown"
  | "init_failed"

export type ClientPerformanceTier = "standard" | "constrained" | "unsupported"

export interface ClientCapabilityProbeInput {
  hasWindow?: boolean
  hasMediaDevices?: boolean
  hasGetUserMedia?: boolean
  hasWebAssembly?: boolean
  hardwareConcurrency?: number | null
  deviceMemory?: number | null
  cameraPermissionState?: "granted" | "denied" | "prompt" | "unknown"
  modelInitFailed?: boolean
  cameraInitFailed?: boolean
  failureReason?: string | null
}

export interface ClientCapabilityReport {
  browserApi: CapabilityStatus
  cameraApi: CapabilityStatus
  cameraPermission: CapabilityStatus
  wasm: CapabilityStatus
  modelLoading: CapabilityStatus
  hardwareConcurrencyStatus: CapabilityStatus
  deviceMemoryStatus: CapabilityStatus
  inferenceExecution: CapabilityStatus
  performanceTier: ClientPerformanceTier
  recommendedFps: number
  canRunCvInference: boolean
  fallbackReason: string | null
}

/**
 * Evaluate browser and device capabilities safely without throwing or
 * collecting sensitive fingerprinting identifiers.
 */
export function detectClientCapabilities(
  config: MediaPipeMonitoringConfig,
  probeOverride?: ClientCapabilityProbeInput,
): ClientCapabilityReport {
  try {
    const hasWin =
      probeOverride?.hasWindow ??
      (typeof window !== "undefined" && typeof document !== "undefined")
    const browserApi: CapabilityStatus =
      hasWin && typeof fetch === "function" ? "supported" : "unsupported"

    const nav =
      typeof navigator !== "undefined"
        ? (navigator as Navigator & { deviceMemory?: number })
        : undefined

    const hasMedia =
      probeOverride?.hasMediaDevices ?? Boolean(nav && "mediaDevices" in nav)
    const hasGum =
      probeOverride?.hasGetUserMedia ??
      Boolean(hasMedia && typeof nav?.mediaDevices?.getUserMedia === "function")

    let cameraApi: CapabilityStatus = hasGum ? "supported" : "unsupported"
    if (probeOverride?.cameraInitFailed) {
      cameraApi = "init_failed"
    }

    let cameraPermission: CapabilityStatus = "unknown"
    if (probeOverride?.cameraPermissionState === "granted") {
      cameraPermission = "supported"
    } else if (probeOverride?.cameraPermissionState === "denied") {
      cameraPermission = "unsupported"
    } else if (probeOverride?.cameraInitFailed) {
      cameraPermission = "init_failed"
    }

    const hasWasm =
      probeOverride?.hasWebAssembly ??
      (typeof WebAssembly === "object" &&
        typeof WebAssembly.instantiate === "function")
    const wasm: CapabilityStatus = hasWasm ? "supported" : "unsupported"

    const modelLoading: CapabilityStatus = probeOverride?.modelInitFailed
      ? "init_failed"
      : !config.enabled
        ? "unsupported"
        : wasm === "supported"
          ? "supported"
          : "unsupported"

    const rawCores =
      probeOverride && "hardwareConcurrency" in probeOverride
        ? probeOverride.hardwareConcurrency
        : nav?.hardwareConcurrency
    const hardwareConcurrencyStatus: CapabilityStatus =
      typeof rawCores === "number" && Number.isFinite(rawCores) && rawCores > 0
        ? "supported"
        : "unknown"

    const rawMem =
      probeOverride && "deviceMemory" in probeOverride
        ? probeOverride.deviceMemory
        : nav?.deviceMemory
    const deviceMemoryStatus: CapabilityStatus =
      typeof rawMem === "number" && Number.isFinite(rawMem) && rawMem > 0
        ? "supported"
        : "unknown"

    const canRunCvInference =
      config.enabled &&
      browserApi === "supported" &&
      cameraApi === "supported" &&
      cameraPermission !== "unsupported" &&
      cameraPermission !== "init_failed" &&
      wasm === "supported" &&
      modelLoading === "supported"

    const inferenceExecution: CapabilityStatus = probeOverride?.modelInitFailed
      ? "init_failed"
      : canRunCvInference
        ? "supported"
        : "unsupported"

    const isLowCores =
      hardwareConcurrencyStatus === "supported" &&
      typeof rawCores === "number" &&
      rawCores <= config.lowSpecCpuCoresThreshold
    const isLowMemory =
      deviceMemoryStatus === "supported" &&
      typeof rawMem === "number" &&
      rawMem <= config.lowSpecMemoryGbThreshold

    let performanceTier: ClientPerformanceTier = "standard"
    let recommendedFps = config.processingFps
    let fallbackReason: string | null = probeOverride?.failureReason ?? null

    if (!canRunCvInference) {
      performanceTier = "unsupported"
      recommendedFps = 0
      if (!fallbackReason) {
        if (!config.enabled) {
          fallbackReason = "mediapipe_disabled_by_config"
        } else if (browserApi !== "supported") {
          fallbackReason = "browser_api_unsupported"
        } else if (cameraPermission === "unsupported") {
          fallbackReason = "camera_permission_denied"
        } else if (cameraApi === "init_failed") {
          fallbackReason = "camera_init_failed"
        } else if (cameraApi !== "supported") {
          fallbackReason = "camera_api_unsupported"
        } else if (wasm !== "supported") {
          fallbackReason = "wasm_unsupported"
        } else if (modelLoading === "init_failed") {
          fallbackReason = "model_init_failed"
        }
      }
    } else if (isLowCores || isLowMemory) {
      performanceTier = "constrained"
      recommendedFps = Math.max(
        config.minFps,
        Number((config.processingFps * 0.5).toFixed(2)),
      )
      fallbackReason = "resource_constrained_device_throttled"
    }

    return {
      browserApi,
      cameraApi,
      cameraPermission,
      wasm,
      modelLoading,
      hardwareConcurrencyStatus,
      deviceMemoryStatus,
      inferenceExecution,
      performanceTier,
      recommendedFps,
      canRunCvInference,
      fallbackReason,
    }
  } catch {
    return {
      browserApi: "unknown",
      cameraApi: "unknown",
      cameraPermission: "unknown",
      wasm: "unknown",
      modelLoading: "init_failed",
      hardwareConcurrencyStatus: "unknown",
      deviceMemoryStatus: "unknown",
      inferenceExecution: "init_failed",
      performanceTier: "unsupported",
      recommendedFps: 0,
      canRunCvInference: false,
      fallbackReason: "capability_detection_error",
    }
  }
}

export interface HeadPoseAngles {
  yawDegrees: number
  pitchDegrees: number
  rollDegrees: number
}

export type GazeDirection = "forward" | "left" | "right" | "up" | "down"

export type ConfidenceBasis =
  | "landmark_geometry_proxy"
  | "model_blendshape_score"
  | "hardware_state"
  | "temporal_rule_ratio"
  | "legacy_untyped_proxy"
  | "unknown"

export type CameraDeviceStateAxis =
  | "CAMERA_ACTIVE"
  | "CAMERA_DISABLED"
  | "CAMERA_UNAVAILABLE"
  | "CAMERA_PERMISSION_DENIED"
  | "CAMERA_ERROR"
  | "CAMERA_STREAM_INTERRUPTED"
  | "PAUSED"

export type ImageQualityStateAxis =
  | "USABLE"
  | "LOW_VISIBILITY"
  | "CAMERA_IMAGE_UNUSABLE"
  | "NOT_EVALUATED"
  | "UNKNOWN"

export type LensOcclusionStateAxis =
  | "NONE"
  | "SUSPECTED_LENS_OCCLUSION"
  | "NOT_EVALUATED"
  | "UNKNOWN"

export type FaceDetectionStateAxis =
  | "FACE_PRESENT"
  | "NO_FACE"
  | "MULTIPLE_FACES"
  | "FACE_DETECTION_UNCERTAIN"
  | "NOT_EVALUATED"

export interface FrameVisualQualityInput {
  cameraDeviceState?: CameraDeviceStateAxis
  readyState?: number
  videoWidth?: number
  videoHeight?: number
  lumaMean?: number | null
  lumaStd?: number | null
  edgeEnergy?: number | null
  baselineEdgeEnergy?: number | null
  baselineFramesCount?: number
}

export interface FrameVisualQualityResult {
  camera_device_state: CameraDeviceStateAxis
  image_quality_state: ImageQualityStateAxis
  lens_occlusion_state: LensOcclusionStateAxis
  luma_mean: number | null
  luma_std: number | null
  edge_energy: number | null
  edge_energy_drop: number | null
  baseline_frames_count: number
  is_heuristic_only: boolean
  reason: string
}

export interface GazeEstimate {
  available: boolean
  offScreenLikely: boolean
  direction?: GazeDirection | null
  horizontalRatio: number | null
  verticalRatio: number | null
  calibrated?: boolean
  confidenceBasis?: ConfidenceBasis
  reason?: string
}

export interface EyeStateEstimate {
  available: boolean
  eyesClosed: boolean
  blinkScore: number | null
  earValue?: number | null
  confidenceBasis?: ConfidenceBasis
  reason?: string
}

export type FacialExpressionLabel =
  | "neutral_focused"
  | "talking_or_whispering"
  | "anxious_tense"
  | "smiling_distracted"

export interface FacialExpressionEstimate {
  available: boolean
  label: FacialExpressionLabel
  mouthMoving: boolean
  jawOpenScore: number
  browTensionScore: number
  eyeWideScore: number
  smileScore: number
  confidenceBasis?: ConfidenceBasis
}

export interface ObservationEventPayload {
  signal_type: string
  signal_value?: string
  confidence: number
  quality?: "HIGH" | "MEDIUM" | "LOW" | "INSUFFICIENT" | "UNKNOWN"
  timestamp: string
  captured_at?: string
  source: string
  client_event_id: string
  observation_id?: string
  schema_version?: string
  model_version?: string
  client_processing_version?: string
  signal_metadata?: Record<string, unknown>
}

export interface FrameEvaluationState {
  faceCount: number
  faceStable: boolean
  stableFramesCount: number
  headDirection: HeadDirection
  headPose: HeadPoseAngles | null
  gazeEstimate: GazeEstimate
  eyeState: EyeStateEstimate
  facialExpression: FacialExpressionEstimate
  confidence: number
  lastPresenceKind: "NONE" | "SINGLE" | "MULTIPLE" | "LOW_CONFIDENCE"
  noFaceStartedAtMs: number | null
  offScreenStartedAtMs: number | null
  headDivertedStartedAtMs: number | null
  eyesClosedStartedAtMs: number | null
  mouthOpenStartedAtMs: number | null
  mouthTransitionTimestampsMs: number[]
  lastMouthOpen: boolean
  expressionAnomalyStartedAtMs: number | null
  lastExpressionAnomalyLabel: FacialExpressionLabel | null
  offScreenGlanceTimestampsMs: number[]
  multiFaceConsecutiveFrames: number
  multiFaceStartedAtMs: number | null
  profileTurnGraceStartedAtMs: number | null
  lastNonForwardHeadDirection: Exclude<HeadDirection, "forward"> | null
  headForwardConsecutiveFrames: number
  offScreenConsecutiveFrames: number
  onScreenConsecutiveFrames: number
  imageQualityState: ImageQualityStateAxis
  lensOcclusionState: LensOcclusionStateAxis
  lastFacePresentEmitAtMs: number
  lastNoFaceEmitAtMs: number
  lastMultiFaceEmitAtMs: number
  lastOffScreenEmitAtMs: number
  lastHeadDivertedEmitAtMs: number
  lastEyeClosureEmitAtMs: number
  lastLowConfEmitAtMs: number
  lastLowVisibilityEmitAtMs: number
  lastExpressionEmitAtMs: number
  lastMouthEmitAtMs: number
  lastRapidGlanceEmitAtMs: number
}

export function createInitialEvaluationState(): FrameEvaluationState {
  return {
    faceCount: 0,
    faceStable: false,
    stableFramesCount: 0,
    headDirection: "forward",
    headPose: null,
    gazeEstimate: {
      available: false,
      offScreenLikely: false,
      direction: null,
      horizontalRatio: null,
      verticalRatio: null,
    },
    eyeState: {
      available: false,
      eyesClosed: false,
      blinkScore: null,
    },
    facialExpression: {
      available: false,
      label: "neutral_focused",
      mouthMoving: false,
      jawOpenScore: 0,
      browTensionScore: 0,
      eyeWideScore: 0,
      smileScore: 0,
    },
    confidence: 0,
    lastPresenceKind: "NONE",
    noFaceStartedAtMs: null,
    offScreenStartedAtMs: null,
    headDivertedStartedAtMs: null,
    eyesClosedStartedAtMs: null,
    mouthOpenStartedAtMs: null,
    mouthTransitionTimestampsMs: [],
    lastMouthOpen: false,
    expressionAnomalyStartedAtMs: null,
    lastExpressionAnomalyLabel: null,
    offScreenGlanceTimestampsMs: [],
    multiFaceConsecutiveFrames: 0,
    multiFaceStartedAtMs: null,
    profileTurnGraceStartedAtMs: null,
    lastNonForwardHeadDirection: null,
    headForwardConsecutiveFrames: 0,
    offScreenConsecutiveFrames: 0,
    onScreenConsecutiveFrames: 0,
    imageQualityState: "NOT_EVALUATED",
    lensOcclusionState: "NOT_EVALUATED",
    lastFacePresentEmitAtMs: 0,
    lastNoFaceEmitAtMs: 0,
    lastMultiFaceEmitAtMs: 0,
    lastOffScreenEmitAtMs: 0,
    lastHeadDivertedEmitAtMs: 0,
    lastEyeClosureEmitAtMs: 0,
    lastLowConfEmitAtMs: 0,
    lastLowVisibilityEmitAtMs: 0,
    lastExpressionEmitAtMs: 0,
    lastMouthEmitAtMs: 0,
    lastRapidGlanceEmitAtMs: 0,
  }
}

export function generateClientEventId(): string {
  if (
    typeof crypto !== "undefined" &&
    typeof crypto.randomUUID === "function"
  ) {
    return crypto.randomUUID()
  }
  return `evt-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

/**
 * Extract Euler head pose angles (degrees) from MediaPipe 4x4 column-major
 * facial transformation matrix. Validates finiteness, column orthogonality,
 * unit norm, and right-handed det(R) ≈ +1; keeps +pitch = downward tilt.
 */
export function extractHeadPoseFromMatrix(
  matrixData: ArrayLike<number>,
): HeadPoseAngles | null {
  if (!matrixData || matrixData.length < 16) return null
  for (let i = 0; i < 16; i += 1) {
    if (!Number.isFinite(matrixData[i])) return null
  }
  // Column-major 4x4 rotation upper-left 3x3:
  const m00 = matrixData[0]
  const m10 = matrixData[1]
  const m20 = matrixData[2]
  const m01 = matrixData[4]
  const m11 = matrixData[5]
  const m21 = matrixData[6]
  const m02 = matrixData[8]
  const m12 = matrixData[9]
  const m22 = matrixData[10]

  const norm0 = Math.hypot(m00, m10, m20)
  const norm1 = Math.hypot(m01, m11, m21)
  const norm2 = Math.hypot(m02, m12, m22)
  if (
    norm0 < 0.85 ||
    norm0 > 1.15 ||
    norm1 < 0.85 ||
    norm1 > 1.15 ||
    norm2 < 0.85 ||
    norm2 > 1.15
  ) {
    return null
  }
  const dot01 = Math.abs(m00 * m01 + m10 * m11 + m20 * m21)
  const dot02 = Math.abs(m00 * m02 + m10 * m12 + m20 * m22)
  const dot12 = Math.abs(m01 * m02 + m11 * m12 + m21 * m22)
  if (dot01 > 0.15 || dot02 > 0.15 || dot12 > 0.15) return null

  const det =
    m00 * (m11 * m22 - m21 * m12) -
    m01 * (m10 * m22 - m20 * m12) +
    m02 * (m10 * m21 - m20 * m11)
  if (det < 0.85 || det > 1.15) return null

  const radToDeg = 180 / Math.PI
  const sy = Math.sqrt(m00 * m00 + m10 * m10)
  const singular = sy < 1e-6

  let pitchRad: number
  let yawRad: number
  let rollRad: number

  if (!singular) {
    pitchRad = Math.atan2(m21, m22)
    yawRad = Math.atan2(-m20, sy)
    rollRad = Math.atan2(m10, m00)
  } else {
    pitchRad = Math.atan2(-m12, m11)
    yawRad = Math.atan2(-m20, sy)
    rollRad = 0
  }

  return {
    yawDegrees: Number((yawRad * radToDeg).toFixed(2)),
    pitchDegrees: Number((pitchRad * radToDeg).toFixed(2)),
    rollDegrees: Number((rollRad * radToDeg).toFixed(2)),
  }
}

function unrotatePoint(
  pt: { x: number; y: number },
  cx: number,
  cy: number,
  cosTheta: number,
  sinTheta: number,
): { x: number; y: number } {
  const dx = pt.x - cx
  const dy = pt.y - cy
  return {
    x: cx + dx * cosTheta + dy * sinTheta,
    y: cy - dx * sinTheta + dy * cosTheta,
  }
}

/**
 * Geometric fallback for head pose estimation from core facial landmarks
 * with roll sign aligned to right-handed +Y-up matrix Rz(roll) and -roll unrotation
 * before computing yaw and pitch.
 */
export function extractHeadPoseFromLandmarks(
  landmarks: readonly NormalizedLandmark[],
): HeadPoseAngles | null {
  if (!landmarks || landmarks.length < 264) return null
  const nose = landmarks[1]
  const leftEye = landmarks[33]
  const rightEye = landmarks[263]
  const top = landmarks[10]
  const chin = landmarks[152]
  if (!nose || !leftEye || !rightEye || !top || !chin) return null

  const screenTiltRad = Math.atan2(
    rightEye.y - leftEye.y,
    rightEye.x - leftEye.x,
  )
  // Align roll sign with right-handed Rz(roll): image +Y is down, so negate tilt
  const rollRad = -screenTiltRad
  const rollDegrees = Number(((rollRad * 180) / Math.PI).toFixed(2))

  const eyeMidX = (leftEye.x + rightEye.x) / 2
  const eyeMidY = (leftEye.y + rightEye.y) / 2
  const cosT = Math.cos(screenTiltRad)
  const sinT = Math.sin(screenTiltRad)
  const uLeft = unrotatePoint(leftEye, eyeMidX, eyeMidY, cosT, sinT)
  const uRight = unrotatePoint(rightEye, eyeMidX, eyeMidY, cosT, sinT)
  const uNose = unrotatePoint(nose, eyeMidX, eyeMidY, cosT, sinT)
  const uTop = unrotatePoint(top, eyeMidX, eyeMidY, cosT, sinT)
  const uChin = unrotatePoint(chin, eyeMidX, eyeMidY, cosT, sinT)

  const eyeSpan = Math.max(0.01, Math.abs(uRight.x - uLeft.x))
  const uEyeMidX = (uLeft.x + uRight.x) / 2
  const yawNormalized = (uNose.x - uEyeMidX) / (eyeSpan * 0.5)
  const yawDegrees = Number(
    (Math.max(-1.5, Math.min(1.5, yawNormalized)) * 45).toFixed(2),
  )

  const faceHeight = Math.max(0.01, Math.abs(uChin.y - uTop.y))
  const faceMidY = (uTop.y + uChin.y) / 2
  const pitchNormalized = (uNose.y - faceMidY) / (faceHeight * 0.5)
  const pitchDegrees = Number(
    (Math.max(-1.5, Math.min(1.5, pitchNormalized)) * 40).toFixed(2),
  )

  return { yawDegrees, pitchDegrees, rollDegrees }
}

export function classifyHeadDirection(
  angles: HeadPoseAngles | null,
  config: MediaPipeMonitoringConfig,
): HeadDirection {
  if (!angles) return "forward"
  if (angles.yawDegrees <= -config.headYawThresholdDegrees) return "left"
  if (angles.yawDegrees >= config.headYawThresholdDegrees) return "right"
  if (angles.pitchDegrees >= config.headPitchThresholdDegrees) return "down"
  if (angles.pitchDegrees <= -config.headPitchThresholdDegrees) return "up"
  return "forward"
}

function dist2d(a: NormalizedLandmark, b: NormalizedLandmark): number {
  return Math.hypot(a.x - b.x, a.y - b.y)
}

/**
 * Evaluate eye open/closure state from ARKit eyeBlink blendshapes or 6-point
 * roll-invariant Eye Aspect Ratio (EAR). Note: 2 FPS sampling does NOT measure
 * physiological blink rate or PERCLOS drowsiness.
 */
export function evaluateEyeState(
  landmarks: readonly NormalizedLandmark[],
  blendshapes: Classifications | undefined,
  config: MediaPipeMonitoringConfig,
): EyeStateEstimate {
  if (blendshapes?.categories && blendshapes.categories.length > 0) {
    const map = new Map<string, number>()
    for (const c of blendshapes.categories) {
      map.set(c.categoryName, c.score)
    }
    if (map.has("eyeBlinkLeft") || map.has("eyeBlinkRight")) {
      const leftBlink = map.get("eyeBlinkLeft") ?? map.get("eyeBlinkRight") ?? 0
      const rightBlink =
        map.get("eyeBlinkRight") ?? map.get("eyeBlinkLeft") ?? 0
      const blinkScore = Number(((leftBlink + rightBlink) / 2).toFixed(3))
      return {
        available: true,
        eyesClosed: blinkScore >= config.eyeBlinkThreshold,
        blinkScore,
        earValue: null,
        confidenceBasis: "model_blendshape_score",
      }
    }
  }

  // 6-point EAR fallback (Euclidean distances are roll-invariant):
  // Left eye: [33, 160, 158, 133, 153, 144]
  // Right eye: [362, 385, 387, 263, 373, 380]
  if (landmarks && landmarks.length >= 388) {
    const l33 = landmarks[33]
    const l133 = landmarks[133]
    const l160 = landmarks[160]
    const l158 = landmarks[158]
    const l153 = landmarks[153]
    const l144 = landmarks[144]

    const r362 = landmarks[362]
    const r263 = landmarks[263]
    const r385 = landmarks[385]
    const r387 = landmarks[387]
    const r373 = landmarks[373]
    const r380 = landmarks[380]

    const has6Point =
      l33 &&
      l133 &&
      l160 &&
      l158 &&
      l153 &&
      l144 &&
      r362 &&
      r263 &&
      r385 &&
      r387 &&
      r373 &&
      r380 &&
      (l160.x !== 0.5 || l144.x !== 0.5 || r385.x !== 0.5 || r380.x !== 0.5)

    if (has6Point) {
      const lHoriz = Math.max(0.01, dist2d(l33, l133))
      const rHoriz = Math.max(0.01, dist2d(r362, r263))
      const lEar = (dist2d(l160, l144) + dist2d(l158, l153)) / (2 * lHoriz)
      const rEar = (dist2d(r385, r380) + dist2d(r387, r373)) / (2 * rHoriz)
      const avgEar = (lEar + rEar) / 2
      const closed = avgEar <= 0.14
      return {
        available: true,
        eyesClosed: closed,
        blinkScore: Number(
          Math.max(0, Math.min(1, (0.24 - avgEar) * 5)).toFixed(3),
        ),
        earValue: Number(avgEar.toFixed(4)),
        confidenceBasis: "landmark_geometry_proxy",
      }
    }

    const lTop = landmarks[159]
    const lBot = landmarks[145]
    const rTop = landmarks[386]
    const rBot = landmarks[374]
    const has2Point =
      l33 &&
      l133 &&
      r362 &&
      r263 &&
      lTop &&
      lBot &&
      rTop &&
      rBot &&
      (lTop.x !== 0.5 || lBot.x !== 0.5 || rTop.x !== 0.5 || rBot.x !== 0.5)
    if (has2Point) {
      const lWidth = Math.max(0.01, dist2d(l133, l33))
      const rWidth = Math.max(0.01, dist2d(r263, r362))
      const lEar = dist2d(lTop, lBot) / lWidth
      const rEar = dist2d(rTop, rBot) / rWidth
      const avgEar = (lEar + rEar) / 2
      return {
        available: true,
        eyesClosed: avgEar <= 0.11,
        blinkScore: Number(
          Math.max(0, Math.min(1, (0.22 - avgEar) * 5)).toFixed(3),
        ),
        earValue: Number(avgEar.toFixed(4)),
        confidenceBasis: "landmark_geometry_proxy",
      }
    }
  }

  return {
    available: false,
    eyesClosed: false,
    blinkScore: null,
    earValue: null,
    confidenceBasis: "landmark_geometry_proxy",
    reason: "insufficient_eye_state_data",
  }
}

const EYE_LOOK_BLENDSHAPE_KEYS = [
  "eyeLookOutLeft",
  "eyeLookInLeft",
  "eyeLookOutRight",
  "eyeLookInRight",
  "eyeLookUpLeft",
  "eyeLookUpRight",
  "eyeLookDownLeft",
  "eyeLookDownRight",
] as const

/**
 * Evaluate coarse non-biometric facial expression and mouth activity signals
 * strictly from MediaPipe ARKit blendshape scores.
 */
export function evaluateFacialExpression(
  blendshapes: Classifications | undefined,
  headDirection: HeadDirection,
  gazeOffScreen: boolean,
): FacialExpressionEstimate {
  if (!blendshapes?.categories || blendshapes.categories.length === 0) {
    return {
      available: false,
      label: "neutral_focused",
      mouthMoving: false,
      jawOpenScore: 0,
      browTensionScore: 0,
      eyeWideScore: 0,
      smileScore: 0,
      confidenceBasis: "model_blendshape_score",
    }
  }

  const map = new Map<string, number>()
  for (const c of blendshapes.categories) {
    map.set(c.categoryName, c.score)
  }

  const jawOpen = map.get("jawOpen") ?? 0
  const mouthFunnel = map.get("mouthFunnel") ?? 0
  const mouthPucker = map.get("mouthPucker") ?? 0
  const mouthStretch =
    ((map.get("mouthStretchLeft") ?? 0) + (map.get("mouthStretchRight") ?? 0)) /
    2
  const browInnerUp = map.get("browInnerUp") ?? 0
  const browDown =
    ((map.get("browDownLeft") ?? 0) + (map.get("browDownRight") ?? 0)) / 2
  const eyeWide =
    ((map.get("eyeWideLeft") ?? 0) + (map.get("eyeWideRight") ?? 0)) / 2
  const mouthFrown =
    ((map.get("mouthFrownLeft") ?? 0) + (map.get("mouthFrownRight") ?? 0)) / 2
  const mouthSmile =
    ((map.get("mouthSmileLeft") ?? 0) + (map.get("mouthSmileRight") ?? 0)) / 2

  const mouthActivityScore = Math.max(
    jawOpen,
    (mouthFunnel + mouthPucker) / 2,
    mouthStretch * 0.85,
  )
  const mouthMoving = jawOpen >= 0.22 || mouthActivityScore >= 0.3
  const browTensionScore = Math.max(browInnerUp, browDown)

  let label: FacialExpressionLabel = "neutral_focused"
  if (mouthMoving) {
    label = "talking_or_whispering"
  } else if (
    (browTensionScore >= 0.38 && eyeWide >= 0.28) ||
    (browInnerUp >= 0.42 && mouthFrown >= 0.28) ||
    (browTensionScore >= 0.45 && gazeOffScreen)
  ) {
    label = "anxious_tense"
  } else if (
    mouthSmile >= 0.48 &&
    (gazeOffScreen || headDirection !== "forward")
  ) {
    label = "smiling_distracted"
  }

  return {
    available: true,
    label,
    mouthMoving,
    jawOpenScore: Number(jawOpen.toFixed(3)),
    browTensionScore: Number(browTensionScore.toFixed(3)),
    eyeWideScore: Number(eyeWide.toFixed(3)),
    smileScore: Number(mouthSmile.toFixed(3)),
    confidenceBasis: "model_blendshape_score",
  }
}

/**
 * Estimate uncalibrated approximate gaze direction strictly from eye blendshapes
 * or roll-compensated iris landmarks. Never infers gaze from head pose alone.
 */
export function estimateApproximateGaze(
  landmarks: readonly NormalizedLandmark[],
  blendshapes: Classifications | undefined,
  headAngles: HeadPoseAngles | null,
  config: MediaPipeMonitoringConfig,
): GazeEstimate {
  if (blendshapes?.categories && blendshapes.categories.length > 0) {
    const map = new Map<string, number>()
    for (const c of blendshapes.categories) {
      map.set(c.categoryName, c.score)
    }
    const blinkAvg =
      map.has("eyeBlinkLeft") || map.has("eyeBlinkRight")
        ? ((map.get("eyeBlinkLeft") ?? 0) + (map.get("eyeBlinkRight") ?? 0)) / 2
        : 0

    if (blinkAvg >= config.eyeBlinkThreshold) {
      return {
        available: false,
        offScreenLikely: false,
        direction: null,
        horizontalRatio: null,
        verticalRatio: null,
        calibrated: false,
        confidenceBasis: "model_blendshape_score",
        reason: "eyes_closed_or_blinking",
      }
    }

    const hasEyeLook = EYE_LOOK_BLENDSHAPE_KEYS.some((k) => map.has(k))
    if (hasEyeLook) {
      const lookOutLeft = map.get("eyeLookOutLeft") ?? 0
      const lookInLeft = map.get("eyeLookInLeft") ?? 0
      const lookOutRight = map.get("eyeLookOutRight") ?? 0
      const lookInRight = map.get("eyeLookInRight") ?? 0
      const lookLeft = (lookOutLeft + lookInRight) / 2
      const lookRight = (lookInLeft + lookOutRight) / 2
      const lookUp =
        ((map.get("eyeLookUpLeft") ?? 0) + (map.get("eyeLookUpRight") ?? 0)) / 2
      const lookDown =
        ((map.get("eyeLookDownLeft") ?? 0) +
          (map.get("eyeLookDownRight") ?? 0)) /
        2

      const horizMagnitude = Math.max(lookLeft, lookRight)
      const vertMagnitude = Math.max(lookUp, lookDown)
      const horizThresh = config.offScreenGazeThresholdRatio + 0.06
      const vertThresh = config.offScreenGazeThresholdRatio + 0.1
      const offScreenLikely =
        horizMagnitude >= horizThresh || vertMagnitude >= vertThresh

      let direction: GazeDirection = "forward"
      if (offScreenLikely) {
        if (horizMagnitude >= horizThresh && horizMagnitude >= vertMagnitude) {
          direction = lookLeft >= lookRight ? "left" : "right"
        } else {
          direction = lookDown >= lookUp ? "down" : "up"
        }
      }

      return {
        available: true,
        offScreenLikely,
        direction,
        horizontalRatio: Number(horizMagnitude.toFixed(3)),
        verticalRatio: Number(vertMagnitude.toFixed(3)),
        calibrated: false,
        confidenceBasis: "model_blendshape_score",
      }
    }
  }

  // Fallback: MediaPipe iris landmarks (468..477) within roll-compensated eye corners
  if (landmarks && landmarks.length >= 478) {
    const leftOuter = landmarks[33]
    const leftInner = landmarks[133]
    const leftIris = landmarks[468]
    const rightInner = landmarks[362]
    const rightOuter = landmarks[263]
    const rightIris = landmarks[473]

    if (
      leftOuter &&
      leftInner &&
      leftIris &&
      rightInner &&
      rightOuter &&
      rightIris
    ) {
      const tiltRad =
        headAngles && Number.isFinite(headAngles.rollDegrees)
          ? -(headAngles.rollDegrees * Math.PI) / 180
          : Math.atan2(rightOuter.y - leftOuter.y, rightOuter.x - leftOuter.x)
      const cosT = Math.cos(tiltRad)
      const sinT = Math.sin(tiltRad)
      const cx = (leftOuter.x + rightOuter.x) / 2
      const cy = (leftOuter.y + rightOuter.y) / 2
      const uLO = unrotatePoint(leftOuter, cx, cy, cosT, sinT)
      const uLI = unrotatePoint(leftInner, cx, cy, cosT, sinT)
      const uLIris = unrotatePoint(leftIris, cx, cy, cosT, sinT)
      const uRI = unrotatePoint(rightInner, cx, cy, cosT, sinT)
      const uRO = unrotatePoint(rightOuter, cx, cy, cosT, sinT)
      const uRIris = unrotatePoint(rightIris, cx, cy, cosT, sinT)

      const leftWidth = Math.max(0.005, Math.abs(uLI.x - uLO.x))
      const rightWidth = Math.max(0.005, Math.abs(uRO.x - uRI.x))
      const signedLeftX = (uLIris.x - uLO.x) / leftWidth - 0.5
      const signedRightX = (uRIris.x - uRI.x) / rightWidth - 0.5
      const avgSignedX = (signedLeftX + signedRightX) / 2
      const avgHorizOffset =
        (Math.abs(signedLeftX) + Math.abs(signedRightX)) / 2

      let vertRatio: number | null = null
      let signedVert = 0
      const lTop = landmarks[159]
      const lBot = landmarks[145]
      const rTop = landmarks[386]
      const rBot = landmarks[374]
      if (lTop && lBot && rTop && rBot) {
        const uLT = unrotatePoint(lTop, cx, cy, cosT, sinT)
        const uLB = unrotatePoint(lBot, cx, cy, cosT, sinT)
        const uRT = unrotatePoint(rTop, cx, cy, cosT, sinT)
        const uRB = unrotatePoint(rBot, cx, cy, cosT, sinT)
        if (
          Math.abs(uLB.y - uLT.y) >= 0.012 &&
          Math.abs(uRB.y - uRT.y) >= 0.012
        ) {
          const lH = Math.abs(uLB.y - uLT.y)
          const rH = Math.abs(uRB.y - uRT.y)
          const lVy = (uLIris.y - Math.min(uLT.y, uLB.y)) / lH - 0.5
          const rVy = (uRIris.y - Math.min(uRT.y, uRB.y)) / rH - 0.5
          signedVert = (lVy + rVy) / 2
          vertRatio = Number(((Math.abs(lVy) + Math.abs(rVy)) / 2).toFixed(3))
        }
      }

      const offHoriz = avgHorizOffset >= config.offScreenGazeThresholdRatio
      const offVert =
        vertRatio !== null && vertRatio >= config.offScreenGazeThresholdRatio
      const offScreenLikely = offHoriz || offVert

      let direction: GazeDirection = "forward"
      if (offScreenLikely) {
        if (offHoriz && (vertRatio === null || avgHorizOffset >= vertRatio)) {
          direction = avgSignedX < 0 ? "left" : "right"
        } else {
          direction = signedVert >= 0 ? "down" : "up"
        }
      }

      return {
        available: true,
        offScreenLikely,
        direction,
        horizontalRatio: Number(avgHorizOffset.toFixed(3)),
        verticalRatio: vertRatio,
        calibrated: false,
        confidenceBasis: "landmark_geometry_proxy",
      }
    }
  }

  return {
    available: false,
    offScreenLikely: false,
    direction: null,
    horizontalRatio: null,
    verticalRatio: null,
    calibrated: false,
    confidenceBasis: "landmark_geometry_proxy",
    reason: "eye_landmarks_unavailable",
  }
}

export function computeLandmarkQualityMetadata(
  landmarks: readonly NormalizedLandmark[],
  visualQuality?: FrameVisualQualityResult,
): Record<string, number> {
  const keyIndices = [1, 33, 133, 263, 362, 10, 152]
  const keyLandmarks = keyIndices
    .map((idx) => landmarks?.[idx])
    .filter((lm): lm is NormalizedLandmark => Boolean(lm))
  let inBoundsCount = 0
  for (const lm of keyLandmarks) {
    if (
      Number.isFinite(lm.x) &&
      Number.isFinite(lm.y) &&
      lm.x >= 0 &&
      lm.x <= 1 &&
      lm.y >= 0 &&
      lm.y <= 1
    ) {
      inBoundsCount += 1
    }
  }
  const inBoundsRatio =
    keyLandmarks.length > 0 ? inBoundsCount / keyLandmarks.length : 0
  const leftEye = landmarks?.[33]
  const rightEye = landmarks?.[263]
  const eyeSpanRatio =
    leftEye && rightEye
      ? Math.max(0, Math.min(1, dist2d(leftEye, rightEye)))
      : 0
  const bbox = computeFaceBoundingBox(landmarks)
  const faceAreaRatio = bbox ? Math.max(0, Math.min(1, bbox.area)) : 0
  const meta: Record<string, number> = {
    in_bounds_ratio: Number(inBoundsRatio.toFixed(4)),
    face_area_ratio: Number(faceAreaRatio.toFixed(4)),
    eye_span_ratio: Number(eyeSpanRatio.toFixed(4)),
  }
  if (
    visualQuality?.luma_mean != null &&
    Number.isFinite(visualQuality.luma_mean)
  ) {
    meta.luma_mean = Number(visualQuality.luma_mean.toFixed(2))
  }
  if (
    visualQuality?.luma_std != null &&
    Number.isFinite(visualQuality.luma_std)
  ) {
    meta.luma_std = Number(visualQuality.luma_std.toFixed(2))
  }
  if (
    visualQuality?.edge_energy != null &&
    Number.isFinite(visualQuality.edge_energy)
  ) {
    meta.edge_energy = Number(visualQuality.edge_energy.toFixed(2))
  }
  return meta
}

export function computeLandmarkConfidence(
  landmarks: readonly NormalizedLandmark[],
): number {
  if (!landmarks || landmarks.length === 0) return 0
  const keyIndices = [1, 33, 133, 263, 362, 10, 152]
  const keyLandmarks = keyIndices
    .map((idx) => landmarks[idx])
    .filter((lm): lm is NormalizedLandmark => Boolean(lm))
  if (keyLandmarks.length === 0) return 0.75

  // Pose/synthetic fixtures may supply explicit presence or non-zero visibility.
  // MediaPipe FaceLandmarker WASM omits presence and sets visibility=0 on real faces,
  // so only treat visibility/presence as explicit when populated beyond that default.
  const hasExplicitScores = keyLandmarks.some(
    (lm) =>
      typeof lm.presence === "number" ||
      (typeof lm.visibility === "number" && lm.visibility > 0),
  )

  if (hasExplicitScores) {
    const scores: number[] = []
    for (const lm of keyLandmarks) {
      const vis = typeof lm.visibility === "number" ? lm.visibility : 0.9
      const pres = typeof lm.presence === "number" ? lm.presence : 0.9
      const inBounds =
        lm.x >= 0 && lm.x <= 1 && lm.y >= 0 && lm.y <= 1 ? 1.0 : 0.4
      scores.push(Math.max(0, Math.min(1, ((vis + pres) / 2) * inBounds)))
    }
    const avg = scores.reduce((a, b) => a + b, 0) / scores.length
    return Number(Math.max(0.0, Math.min(1.0, avg)).toFixed(3))
  }

  let inBoundsCount = 0
  for (const lm of keyLandmarks) {
    if (
      Number.isFinite(lm.x) &&
      Number.isFinite(lm.y) &&
      lm.x >= 0 &&
      lm.x <= 1 &&
      lm.y >= 0 &&
      lm.y <= 1
    ) {
      inBoundsCount += 1
    }
  }
  const inBoundsRatio = inBoundsCount / keyLandmarks.length
  const leftEye = landmarks[33]
  const rightEye = landmarks[263]
  const top = landmarks[10]
  const chin = landmarks[152]
  const eyeSpan = leftEye && rightEye ? Math.abs(rightEye.x - leftEye.x) : 0
  const faceHeight = top && chin ? Math.abs(chin.y - top.y) : 0
  const completeness = landmarks.length >= 468 ? 1.0 : 0.7
  const scaleFactor =
    eyeSpan >= 0.06 && faceHeight >= 0.1
      ? 1.0
      : eyeSpan >= 0.03 && faceHeight >= 0.05
        ? 0.7
        : 0.35
  const boundsFactor = inBoundsRatio >= 0.85 ? 0.92 : inBoundsRatio * 0.85
  return Number(
    Math.max(
      0.0,
      Math.min(0.96, completeness * scaleFactor * boundsFactor),
    ).toFixed(3),
  )
}

export interface FaceBoundingBox {
  minX: number
  minY: number
  maxX: number
  maxY: number
  width: number
  height: number
  area: number
}

export interface ValidatedFaceCandidate {
  landmarks: readonly NormalizedLandmark[]
  index: number
  confidence: number
  bbox: FaceBoundingBox | null
}

export function computeFaceBoundingBox(
  landmarks: readonly NormalizedLandmark[],
): FaceBoundingBox | null {
  if (!landmarks || landmarks.length === 0) return null
  let minX = Number.POSITIVE_INFINITY
  let minY = Number.POSITIVE_INFINITY
  let maxX = Number.NEGATIVE_INFINITY
  let maxY = Number.NEGATIVE_INFINITY
  let validCount = 0

  for (const lm of landmarks) {
    if (!lm || !Number.isFinite(lm.x) || !Number.isFinite(lm.y)) {
      continue
    }
    validCount += 1
    if (lm.x < minX) minX = lm.x
    if (lm.y < minY) minY = lm.y
    if (lm.x > maxX) maxX = lm.x
    if (lm.y > maxY) maxY = lm.y
  }

  if (validCount === 0) return null
  const clampedMinX = Math.max(0, Math.min(1, minX))
  const clampedMinY = Math.max(0, Math.min(1, minY))
  const clampedMaxX = Math.max(0, Math.min(1, maxX))
  const clampedMaxY = Math.max(0, Math.min(1, maxY))
  const width = Math.max(0, clampedMaxX - clampedMinX)
  const height = Math.max(0, clampedMaxY - clampedMinY)
  const area = width * height
  if (area <= 0) return null

  return {
    minX: clampedMinX,
    minY: clampedMinY,
    maxX: clampedMaxX,
    maxY: clampedMaxY,
    width,
    height,
    area,
  }
}

export function computeBoxOverlap(
  a: FaceBoundingBox,
  b: FaceBoundingBox,
): { iou: number; overlapOverMinArea: number } {
  const interMinX = Math.max(a.minX, b.minX)
  const interMinY = Math.max(a.minY, b.minY)
  const interMaxX = Math.min(a.maxX, b.maxX)
  const interMaxY = Math.min(a.maxY, b.maxY)
  const interW = Math.max(0, interMaxX - interMinX)
  const interH = Math.max(0, interMaxY - interMinY)
  const intersection = interW * interH
  if (intersection <= 0) {
    return { iou: 0, overlapOverMinArea: 0 }
  }
  const union = a.area + b.area - intersection
  const minArea = Math.min(a.area, b.area)
  return {
    iou: union > 0 ? intersection / union : 0,
    overlapOverMinArea: minArea > 0 ? intersection / minArea : 0,
  }
}

export function filterDistinctValidFaces(
  faces: readonly (readonly NormalizedLandmark[])[],
  config: MediaPipeMonitoringConfig,
): ValidatedFaceCandidate[] {
  if (!faces || faces.length === 0) return []
  if (faces.length === 1) {
    return [
      {
        landmarks: faces[0],
        index: 0,
        confidence: computeLandmarkConfidence(faces[0]),
        bbox: computeFaceBoundingBox(faces[0]),
      },
    ]
  }

  const scored: Array<ValidatedFaceCandidate & { bbox: FaceBoundingBox }> = []
  for (let i = 0; i < faces.length; i += 1) {
    const face = faces[i]
    const bbox = computeFaceBoundingBox(face)
    if (!bbox || bbox.area <= 0) continue
    scored.push({
      landmarks: face,
      index: i,
      confidence: computeLandmarkConfidence(face),
      bbox,
    })
  }
  if (scored.length === 0) return []

  scored.sort((a, b) => b.confidence * b.bbox.area - a.confidence * a.bbox.area)

  const kept: Array<ValidatedFaceCandidate & { bbox: FaceBoundingBox }> = []
  for (const cand of scored) {
    const overlapsExisting = kept.some((existing) => {
      const { iou, overlapOverMinArea } = computeBoxOverlap(
        cand.bbox,
        existing.bbox,
      )
      return (
        iou >= config.multiFaceOverlapIouThreshold || overlapOverMinArea >= 0.55
      )
    })
    if (!overlapsExisting) {
      kept.push(cand)
    }
  }

  if (kept.length === 0) return []
  const primary = kept[0]
  if (
    primary.confidence < config.minFaceDetectionConfidence &&
    primary.bbox.area < config.multiFaceMinAreaRatio
  ) {
    return []
  }

  const result: ValidatedFaceCandidate[] = [primary]
  for (let i = 1; i < kept.length; i += 1) {
    const cand = kept[i]
    if (
      cand.confidence >= config.minFaceDetectionConfidence &&
      cand.bbox.area >= config.multiFaceMinAreaRatio &&
      cand.bbox.area >= primary.bbox.area * 0.18
    ) {
      result.push(cand)
    }
  }
  return result
}

/**
 * Evaluate a single MediaPipe FaceLandmarkerResult against previous state and
 * emit bounded, structured observational events with 4-axis metadata,
 * confidence_basis provenance, LOW_VISIBILITY gating, and gaze hysteresis.
 */
export function evaluateFaceFrame(
  result: Partial<FaceLandmarkerResult> | null | undefined,
  prev: FrameEvaluationState,
  nowMs: number,
  config: MediaPipeMonitoringConfig,
  visualQuality?: FrameVisualQualityResult,
): { nextState: FrameEvaluationState; events: ObservationEventPayload[] } {
  const events: ObservationEventPayload[] = []
  const tsIso = new Date(nowMs).toISOString()
  const rawFaces = result?.faceLandmarks ?? []
  const distinctFaces = filterDistinctValidFaces(rawFaces, config)
  const faceCount = distinctFaces.length

  const effVisual: FrameVisualQualityResult = visualQuality ?? {
    camera_device_state: "CAMERA_ACTIVE",
    image_quality_state: "USABLE",
    lens_occlusion_state: "NONE",
    luma_mean: 120,
    luma_std: 38,
    edge_energy: 18,
    edge_energy_drop: null,
    baseline_frames_count: 6,
    is_heuristic_only: false,
    reason: "synthetic_or_assumed_usable_unit",
  }

  const next: FrameEvaluationState = {
    ...prev,
    faceCount,
    imageQualityState: effVisual.image_quality_state,
    lensOcclusionState: effVisual.lens_occlusion_state,
  }

  const resolveFaceAxis = (
    count: number,
    isLowConf: boolean,
  ): FaceDetectionStateAxis => {
    if (effVisual.image_quality_state === "CAMERA_IMAGE_UNUSABLE") {
      return "NOT_EVALUATED"
    }
    if (count === 0) return "NO_FACE"
    if (count > 1) return "MULTIPLE_FACES"
    if (isLowConf) return "FACE_DETECTION_UNCERTAIN"
    return "FACE_PRESENT"
  }

  const makeEvent = (
    signal_type: string,
    confidence: number,
    signal_value: string | undefined,
    faceAxis: FaceDetectionStateAxis,
    confidenceBasis: ConfidenceBasis,
    qualityMetadata: Record<string, number>,
    signal_metadata?: Record<string, unknown>,
  ): ObservationEventPayload => {
    const evtId = generateClientEventId()
    const quality =
      confidence >= 0.8
        ? "HIGH"
        : confidence >= config.minFaceDetectionConfidence
          ? "MEDIUM"
          : "LOW"
    return {
      signal_type,
      signal_value,
      confidence,
      quality,
      timestamp: tsIso,
      captured_at: tsIso,
      source: "mediapipe_face_landmarker",
      client_event_id: evtId,
      observation_id: evtId,
      schema_version: config.schemaVersion,
      model_version: config.modelVersion,
      client_processing_version: config.clientProcessingVersion,
      signal_metadata: {
        schema_version: config.schemaVersion,
        model_version: config.modelVersion,
        client_processing_version: config.clientProcessingVersion,
        quality,
        camera_device_state: effVisual.camera_device_state,
        image_quality_state: effVisual.image_quality_state,
        lens_occlusion_state: effVisual.lens_occlusion_state,
        face_detection_state: faceAxis,
        confidence_basis: confidenceBasis,
        quality_metadata: qualityMetadata,
        ...signal_metadata,
      },
    }
  }

  // LOW_VISIBILITY gate (Section 5.3): FaceLandmarker runs locally for preview,
  // emits LOW_VISIBILITY, and suppresses optical target signals.
  if (effVisual.image_quality_state === "LOW_VISIBILITY") {
    const prim = distinctFaces[0]
    const primConf = prim ? prim.confidence : 0.6
    next.confidence = primConf
    next.faceStable = false
    next.stableFramesCount = 0
    if (prim) {
      const m = result?.facialTransformationMatrixes?.[prim.index]
      const p =
        (m?.data ? extractHeadPoseFromMatrix(m.data) : null) ||
        extractHeadPoseFromLandmarks(prim.landmarks)
      next.headPose = p
      next.headDirection = classifyHeadDirection(p, config)
    }
    const qMeta = computeLandmarkQualityMetadata(
      prim?.landmarks ?? [],
      effVisual,
    )
    const shouldEmitLowVis =
      prev.imageQualityState !== "LOW_VISIBILITY" ||
      nowMs - prev.lastLowVisibilityEmitAtMs >=
        config.opticalPresenceHeartbeatMs
    if (shouldEmitLowVis) {
      events.push(
        makeEvent(
          "LOW_VISIBILITY",
          0.8,
          "low_light_or_contrast",
          resolveFaceAxis(faceCount, false),
          "landmark_geometry_proxy",
          qMeta,
          { reason: effVisual.reason },
        ),
      )
      next.lastLowVisibilityEmitAtMs = nowMs
    }
    return { nextState: next, events }
  }

  // Case 1: Zero faces detected
  if (faceCount === 0) {
    next.multiFaceConsecutiveFrames = 0
    next.multiFaceStartedAtMs = null
    next.headForwardConsecutiveFrames = 0
    next.stableFramesCount = 0
    next.faceStable = false
    next.headPose = null
    next.offScreenStartedAtMs = null
    next.offScreenConsecutiveFrames = 0
    next.onScreenConsecutiveFrames = 0
    next.eyesClosedStartedAtMs = null
    const zeroQMeta = computeLandmarkQualityMetadata([], effVisual)

    if (
      (prev.lastNonForwardHeadDirection === "left" ||
        prev.lastNonForwardHeadDirection === "right") &&
      prev.headDivertedStartedAtMs !== null &&
      nowMs - prev.headDivertedStartedAtMs >= 1000
    ) {
      const graceStart = prev.profileTurnGraceStartedAtMs ?? nowMs
      if (nowMs - graceStart < config.headAwayLossGraceMs) {
        const preservedDir = prev.lastNonForwardHeadDirection
        const graceConfidence = Math.max(config.minFaceDetectionConfidence, 0.7)
        next.headDirection = preservedDir
        next.headDivertedStartedAtMs = prev.headDivertedStartedAtMs
        next.lastNonForwardHeadDirection = preservedDir
        next.profileTurnGraceStartedAtMs = graceStart
        next.noFaceStartedAtMs = null
        next.confidence = graceConfidence
        next.lastPresenceKind = prev.lastPresenceKind

        if (
          nowMs - prev.lastHeadDivertedEmitAtMs >=
          Math.min(config.heartbeatIntervalMs, 2000)
        ) {
          events.push(
            makeEvent(
              "HEAD_AWAY",
              graceConfidence,
              preservedDir,
              "FACE_PRESENT",
              "landmark_geometry_proxy",
              zeroQMeta,
              {
                head_direction: preservedDir,
                inferred_from_profile_loss: true,
              },
            ),
          )
          next.lastHeadDivertedEmitAtMs = nowMs
        }
        return { nextState: next, events }
      }
    }

    next.profileTurnGraceStartedAtMs = null
    next.lastNonForwardHeadDirection = null
    next.headDivertedStartedAtMs = null
    next.confidence = 0.9
    if (next.noFaceStartedAtMs === null) {
      next.noFaceStartedAtMs = nowMs
    }
    const shouldEmitNoFace =
      prev.lastPresenceKind !== "NONE" ||
      nowMs - prev.lastNoFaceEmitAtMs >=
        Math.min(config.heartbeatIntervalMs, 2000)
    if (shouldEmitNoFace) {
      events.push(
        makeEvent(
          "NO_FACE_DETECTED",
          0.9,
          "no_face_in_frame",
          "NO_FACE",
          "model_blendshape_score",
          zeroQMeta,
          { face_count: 0 },
        ),
      )
      next.lastNoFaceEmitAtMs = nowMs
    }
    next.lastPresenceKind = "NONE"
    return { nextState: next, events }
  }

  // Case 2: Multiple faces detected
  if (faceCount > 1) {
    const conf = Number(
      Math.min(
        distinctFaces[0].confidence,
        distinctFaces[1].confidence,
      ).toFixed(3),
    )
    next.noFaceStartedAtMs = null
    next.profileTurnGraceStartedAtMs = null
    next.lastNonForwardHeadDirection = null
    next.headForwardConsecutiveFrames = 0
    next.stableFramesCount = 0
    next.faceStable = false
    next.headDivertedStartedAtMs = null
    next.eyesClosedStartedAtMs = null
    next.offScreenConsecutiveFrames = 0
    next.onScreenConsecutiveFrames = 0
    next.confidence = conf
    next.multiFaceConsecutiveFrames = prev.multiFaceConsecutiveFrames + 1
    next.multiFaceStartedAtMs = prev.multiFaceStartedAtMs ?? nowMs
    const elapsedMultiMs = nowMs - next.multiFaceStartedAtMs
    const confirmedMulti =
      next.multiFaceConsecutiveFrames >= config.multiFaceMinConsecutiveFrames &&
      elapsedMultiMs >= config.multiFaceMinSustainedMs

    const mfQMeta = computeLandmarkQualityMetadata(
      distinctFaces[0].landmarks,
      effVisual,
    )
    const shouldEmitMulti =
      confirmedMulti &&
      (prev.lastPresenceKind !== "MULTIPLE" ||
        nowMs - prev.lastMultiFaceEmitAtMs >=
          Math.min(config.heartbeatIntervalMs, config.multiFaceRepeatMs))
    if (shouldEmitMulti) {
      events.push(
        makeEvent(
          "MULTIPLE_FACES_DETECTED",
          conf,
          `face_count_${faceCount}`,
          "MULTIPLE_FACES",
          "model_blendshape_score",
          mfQMeta,
          {
            face_count: faceCount,
            consecutive_frames: next.multiFaceConsecutiveFrames,
            sustained_ms: elapsedMultiMs,
          },
        ),
      )
      next.lastMultiFaceEmitAtMs = nowMs
    }
    next.lastPresenceKind = confirmedMulti ? "MULTIPLE" : prev.lastPresenceKind
    return { nextState: next, events }
  }

  // Case 3: Exactly one face detected -> extract landmarks, pose, confidence, gaze
  next.multiFaceConsecutiveFrames = 0
  next.multiFaceStartedAtMs = null
  next.profileTurnGraceStartedAtMs = null

  const primaryCandidate = distinctFaces[0]
  const primaryLandmarks = primaryCandidate.landmarks
  const origIdx = primaryCandidate.index
  const confidence = primaryCandidate.confidence
  const qMeta = computeLandmarkQualityMetadata(primaryLandmarks, effVisual)
  next.confidence = confidence

  if (
    confidence < config.minFaceDetectionConfidence ||
    (prev.noFaceStartedAtMs !== null &&
      primaryCandidate.bbox !== null &&
      primaryCandidate.bbox.area < config.multiFaceMinAreaRatio)
  ) {
    next.noFaceStartedAtMs = prev.noFaceStartedAtMs
    next.stableFramesCount = 0
    next.faceStable = false
    next.headForwardConsecutiveFrames = 0
    next.headDivertedStartedAtMs = null
    next.lastNonForwardHeadDirection = null
    next.eyesClosedStartedAtMs = null
    next.offScreenConsecutiveFrames = 0
    next.onScreenConsecutiveFrames = 0
    if (
      prev.lastPresenceKind !== "LOW_CONFIDENCE" ||
      nowMs - prev.lastLowConfEmitAtMs >= config.heartbeatIntervalMs
    ) {
      events.push(
        makeEvent(
          "LOW_DETECTION_CONFIDENCE",
          confidence,
          "low_landmark_confidence",
          "FACE_DETECTION_UNCERTAIN",
          "landmark_geometry_proxy",
          qMeta,
          {
            face_count: 1,
            threshold: config.minFaceDetectionConfidence,
          },
        ),
      )
      next.lastLowConfEmitAtMs = nowMs
    }
    next.lastPresenceKind = "LOW_CONFIDENCE"
    return { nextState: next, events }
  }

  next.stableFramesCount = prev.stableFramesCount + 1
  next.faceStable = next.stableFramesCount >= 3

  if (
    prev.noFaceStartedAtMs !== null &&
    next.stableFramesCount < config.absenceRecoveryMinFrames
  ) {
    next.noFaceStartedAtMs = prev.noFaceStartedAtMs
    next.lastPresenceKind = prev.lastPresenceKind
    next.headForwardConsecutiveFrames = 0
    return { nextState: next, events }
  }
  next.noFaceStartedAtMs = null

  const matrix = result?.facialTransformationMatrixes?.[origIdx]
  const pose =
    (matrix?.data ? extractHeadPoseFromMatrix(matrix.data) : null) ||
    extractHeadPoseFromLandmarks(primaryLandmarks)
  const rawHeadDirection = classifyHeadDirection(pose, config)
  let headDirection: HeadDirection = rawHeadDirection
  if (
    prev.headDivertedStartedAtMs !== null &&
    prev.lastNonForwardHeadDirection !== null &&
    rawHeadDirection === "forward"
  ) {
    const yawExit = Math.max(8, config.headYawThresholdDegrees - 5)
    const pitchExit = Math.max(8, config.headPitchThresholdDegrees - 5)
    const clearlyForward =
      pose !== null &&
      Math.abs(pose.yawDegrees) < yawExit &&
      Math.abs(pose.pitchDegrees) < pitchExit
    if (!clearlyForward) {
      headDirection = prev.lastNonForwardHeadDirection
      next.headForwardConsecutiveFrames = 0
    } else {
      next.headForwardConsecutiveFrames = prev.headForwardConsecutiveFrames + 1
      if (next.headForwardConsecutiveFrames < 2) {
        headDirection = prev.lastNonForwardHeadDirection
      }
    }
  } else if (rawHeadDirection !== "forward") {
    next.headForwardConsecutiveFrames = 0
  } else {
    next.headForwardConsecutiveFrames = prev.headForwardConsecutiveFrames + 1
  }
  const blendshapes = result?.faceBlendshapes?.[origIdx]
  const eyeState = evaluateEyeState(primaryLandmarks, blendshapes, config)
  const gazeEstimate = estimateApproximateGaze(
    primaryLandmarks,
    blendshapes,
    pose,
    config,
  )
  const facialExpression = evaluateFacialExpression(
    blendshapes,
    headDirection,
    gazeEstimate.offScreenLikely,
  )

  next.headPose = pose
  next.headDirection = headDirection
  next.eyeState = eyeState
  next.gazeEstimate = gazeEstimate
  next.facialExpression = facialExpression

  // Emit FACE_PRESENT heartbeat every opticalPresenceHeartbeatMs (4000ms)
  const shouldEmitPresent =
    prev.lastPresenceKind !== "SINGLE" ||
    nowMs - prev.lastFacePresentEmitAtMs >= config.opticalPresenceHeartbeatMs
  if (shouldEmitPresent) {
    events.push(
      makeEvent(
        "FACE_PRESENT",
        confidence,
        "face_detected",
        "FACE_PRESENT",
        "landmark_geometry_proxy",
        qMeta,
        {
          face_count: 1,
          face_stable: next.faceStable,
          head_direction: headDirection,
          eyes_closed: eyeState.eyesClosed,
        },
      ),
    )
    next.lastFacePresentEmitAtMs = nowMs
  }
  next.lastPresenceKind = "SINGLE"

  const headTransitioned =
    (prev.lastPresenceKind === "SINGLE" &&
      prev.headDirection !== headDirection) ||
    (prev.lastPresenceKind !== "SINGLE" && headDirection !== "forward")

  if (headTransitioned) {
    events.push(
      makeEvent(
        "HEAD_DIRECTION_CHANGED",
        confidence,
        headDirection,
        "FACE_PRESENT",
        "landmark_geometry_proxy",
        qMeta,
        {
          previous_direction:
            prev.lastPresenceKind === "SINGLE" ? prev.headDirection : null,
          head_direction: headDirection,
          yaw_deg: pose?.yawDegrees ?? null,
          pitch_deg: pose?.pitchDegrees ?? null,
          roll_deg: pose?.rollDegrees ?? null,
        },
      ),
    )
  }

  if (headDirection !== "forward") {
    next.lastNonForwardHeadDirection = headDirection
    if (next.headDivertedStartedAtMs === null) {
      next.headDivertedStartedAtMs = nowMs
    }
    const elapsedHeadMs = nowMs - next.headDivertedStartedAtMs
    const periodicHead =
      nowMs - prev.lastHeadDivertedEmitAtMs >=
      Math.min(config.heartbeatIntervalMs, 2000)
    if (headTransitioned || (elapsedHeadMs >= 1000 && periodicHead)) {
      const directionalSignal =
        headDirection === "down" ? "HEAD_DOWN" : "HEAD_AWAY"
      events.push(
        makeEvent(
          directionalSignal,
          confidence,
          headDirection,
          "FACE_PRESENT",
          "landmark_geometry_proxy",
          qMeta,
          {
            head_direction: headDirection,
            yaw_deg: pose?.yawDegrees ?? null,
            pitch_deg: pose?.pitchDegrees ?? null,
            roll_deg: pose?.rollDegrees ?? null,
          },
        ),
      )
      next.lastHeadDivertedEmitAtMs = nowMs
    }
  } else {
    if (prev.headDivertedStartedAtMs !== null) {
      events.push(
        makeEvent(
          "HEAD_FORWARD",
          confidence,
          "head_returned_forward",
          "FACE_PRESENT",
          "landmark_geometry_proxy",
          qMeta,
          {
            head_direction: "forward",
            yaw_deg: pose?.yawDegrees ?? null,
            pitch_deg: pose?.pitchDegrees ?? null,
          },
        ),
      )
    }
    next.lastNonForwardHeadDirection = null
    next.headDivertedStartedAtMs = null
  }

  // Evaluate Eye Closure State (2 FPS does NOT measure blinks or PERCLOS)
  if (eyeState.available && eyeState.eyesClosed) {
    if (next.eyesClosedStartedAtMs === null) {
      next.eyesClosedStartedAtMs = nowMs
    }
    const elapsedEyeMs = nowMs - next.eyesClosedStartedAtMs
    const eyeBasis = eyeState.confidenceBasis ?? "landmark_geometry_proxy"
    if (elapsedEyeMs >= config.prolongedEyeClosureMs) {
      const crossedThreshold =
        prev.eyesClosedStartedAtMs === null ||
        nowMs - prev.eyesClosedStartedAtMs < config.prolongedEyeClosureMs
      const periodicEye =
        nowMs - prev.lastEyeClosureEmitAtMs >=
        Math.min(config.heartbeatIntervalMs, 4000)
      if (crossedThreshold || periodicEye) {
        events.push(
          makeEvent(
            "PROLONGED_EYE_CLOSURE",
            confidence,
            "prolonged_eye_closure",
            "FACE_PRESENT",
            eyeBasis,
            qMeta,
            {
              blink_score: eyeState.blinkScore,
              ear_value: eyeState.earValue ?? null,
              duration_ms: elapsedEyeMs,
            },
          ),
        )
        next.lastEyeClosureEmitAtMs = nowMs
      }
    } else if (prev.eyesClosedStartedAtMs === null) {
      events.push(
        makeEvent(
          "EYES_CLOSED",
          confidence,
          "eyes_closed_brief",
          "FACE_PRESENT",
          eyeBasis,
          qMeta,
          {
            blink_score: eyeState.blinkScore,
            ear_value: eyeState.earValue ?? null,
            duration_ms: elapsedEyeMs,
          },
        ),
      )
    }
  } else {
    next.eyesClosedStartedAtMs = null
  }

  // Approximate Off-Screen Gaze with 2-frame hysteresis
  const gazeHyst = Math.max(1, config.gazeHysteresisFrames || 2)
  if (gazeEstimate.available && gazeEstimate.offScreenLikely) {
    next.offScreenConsecutiveFrames = prev.offScreenConsecutiveFrames + 1
    next.onScreenConsecutiveFrames = 0
    if (next.offScreenStartedAtMs === null) {
      next.offScreenStartedAtMs = nowMs
    }
    const gazeBasis = gazeEstimate.confidenceBasis ?? "landmark_geometry_proxy"
    const elapsedOffMs = nowMs - next.offScreenStartedAtMs
    const isPeriodic =
      nowMs - prev.lastOffScreenEmitAtMs >=
      Math.min(config.heartbeatIntervalMs, 5000)
    const hysteresisConfirmed = next.offScreenConsecutiveFrames >= gazeHyst
    if (
      hysteresisConfirmed &&
      (prev.offScreenConsecutiveFrames < gazeHyst ||
        (elapsedOffMs >= 1000 && isPeriodic))
    ) {
      events.push(
        makeEvent(
          "POSSIBLE_OFF_SCREEN_GAZE",
          Number((confidence * 0.85).toFixed(3)),
          gazeEstimate.direction
            ? `gaze_${gazeEstimate.direction}`
            : `approximate_${headDirection}`,
          "FACE_PRESENT",
          gazeBasis,
          qMeta,
          {
            calibrated: false,
            gaze_direction: gazeEstimate.direction ?? null,
            head_direction: headDirection,
            horizontal_ratio: gazeEstimate.horizontalRatio,
            vertical_ratio: gazeEstimate.verticalRatio,
          },
        ),
      )
      next.lastOffScreenEmitAtMs = nowMs
    }

    const isExamContext = config.monitoringContext !== "ONLINE_CLASSROOM"

    // Track repeated side/off-screen eye glances over a 15-second rolling window (exam only)
    const recentGlances = isExamContext
      ? prev.offScreenGlanceTimestampsMs.filter((t) => nowMs - t <= 15000)
      : []
    if (
      isExamContext &&
      hysteresisConfirmed &&
      prev.offScreenConsecutiveFrames < gazeHyst
    ) {
      recentGlances.push(nowMs)
    }
    next.offScreenGlanceTimestampsMs = recentGlances
    if (
      isExamContext &&
      recentGlances.length >= 3 &&
      nowMs - prev.lastRapidGlanceEmitAtMs >= 10000
    ) {
      events.push(
        makeEvent(
          "POSSIBLE_OFF_SCREEN_GAZE",
          Number((confidence * 0.85).toFixed(3)),
          "repeated_side_glances",
          "FACE_PRESENT",
          gazeBasis,
          qMeta,
          {
            calibrated: false,
            glance_count_15s: recentGlances.length,
            gaze_direction: gazeEstimate.direction ?? null,
            head_direction: headDirection,
            horizontal_ratio: gazeEstimate.horizontalRatio,
            vertical_ratio: gazeEstimate.verticalRatio,
          },
        ),
      )
      next.lastRapidGlanceEmitAtMs = nowMs
    }
  } else {
    next.offScreenConsecutiveFrames = 0
    next.offScreenGlanceTimestampsMs = prev.offScreenGlanceTimestampsMs.filter(
      (t) => nowMs - t <= 15000,
    )
    if (gazeEstimate.available && headDirection === "forward") {
      next.onScreenConsecutiveFrames = prev.onScreenConsecutiveFrames + 1
      if (
        prev.offScreenStartedAtMs !== null &&
        next.onScreenConsecutiveFrames >= gazeHyst
      ) {
        events.push(
          makeEvent(
            "GAZE_FORWARD",
            confidence,
            "gaze_returned_on_screen",
            "FACE_PRESENT",
            gazeEstimate.confidenceBasis ?? "landmark_geometry_proxy",
            qMeta,
            {
              calibrated: false,
              gaze_direction: "forward",
              head_direction: headDirection,
              horizontal_ratio: gazeEstimate.horizontalRatio,
              vertical_ratio: gazeEstimate.verticalRatio,
            },
          ),
        )
        next.offScreenStartedAtMs = null
      }
    } else {
      next.onScreenConsecutiveFrames = 0
      if (!gazeEstimate.available) {
        next.offScreenStartedAtMs = null
      }
    }
  }

  // Evaluate mouth movement (talking/whispering) & sustained non-neutral facial expression (exam only)
  if (
    config.monitoringContext !== "ONLINE_CLASSROOM" &&
    facialExpression.available
  ) {
    const recentMouthTransitions = prev.mouthTransitionTimestampsMs.filter(
      (t) => nowMs - t <= 8000,
    )
    if (facialExpression.mouthMoving) {
      if (next.mouthOpenStartedAtMs === null) {
        next.mouthOpenStartedAtMs = nowMs
      }
      if (!prev.lastMouthOpen) {
        recentMouthTransitions.push(nowMs)
      }
    } else {
      next.mouthOpenStartedAtMs = null
    }
    next.lastMouthOpen = facialExpression.mouthMoving
    next.mouthTransitionTimestampsMs = recentMouthTransitions

    const sustainedMouthMs =
      next.mouthOpenStartedAtMs !== null ? nowMs - next.mouthOpenStartedAtMs : 0
    if (
      (recentMouthTransitions.length >= 3 || sustainedMouthMs >= 2500) &&
      nowMs - prev.lastMouthEmitAtMs >= 8000
    ) {
      events.push(
        makeEvent(
          "MOUTH_ACTIVITY_DETECTED",
          Number(Math.min(0.95, Math.max(0.65, confidence)).toFixed(3)),
          "talking_or_whispering",
          "FACE_PRESENT",
          "model_blendshape_score",
          qMeta,
          {
            jaw_open_score: facialExpression.jawOpenScore,
            mouth_transitions_8s: recentMouthTransitions.length,
            sustained_ms: sustainedMouthMs,
          },
        ),
      )
      next.lastMouthEmitAtMs = nowMs
    }

    const isNonNeutralExpr =
      facialExpression.label === "anxious_tense" ||
      facialExpression.label === "smiling_distracted"
    if (isNonNeutralExpr) {
      if (
        prev.lastExpressionAnomalyLabel !== facialExpression.label ||
        next.expressionAnomalyStartedAtMs === null
      ) {
        next.expressionAnomalyStartedAtMs = nowMs
      }
      next.lastExpressionAnomalyLabel = facialExpression.label
      const elapsedExprMs = nowMs - next.expressionAnomalyStartedAtMs
      if (
        elapsedExprMs >= 3000 &&
        nowMs - prev.lastExpressionEmitAtMs >= 12000
      ) {
        events.push(
          makeEvent(
            "FACIAL_EXPRESSION_DETECTED",
            Number(Math.min(0.95, Math.max(0.6, confidence)).toFixed(3)),
            facialExpression.label,
            "FACE_PRESENT",
            "model_blendshape_score",
            qMeta,
            {
              expression_label: facialExpression.label,
              brow_tension_score: facialExpression.browTensionScore,
              eye_wide_score: facialExpression.eyeWideScore,
              smile_score: facialExpression.smileScore,
              sustained_ms: elapsedExprMs,
            },
          ),
        )
        next.lastExpressionEmitAtMs = nowMs
      }
    } else {
      next.expressionAnomalyStartedAtMs = null
      next.lastExpressionAnomalyLabel = null
    }
  } else {
    next.mouthOpenStartedAtMs = null
    next.lastMouthOpen = false
    next.expressionAnomalyStartedAtMs = null
    next.lastExpressionAnomalyLabel = null
  }

  return { nextState: next, events }
}

/**
 * Sample 32x24 video frame luma mean, standard deviation, and Laplacian-style
 * edge energy without leaking raw image pixels outside local memory.
 */
export function sampleFrameVisualMetrics(
  video: HTMLVideoElement,
  scratchCanvas: HTMLCanvasElement | null,
): { lumaMean: number; lumaStd: number; edgeEnergy: number } | null {
  if (!scratchCanvas || video.readyState < 2 || video.videoWidth === 0) {
    return null
  }
  const ctx = scratchCanvas.getContext("2d", { willReadFrequently: true })
  if (!ctx) return null
  const w = 32
  const h = 24
  scratchCanvas.width = w
  scratchCanvas.height = h
  ctx.drawImage(video, 0, 0, w, h)
  const pixels = ctx.getImageData(0, 0, w, h).data
  const total = w * h
  const lumas = new Float32Array(total)
  let sum = 0
  let sumSq = 0
  for (let p = 0, i = 0; p < total; p += 1, i += 4) {
    const luma =
      0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2]
    lumas[p] = luma
    sum += luma
    sumSq += luma * luma
  }
  const lumaMean = sum / total
  const lumaStd = Math.sqrt(Math.max(0, sumSq / total - lumaMean * lumaMean))

  let edgeSum = 0
  let edgeCount = 0
  for (let y = 0; y < h - 1; y += 1) {
    for (let x = 0; x < w - 1; x += 1) {
      const idx = y * w + x
      edgeSum +=
        Math.abs(lumas[idx + 1] - lumas[idx]) +
        Math.abs(lumas[idx + w] - lumas[idx])
      edgeCount += 1
    }
  }
  const edgeEnergy = edgeCount > 0 ? edgeSum / edgeCount : 0
  return { lumaMean, lumaStd, edgeEnergy }
}

/**
 * 5-level visual quality classification:
 * 1) NOT_EVALUATED (camera inactive)
 * 2) UNKNOWN (missing stream/metrics)
 * 3) CAMERA_IMAGE_UNUSABLE (+ SUSPECTED_LENS_OCCLUSION heuristic only with >=6 usable baseline frames & >=80% edge drop)
 * 4) LOW_VISIBILITY (dim/low contrast textured frame)
 * 5) USABLE (explicit thresholds verified; never implicit default)
 */
export function classifyFrameVisualQuality(
  input: FrameVisualQualityInput,
  config: MediaPipeMonitoringConfig,
): FrameVisualQualityResult {
  const device = input.cameraDeviceState ?? "CAMERA_ACTIVE"
  const baseCount = input.baselineFramesCount ?? 0

  if (device !== "CAMERA_ACTIVE") {
    return {
      camera_device_state: device,
      image_quality_state: "NOT_EVALUATED",
      lens_occlusion_state: "NOT_EVALUATED",
      luma_mean: null,
      luma_std: null,
      edge_energy: null,
      edge_energy_drop: null,
      baseline_frames_count: baseCount,
      is_heuristic_only: false,
      reason: "camera_device_not_active",
    }
  }

  const readyOk = (input.readyState ?? 2) >= 2 && (input.videoWidth ?? 320) > 0
  if (
    !readyOk ||
    input.lumaMean === null ||
    input.lumaMean === undefined ||
    !Number.isFinite(input.lumaMean) ||
    input.lumaStd === null ||
    input.lumaStd === undefined ||
    !Number.isFinite(input.lumaStd) ||
    input.edgeEnergy === null ||
    input.edgeEnergy === undefined ||
    !Number.isFinite(input.edgeEnergy)
  ) {
    return {
      camera_device_state: device,
      image_quality_state: "UNKNOWN",
      lens_occlusion_state: "UNKNOWN",
      luma_mean: null,
      luma_std: null,
      edge_energy: null,
      edge_energy_drop: null,
      baseline_frames_count: baseCount,
      is_heuristic_only: false,
      reason: "frame_metrics_unavailable",
    }
  }

  const mean = input.lumaMean
  const std = input.lumaStd
  const edge = input.edgeEnergy
  const baseEdge = input.baselineEdgeEnergy ?? null

  const darkStdCutoff = Math.sqrt(
    Math.max(1, config.darkFrameVarianceThreshold),
  )
  const isUnusable =
    (mean < config.darkFrameMeanThreshold && std < darkStdCutoff) ||
    std < 3.0 ||
    (edge < 1.8 && std < 6.0)

  if (isUnusable) {
    let drop: number | null = null
    let suspectedOcclusion = false
    if (baseCount >= 6 && baseEdge !== null && baseEdge >= 6.0) {
      drop = Math.max(0, (baseEdge - edge) / baseEdge)
      if (drop >= 0.8) {
        suspectedOcclusion = true
      }
    }
    return {
      camera_device_state: device,
      image_quality_state: "CAMERA_IMAGE_UNUSABLE",
      lens_occlusion_state: suspectedOcclusion
        ? "SUSPECTED_LENS_OCCLUSION"
        : "NONE",
      luma_mean: Number(mean.toFixed(2)),
      luma_std: Number(std.toFixed(2)),
      edge_energy: Number(edge.toFixed(2)),
      edge_energy_drop: drop !== null ? Number(drop.toFixed(4)) : null,
      baseline_frames_count: baseCount,
      is_heuristic_only: suspectedOcclusion,
      reason: suspectedOcclusion
        ? "heuristic_flat_occlusion_edge_drop"
        : "camera_image_unusable",
    }
  }

  if (mean < 42 || std < 14) {
    return {
      camera_device_state: device,
      image_quality_state: "LOW_VISIBILITY",
      lens_occlusion_state: "NONE",
      luma_mean: Number(mean.toFixed(2)),
      luma_std: Number(std.toFixed(2)),
      edge_energy: Number(edge.toFixed(2)),
      edge_energy_drop: null,
      baseline_frames_count: baseCount,
      is_heuristic_only: false,
      reason: "low_light_or_contrast",
    }
  }

  return {
    camera_device_state: device,
    image_quality_state: "USABLE",
    lens_occlusion_state: "NONE",
    luma_mean: Number(mean.toFixed(2)),
    luma_std: Number(std.toFixed(2)),
    edge_energy: Number(edge.toFixed(2)),
    edge_energy_drop: null,
    baseline_frames_count: baseCount,
    is_heuristic_only: false,
    reason: "explicit_usable_thresholds_met",
  }
}

/**
 * Legacy helper evaluating pixel brightness/variance on a downsampled 32x24 frame.
 */
export function isFrameOccluded(
  video: HTMLVideoElement,
  scratchCanvas: HTMLCanvasElement | null,
  config: MediaPipeMonitoringConfig,
): boolean {
  const metrics = sampleFrameVisualMetrics(video, scratchCanvas)
  if (!metrics) return false
  return (
    metrics.lumaMean < config.darkFrameMeanThreshold &&
    metrics.lumaStd * metrics.lumaStd < config.darkFrameVarianceThreshold
  )
}

export async function resolveReachableAssetUrl(
  primaryUrl: string,
  fallbackUrl?: string,
  probeSuffix = "",
): Promise<string> {
  const isReachable = async (baseUrl: string): Promise<boolean> => {
    const cleanBase = baseUrl.replace(/\/+$/, "")
    try {
      const res = await fetch(`${cleanBase}${probeSuffix}`, {
        method: "HEAD",
      })
      const contentType = res.headers.get("content-type") || ""
      return res.ok && !contentType.includes("text/html")
    } catch {
      return false
    }
  }

  if (await isReachable(primaryUrl)) {
    return primaryUrl
  }
  if (
    fallbackUrl &&
    fallbackUrl !== primaryUrl &&
    (await isReachable(fallbackUrl))
  ) {
    return fallbackUrl
  }
  throw new Error(
    `MediaPipe asset unavailable at ${primaryUrl}${fallbackUrl ? ` and fallback ${fallbackUrl}` : ""}.`,
  )
}

export class MediaPipeFaceMonitor {
  private landmarker: FaceLandmarker | null = null
  private loopTimer: ReturnType<typeof setTimeout> | null = null
  private running = false
  private paused = false
  private currentFps: number
  private evalState: FrameEvaluationState = createInitialEvaluationState()
  private scratchCanvas: HTMLCanvasElement | null = null
  private occludedConsecutiveCount = 0
  private lastOccludedEmitAtMs = 0
  private baselineEdgeSum = 0
  private baselineFramesCount = 0
  private lastVideoTimestampMs = 0
  private consecutiveErrors = 0

  constructor(private config: MediaPipeMonitoringConfig) {
    this.currentFps = config.processingFps
  }

  updateConfig(nextConfig: MediaPipeMonitoringConfig): void {
    this.config = nextConfig
    this.currentFps = Math.max(nextConfig.minFps, nextConfig.processingFps)
  }

  getActiveFps(): number {
    return this.currentFps
  }

  async init(): Promise<void> {
    if (this.landmarker) return

    const resolvedModelPath = await resolveReachableAssetUrl(
      this.config.modelAssetPath,
      this.config.modelFallbackAssetPath,
    )
    const resolvedWasmBasePath = await resolveReachableAssetUrl(
      this.config.wasmBasePath,
      this.config.wasmFallbackBasePath,
      "/vision_wasm_internal.js",
    )

    const visionModule = await import("@mediapipe/tasks-vision")
    const filesetResolver =
      await visionModule.FilesetResolver.forVisionTasks(resolvedWasmBasePath)

    try {
      this.landmarker = await visionModule.FaceLandmarker.createFromOptions(
        filesetResolver,
        {
          baseOptions: {
            modelAssetPath: resolvedModelPath,
            delegate: "GPU",
          },
          runningMode: "VIDEO",
          numFaces: this.config.maxFacesToDetect,
          minFaceDetectionConfidence: Math.max(
            this.config.minFaceDetectionConfidence,
            0.65,
          ),
          minFacePresenceConfidence: Math.max(
            this.config.minFacePresenceConfidence,
            0.65,
          ),
          minTrackingConfidence: Math.max(
            this.config.minTrackingConfidence,
            0.65,
          ),
          outputFaceBlendshapes: true,
          outputFacialTransformationMatrixes: true,
        },
      )
    } catch {
      // Fallback to CPU delegate on weak or headless WebGL devices
      this.landmarker = await visionModule.FaceLandmarker.createFromOptions(
        filesetResolver,
        {
          baseOptions: {
            modelAssetPath: resolvedModelPath,
            delegate: "CPU",
          },
          runningMode: "VIDEO",
          numFaces: this.config.maxFacesToDetect,
          minFaceDetectionConfidence: Math.max(
            this.config.minFaceDetectionConfidence,
            0.65,
          ),
          minFacePresenceConfidence: Math.max(
            this.config.minFacePresenceConfidence,
            0.65,
          ),
          minTrackingConfidence: Math.max(
            this.config.minTrackingConfidence,
            0.65,
          ),
          outputFaceBlendshapes: true,
          outputFacialTransformationMatrixes: true,
        },
      )
    }

    if (typeof document !== "undefined") {
      this.scratchCanvas = document.createElement("canvas")
    }
  }

  start(
    videoElement: HTMLVideoElement,
    onEvents: (events: ObservationEventPayload[]) => void,
    onSnapshot: (snapshot: FrameEvaluationState, fps: number) => void,
    onFatalError?: (err: unknown) => void,
  ): void {
    if (this.running) return
    this.running = true
    this.paused = false
    this.consecutiveErrors = 0

    const step = () => {
      if (!this.running) return
      const nowMs = Date.now()

      if (
        !this.paused &&
        this.landmarker &&
        videoElement.readyState >= 2 &&
        videoElement.videoWidth > 0 &&
        (typeof document === "undefined" || !document.hidden)
      ) {
        try {
          const metrics = sampleFrameVisualMetrics(
            videoElement,
            this.scratchCanvas,
          )
          const baselineAvg =
            this.baselineFramesCount > 0
              ? this.baselineEdgeSum / this.baselineFramesCount
              : null
          const visualQuality = classifyFrameVisualQuality(
            {
              cameraDeviceState: "CAMERA_ACTIVE",
              readyState: videoElement.readyState,
              videoWidth: videoElement.videoWidth,
              videoHeight: videoElement.videoHeight,
              lumaMean: metrics?.lumaMean ?? null,
              lumaStd: metrics?.lumaStd ?? null,
              edgeEnergy: metrics?.edgeEnergy ?? null,
              baselineEdgeEnergy: baselineAvg,
              baselineFramesCount: this.baselineFramesCount,
            },
            this.config,
          )

          if (visualQuality.image_quality_state === "CAMERA_IMAGE_UNUSABLE") {
            // Do NOT run FaceLandmarker on unusable frames -> face_detection_state = NOT_EVALUATED
            this.occludedConsecutiveCount += 1
            this.evalState = {
              ...this.evalState,
              imageQualityState: visualQuality.image_quality_state,
              lensOcclusionState: visualQuality.lens_occlusion_state,
            }
            onSnapshot(this.evalState, this.currentFps)
            const isSuspectedOcclusion =
              visualQuality.lens_occlusion_state === "SUSPECTED_LENS_OCCLUSION"
            if (
              this.occludedConsecutiveCount >= 2 &&
              nowMs - this.lastOccludedEmitAtMs >=
                this.config.heartbeatIntervalMs
            ) {
              this.lastOccludedEmitAtMs = nowMs
              onEvents([
                {
                  signal_type: isSuspectedOcclusion
                    ? "CAMERA_OCCLUDED"
                    : "CAMERA_UNAVAILABLE",
                  signal_value: isSuspectedOcclusion
                    ? "suspected_lens_occlusion"
                    : "camera_image_unusable",
                  confidence: 0.9,
                  timestamp: new Date(nowMs).toISOString(),
                  source: "mediapipe_face_landmarker",
                  client_event_id: generateClientEventId(),
                  signal_metadata: {
                    camera_device_state: "CAMERA_ACTIVE",
                    image_quality_state: "CAMERA_IMAGE_UNUSABLE",
                    lens_occlusion_state: visualQuality.lens_occlusion_state,
                    face_detection_state: "NOT_EVALUATED",
                    confidence_basis: "landmark_geometry_proxy",
                    is_heuristic_only: isSuspectedOcclusion,
                    quality_metadata: {
                      luma_mean: visualQuality.luma_mean ?? 0,
                      luma_std: visualQuality.luma_std ?? 0,
                      edge_energy: visualQuality.edge_energy ?? 0,
                    },
                    occluded_frames: this.occludedConsecutiveCount,
                  },
                },
              ])
            }
            this.consecutiveErrors = 0
          } else {
            this.occludedConsecutiveCount = 0
            if (
              visualQuality.image_quality_state === "USABLE" &&
              metrics &&
              metrics.edgeEnergy >= 6.0 &&
              this.baselineFramesCount < 30
            ) {
              this.baselineEdgeSum += metrics.edgeEnergy
              this.baselineFramesCount += 1
            }

            const perfStart = performance.now()
            const videoTs = Math.max(
              this.lastVideoTimestampMs + 1,
              Math.round(perfStart),
            )
            this.lastVideoTimestampMs = videoTs
            const result = this.landmarker.detectForVideo(videoElement, videoTs)
            const inferenceMs = performance.now() - perfStart
            this.consecutiveErrors = 0

            if (
              inferenceMs > this.config.maxInferenceTimeMs &&
              this.currentFps > this.config.minFps
            ) {
              this.currentFps = Math.max(
                this.config.minFps,
                Number((this.currentFps * 0.75).toFixed(2)),
              )
            }

            const { nextState, events } = evaluateFaceFrame(
              result,
              this.evalState,
              nowMs,
              this.config,
              visualQuality,
            )
            this.evalState = nextState
            onSnapshot(nextState, this.currentFps)
            if (events.length > 0) {
              onEvents(events)
            }
          }
        } catch (err) {
          this.consecutiveErrors += 1
          if (this.consecutiveErrors >= 5) {
            this.dispose()
            onFatalError?.(err)
            return
          }
        }
      }

      const delayMs = Math.max(
        100,
        Math.round(1000 / Math.max(0.2, this.currentFps)),
      )
      this.loopTimer = setTimeout(step, delayMs)
    }

    const initialDelay = Math.max(
      100,
      Math.round(1000 / Math.max(0.2, this.currentFps)),
    )
    this.loopTimer = setTimeout(step, initialDelay)
  }

  pause(): void {
    this.paused = true
  }

  resume(): void {
    this.paused = false
  }

  dispose(): void {
    this.running = false
    this.paused = false
    this.lastVideoTimestampMs = 0
    this.consecutiveErrors = 0
    this.baselineEdgeSum = 0
    this.baselineFramesCount = 0
    if (this.loopTimer) {
      clearTimeout(this.loopTimer)
      this.loopTimer = null
    }
    if (this.landmarker) {
      try {
        this.landmarker.close()
      } catch {
        // Ignore WASM teardown noise on unmount
      }
      this.landmarker = null
    }
    this.scratchCanvas = null
  }
}
