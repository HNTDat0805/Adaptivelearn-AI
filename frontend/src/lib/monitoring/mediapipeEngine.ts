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

export interface GazeEstimate {
  available: boolean
  offScreenLikely: boolean
  direction?: GazeDirection | null
  horizontalRatio: number | null
  verticalRatio: number | null
  reason?: string
}

export interface EyeStateEstimate {
  available: boolean
  eyesClosed: boolean
  blinkScore: number | null
  reason?: string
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
  confidence: number
  lastPresenceKind: "NONE" | "SINGLE" | "MULTIPLE" | "LOW_CONFIDENCE"
  noFaceStartedAtMs: number | null
  offScreenStartedAtMs: number | null
  headDivertedStartedAtMs: number | null
  eyesClosedStartedAtMs: number | null
  multiFaceConsecutiveFrames: number
  multiFaceStartedAtMs: number | null
  profileTurnGraceStartedAtMs: number | null
  lastNonForwardHeadDirection: Exclude<HeadDirection, "forward"> | null
  headForwardConsecutiveFrames: number
  lastFacePresentEmitAtMs: number
  lastNoFaceEmitAtMs: number
  lastMultiFaceEmitAtMs: number
  lastOffScreenEmitAtMs: number
  lastHeadDivertedEmitAtMs: number
  lastEyeClosureEmitAtMs: number
  lastLowConfEmitAtMs: number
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
    confidence: 0,
    lastPresenceKind: "NONE",
    noFaceStartedAtMs: null,
    offScreenStartedAtMs: null,
    headDivertedStartedAtMs: null,
    eyesClosedStartedAtMs: null,
    multiFaceConsecutiveFrames: 0,
    multiFaceStartedAtMs: null,
    profileTurnGraceStartedAtMs: null,
    lastNonForwardHeadDirection: null,
    headForwardConsecutiveFrames: 0,
    lastFacePresentEmitAtMs: 0,
    lastNoFaceEmitAtMs: 0,
    lastMultiFaceEmitAtMs: 0,
    lastOffScreenEmitAtMs: 0,
    lastHeadDivertedEmitAtMs: 0,
    lastEyeClosureEmitAtMs: 0,
    lastLowConfEmitAtMs: 0,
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
 * facial transformation matrix.
 */
export function extractHeadPoseFromMatrix(
  matrixData: ArrayLike<number>,
): HeadPoseAngles | null {
  if (!matrixData || matrixData.length < 12) return null
  // Column-major 4x4 rotation upper-left 3x3:
  // m00=0, m10=1, m20=2, m01=4, m11=5, m21=6, m02=8, m12=9, m22=10
  const m00 = matrixData[0]
  const m10 = matrixData[1]
  const m20 = matrixData[2]
  const m21 = matrixData[6]
  const m22 = matrixData[10]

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
    pitchRad = Math.atan2(-matrixData[9], matrixData[5])
    yawRad = Math.atan2(-m20, sy)
    rollRad = 0
  }

  return {
    yawDegrees: Number((yawRad * radToDeg).toFixed(2)),
    pitchDegrees: Number((pitchRad * radToDeg).toFixed(2)),
    rollDegrees: Number((rollRad * radToDeg).toFixed(2)),
  }
}

/**
 * Geometric fallback for head pose estimation from core facial landmarks
 * (nose tip=1, left cheek/eye outer=33, right eye outer=263, forehead=10, chin=152).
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

  const eyeSpan = Math.max(0.01, Math.abs(rightEye.x - leftEye.x))
  const eyeMidX = (leftEye.x + rightEye.x) / 2
  const yawNormalized = (nose.x - eyeMidX) / (eyeSpan * 0.5)
  const yawDegrees = Number(
    (Math.max(-1.5, Math.min(1.5, yawNormalized)) * 45).toFixed(2),
  )

  const faceHeight = Math.max(0.01, Math.abs(chin.y - top.y))
  const faceMidY = (top.y + chin.y) / 2
  const pitchNormalized = (nose.y - faceMidY) / (faceHeight * 0.5)
  const pitchDegrees = Number(
    (Math.max(-1.5, Math.min(1.5, pitchNormalized)) * 40).toFixed(2),
  )

  const rollRad = Math.atan2(rightEye.y - leftEye.y, rightEye.x - leftEye.x)
  const rollDegrees = Number(((rollRad * 180) / Math.PI).toFixed(2))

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

/**
 * Evaluate eye open/closure state from ARKit eyeBlink blendshapes or
 * non-degenerate eyelid aspect ratio. Returns available=false when eye closure
 * cannot be determined reliably (never fabricates closure).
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
      }
    }
  }

  if (landmarks && landmarks.length >= 387) {
    const lOuter = landmarks[33]
    const lInner = landmarks[133]
    const lTop = landmarks[159]
    const lBot = landmarks[145]
    const rInner = landmarks[362]
    const rOuter = landmarks[263]
    const rTop = landmarks[386]
    const rBot = landmarks[374]
    const hasDistinctEyelids =
      lTop &&
      lBot &&
      rTop &&
      rBot &&
      (lTop.x !== 0.5 || lBot.x !== 0.5 || rTop.x !== 0.5 || rBot.x !== 0.5)
    if (lOuter && lInner && rInner && rOuter && hasDistinctEyelids) {
      const lWidth = Math.max(0.01, Math.abs(lInner.x - lOuter.x))
      const rWidth = Math.max(0.01, Math.abs(rOuter.x - rInner.x))
      const lEar = Math.abs(lTop.y - lBot.y) / lWidth
      const rEar = Math.abs(rTop.y - rBot.y) / rWidth
      const avgEar = (lEar + rEar) / 2
      const closed = avgEar <= 0.11
      return {
        available: true,
        eyesClosed: closed,
        blinkScore: Number(
          Math.max(0, Math.min(1, (0.22 - avgEar) * 5)).toFixed(3),
        ),
      }
    }
  }

  return {
    available: false,
    eyesClosed: false,
    blinkScore: null,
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
 * Estimate uncalibrated approximate gaze direction strictly from eye blendshapes
 * or iris landmarks. Never infers gaze from head pose; returns available=false
 * when eye gaze data is missing or occluded by blinking.
 */
export function estimateApproximateGaze(
  landmarks: readonly NormalizedLandmark[],
  blendshapes: Classifications | undefined,
  _headAngles: HeadPoseAngles | null,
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
      const horizThresh = config.offScreenGazeThresholdRatio + 0.15
      const vertThresh = config.offScreenGazeThresholdRatio + 0.2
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
      }
    }
  }

  // Fallback: MediaPipe iris landmarks (468..477) within eye corners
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
      const leftWidth = Math.max(0.005, Math.abs(leftInner.x - leftOuter.x))
      const rightWidth = Math.max(0.005, Math.abs(rightOuter.x - rightInner.x))
      const signedLeftX = (leftIris.x - leftOuter.x) / leftWidth - 0.5
      const signedRightX = (rightIris.x - rightInner.x) / rightWidth - 0.5
      const avgSignedX = (signedLeftX + signedRightX) / 2
      const avgHorizOffset =
        (Math.abs(signedLeftX) + Math.abs(signedRightX)) / 2

      let vertRatio: number | null = null
      let signedVert = 0
      const lTop = landmarks[159]
      const lBot = landmarks[145]
      const rTop = landmarks[386]
      const rBot = landmarks[374]
      if (
        lTop &&
        lBot &&
        rTop &&
        rBot &&
        Math.abs(lBot.y - lTop.y) >= 0.012 &&
        Math.abs(rBot.y - rTop.y) >= 0.012
      ) {
        const lH = Math.abs(lBot.y - lTop.y)
        const rH = Math.abs(rBot.y - rTop.y)
        const lVy = (leftIris.y - Math.min(lTop.y, lBot.y)) / lH - 0.5
        const rVy = (rightIris.y - Math.min(rTop.y, rBot.y)) / rH - 0.5
        signedVert = (lVy + rVy) / 2
        vertRatio = Number(((Math.abs(lVy) + Math.abs(rVy)) / 2).toFixed(3))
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
      }
    }
  }

  return {
    available: false,
    offScreenLikely: false,
    direction: null,
    horizontalRatio: null,
    verticalRatio: null,
    reason: "eye_landmarks_unavailable",
  }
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
 * emit bounded, structured observational events without over-emitting duplicates.
 */
export function evaluateFaceFrame(
  result: Partial<FaceLandmarkerResult> | null | undefined,
  prev: FrameEvaluationState,
  nowMs: number,
  config: MediaPipeMonitoringConfig,
): { nextState: FrameEvaluationState; events: ObservationEventPayload[] } {
  const events: ObservationEventPayload[] = []
  const tsIso = new Date(nowMs).toISOString()
  const rawFaces = result?.faceLandmarks ?? []
  const distinctFaces = filterDistinctValidFaces(rawFaces, config)
  const faceCount = distinctFaces.length
  const next: FrameEvaluationState = { ...prev, faceCount }

  const makeEvent = (
    signal_type: string,
    confidence: number,
    signal_value?: string,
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
        ...signal_metadata,
      },
    }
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
    next.eyesClosedStartedAtMs = null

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
            makeEvent("HEAD_AWAY", graceConfidence, preservedDir, {
              head_direction: preservedDir,
              inferred_from_profile_loss: true,
            }),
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
        makeEvent("NO_FACE_DETECTED", 0.9, "no_face_in_frame", {
          face_count: 0,
        }),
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
    next.confidence = conf
    next.multiFaceConsecutiveFrames = prev.multiFaceConsecutiveFrames + 1
    next.multiFaceStartedAtMs = prev.multiFaceStartedAtMs ?? nowMs
    const elapsedMultiMs = nowMs - next.multiFaceStartedAtMs
    const confirmedMulti =
      next.multiFaceConsecutiveFrames >= config.multiFaceMinConsecutiveFrames &&
      elapsedMultiMs >= config.multiFaceMinSustainedMs

    const shouldEmitMulti =
      confirmedMulti &&
      (prev.lastPresenceKind !== "MULTIPLE" ||
        nowMs - prev.lastMultiFaceEmitAtMs >=
          Math.min(config.heartbeatIntervalMs, 3000))
    if (shouldEmitMulti) {
      events.push(
        makeEvent("MULTIPLE_FACES_DETECTED", conf, `face_count_${faceCount}`, {
          face_count: faceCount,
          consecutive_frames: next.multiFaceConsecutiveFrames,
          sustained_ms: elapsedMultiMs,
        }),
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
    if (
      prev.lastPresenceKind !== "LOW_CONFIDENCE" ||
      nowMs - prev.lastLowConfEmitAtMs >= config.heartbeatIntervalMs
    ) {
      events.push(
        makeEvent(
          "LOW_DETECTION_CONFIDENCE",
          confidence,
          "low_landmark_confidence",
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

  next.headPose = pose
  next.headDirection = headDirection
  next.eyeState = eyeState
  next.gazeEstimate = gazeEstimate

  // Emit FACE_PRESENT on transition or periodic heartbeat
  const shouldEmitPresent =
    prev.lastPresenceKind !== "SINGLE" ||
    nowMs - prev.lastFacePresentEmitAtMs >= config.heartbeatIntervalMs
  if (shouldEmitPresent) {
    events.push(
      makeEvent("FACE_PRESENT", confidence, "face_detected", {
        face_count: 1,
        face_stable: next.faceStable,
        head_direction: headDirection,
        eyes_closed: eyeState.eyesClosed,
      }),
    )
    next.lastFacePresentEmitAtMs = nowMs
  }
  next.lastPresenceKind = "SINGLE"

  // Emit HEAD_DIRECTION_CHANGED on transition and periodic HEAD_DOWN / HEAD_AWAY
  // when sustained, or HEAD_FORWARD on recovery
  const headTransitioned =
    (prev.lastPresenceKind === "SINGLE" &&
      prev.headDirection !== headDirection) ||
    (prev.lastPresenceKind !== "SINGLE" && headDirection !== "forward")

  if (headTransitioned) {
    events.push(
      makeEvent("HEAD_DIRECTION_CHANGED", confidence, headDirection, {
        previous_direction:
          prev.lastPresenceKind === "SINGLE" ? prev.headDirection : null,
        head_direction: headDirection,
        yaw_deg: pose?.yawDegrees ?? null,
        pitch_deg: pose?.pitchDegrees ?? null,
        roll_deg: pose?.rollDegrees ?? null,
      }),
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
        makeEvent(directionalSignal, confidence, headDirection, {
          head_direction: headDirection,
          yaw_deg: pose?.yawDegrees ?? null,
          pitch_deg: pose?.pitchDegrees ?? null,
          roll_deg: pose?.rollDegrees ?? null,
        }),
      )
      next.lastHeadDivertedEmitAtMs = nowMs
    }
  } else {
    if (prev.headDivertedStartedAtMs !== null) {
      events.push(
        makeEvent("HEAD_FORWARD", confidence, "head_returned_forward", {
          head_direction: "forward",
          yaw_deg: pose?.yawDegrees ?? null,
          pitch_deg: pose?.pitchDegrees ?? null,
        }),
      )
    }
    next.lastNonForwardHeadDirection = null
    next.headDivertedStartedAtMs = null
  }

  // Evaluate Eye Closure State (short blink vs prolonged eye closure)
  if (eyeState.available && eyeState.eyesClosed) {
    if (next.eyesClosedStartedAtMs === null) {
      next.eyesClosedStartedAtMs = nowMs
    }
    const elapsedEyeMs = nowMs - next.eyesClosedStartedAtMs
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
            {
              blink_score: eyeState.blinkScore,
              duration_ms: elapsedEyeMs,
            },
          ),
        )
        next.lastEyeClosureEmitAtMs = nowMs
      }
    } else if (prev.eyesClosedStartedAtMs === null) {
      events.push(
        makeEvent("EYES_CLOSED", confidence, "eyes_closed_brief", {
          blink_score: eyeState.blinkScore,
          duration_ms: elapsedEyeMs,
        }),
      )
    }
  } else {
    next.eyesClosedStartedAtMs = null
  }

  // Emit POSSIBLE_OFF_SCREEN_GAZE strictly when actual eye gaze data is available
  if (gazeEstimate.available && gazeEstimate.offScreenLikely) {
    if (next.offScreenStartedAtMs === null) {
      next.offScreenStartedAtMs = nowMs
    }
    const elapsedOffMs = nowMs - next.offScreenStartedAtMs
    const isPeriodic =
      nowMs - prev.lastOffScreenEmitAtMs >=
      Math.min(config.heartbeatIntervalMs, 5000)
    if (
      prev.offScreenStartedAtMs === null ||
      (elapsedOffMs >= 1000 && isPeriodic)
    ) {
      events.push(
        makeEvent(
          "POSSIBLE_OFF_SCREEN_GAZE",
          Number((confidence * 0.85).toFixed(3)),
          gazeEstimate.direction
            ? `gaze_${gazeEstimate.direction}`
            : `approximate_${headDirection}`,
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
  } else {
    if (
      prev.offScreenStartedAtMs !== null &&
      gazeEstimate.available &&
      headDirection === "forward"
    ) {
      events.push(
        makeEvent("GAZE_FORWARD", confidence, "gaze_returned_on_screen", {
          calibrated: false,
          gaze_direction: "forward",
          head_direction: headDirection,
          horizontal_ratio: gazeEstimate.horizontalRatio,
          vertical_ratio: gazeEstimate.verticalRatio,
        }),
      )
    }
    next.offScreenStartedAtMs = null
  }

  return { nextState: next, events }
}

/**
 * Evaluate pixel brightness/variance on a downsampled 32x24 video frame to
 * detect covered lenses or dead black camera feeds cleanly.
 */
export function isFrameOccluded(
  video: HTMLVideoElement,
  scratchCanvas: HTMLCanvasElement | null,
  config: MediaPipeMonitoringConfig,
): boolean {
  if (!scratchCanvas || video.readyState < 2 || video.videoWidth === 0) {
    return false
  }
  const ctx = scratchCanvas.getContext("2d", { willReadFrequently: true })
  if (!ctx) return false
  scratchCanvas.width = 32
  scratchCanvas.height = 24
  ctx.drawImage(video, 0, 0, 32, 24)
  const pixels = ctx.getImageData(0, 0, 32, 24).data
  const total = 32 * 24
  let sum = 0
  let sumSq = 0
  for (let i = 0; i < pixels.length; i += 4) {
    const luma =
      0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2]
    sum += luma
    sumSq += luma * luma
  }
  const mean = sum / total
  const variance = Math.max(0, sumSq / total - mean * mean)
  return (
    mean < config.darkFrameMeanThreshold &&
    variance < config.darkFrameVarianceThreshold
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
          const occluded = isFrameOccluded(
            videoElement,
            this.scratchCanvas,
            this.config,
          )
          if (occluded) {
            this.occludedConsecutiveCount += 1
            if (
              this.occludedConsecutiveCount >= 2 &&
              nowMs - this.lastOccludedEmitAtMs >=
                this.config.heartbeatIntervalMs
            ) {
              this.lastOccludedEmitAtMs = nowMs
              onEvents([
                {
                  signal_type: "CAMERA_UNAVAILABLE",
                  signal_value: "camera_occluded_or_dark",
                  confidence: 0.9,
                  timestamp: new Date(nowMs).toISOString(),
                  source: "mediapipe_face_landmarker",
                  client_event_id: generateClientEventId(),
                  signal_metadata: {
                    occluded_frames: this.occludedConsecutiveCount,
                  },
                },
              ])
            }
            this.consecutiveErrors = 0
          } else {
            this.occludedConsecutiveCount = 0
            const perfStart = performance.now()
            const videoTs = Math.max(
              this.lastVideoTimestampMs + 1,
              Math.round(perfStart),
            )
            this.lastVideoTimestampMs = videoTs
            const result = this.landmarker.detectForVideo(videoElement, videoTs)
            const inferenceMs = performance.now() - perfStart
            this.consecutiveErrors = 0

            // Adaptive FPS shedding for weak devices without blocking UI thread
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
