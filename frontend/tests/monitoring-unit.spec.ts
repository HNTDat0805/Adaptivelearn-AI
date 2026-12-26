import { expect, test } from "@playwright/test"
import {
  getDefaultMediaPipeConfig,
  mergeServerMonitoringConfig,
} from "../src/lib/monitoring/config"
import {
  classifyFrameVisualQuality,
  classifyHeadDirection,
  createInitialEvaluationState,
  detectClientCapabilities,
  estimateApproximateGaze,
  evaluateEyeState,
  evaluateFaceFrame,
  evaluateFacialExpression,
  extractHeadPoseFromLandmarks,
  extractHeadPoseFromMatrix,
  MediaPipeFaceMonitor,
  resolveReachableAssetUrl,
} from "../src/lib/monitoring/mediapipeEngine"
import { enqueueKeyedAsyncOp, iceServersHaveTurn } from "../src/utils/index"

function buildSyntheticFaceLandmarks(overrides?: {
  noseX?: number
  noseY?: number
  visibility?: number
  includeIris?: boolean
  irisOffsetX?: number
  offsetX?: number
  offsetY?: number
  scale?: number
}) {
  const total = overrides?.includeIris === false ? 468 : 478
  const ox = overrides?.offsetX ?? 0
  const oy = overrides?.offsetY ?? 0
  const sc = overrides?.scale ?? 1
  const pt = (x: number, y: number, z = 0, visOverride?: number) => ({
    x: 0.5 + (x - 0.5) * sc + ox,
    y: 0.5 + (y - 0.5) * sc + oy,
    z,
    visibility: visOverride ?? overrides?.visibility ?? 0.95,
    presence: visOverride ?? overrides?.visibility ?? 0.95,
  })
  const landmarks = Array.from({ length: total }, () => pt(0.5, 0.5, 0))
  // Eye corners & forehead/chin/nose reference points
  landmarks[1] = pt(overrides?.noseX ?? 0.5, overrides?.noseY ?? 0.5, -0.05)
  landmarks[33] = pt(0.4, 0.45, 0)
  landmarks[133] = pt(0.46, 0.45, 0)
  landmarks[362] = pt(0.54, 0.45, 0)
  landmarks[263] = pt(0.6, 0.45, 0)
  landmarks[10] = pt(0.5, 0.3, 0)
  landmarks[152] = pt(0.5, 0.7, 0)

  if (total >= 478) {
    const offset = overrides?.irisOffsetX ?? 0
    landmarks[468] = pt(0.43 + offset, 0.45, 0, 0.95)
    landmarks[473] = pt(0.57 + offset, 0.45, 0, 0.95)
  }
  return landmarks
}

test.describe("MediaPipe Client CV Pure Engine Unit Tests", () => {
  test("detects zero faces -> NO_FACE_DETECTED", () => {
    const cfg = getDefaultMediaPipeConfig()
    const state = createInitialEvaluationState()
    state.lastPresenceKind = "SINGLE"

    const { nextState, events } = evaluateFaceFrame(
      { faceLandmarks: [] },
      state,
      10000,
      cfg,
    )
    expect(nextState.faceCount).toBe(0)
    expect(nextState.faceStable).toBe(false)
    expect(events.map((e) => e.signal_type)).toContain("NO_FACE_DETECTED")
  })

  test("deduplicates overlapping faces and ignores tiny/weak ghost secondary faces", () => {
    const cfg = getDefaultMediaPipeConfig()
    const primaryFace = buildSyntheticFaceLandmarks()

    // 1. Overlapping duplicate faces deduplicate to 1 face (no MULTIPLE_FACES_DETECTED)
    const dupRes = evaluateFaceFrame(
      { faceLandmarks: [primaryFace, primaryFace] },
      createInitialEvaluationState(),
      10000,
      cfg,
    )
    expect(dupRes.nextState.faceCount).toBe(1)
    expect(dupRes.events.map((e) => e.signal_type)).toContain("FACE_PRESENT")
    expect(dupRes.events.map((e) => e.signal_type)).not.toContain(
      "MULTIPLE_FACES_DETECTED",
    )

    // 2. Tiny or low-confidence ghost secondary face alongside primary is filtered out
    const tinyGhost = buildSyntheticFaceLandmarks({
      offsetX: 0.35,
      offsetY: -0.35,
      scale: 0.15,
    })
    const weakGhost = buildSyntheticFaceLandmarks({
      offsetX: -0.3,
      visibility: 0.2,
    })
    const ghostRes = evaluateFaceFrame(
      { faceLandmarks: [primaryFace, tinyGhost, weakGhost] },
      createInitialEvaluationState(),
      10500,
      cfg,
    )
    expect(ghostRes.nextState.faceCount).toBe(1)
    expect(ghostRes.events.map((e) => e.signal_type)).toContain("FACE_PRESENT")
    expect(ghostRes.events.map((e) => e.signal_type)).not.toContain(
      "MULTIPLE_FACES_DETECTED",
    )
  })

  test("requires sustained distinct faces before emitting MULTIPLE_FACES_DETECTED with honest confidence", () => {
    const cfg = getDefaultMediaPipeConfig()
    let state = createInitialEvaluationState()
    const leftFace = buildSyntheticFaceLandmarks({ offsetX: -0.22 })
    const rightFace = buildSyntheticFaceLandmarks({
      offsetX: 0.22,
      visibility: 0.72,
    })

    // Frame 1 & 2 (< 3 frames, < 1500ms): suppressed
    const f1 = evaluateFaceFrame(
      { faceLandmarks: [leftFace, rightFace] },
      state,
      10000,
      cfg,
    )
    state = f1.nextState
    expect(state.faceCount).toBe(2)
    expect(f1.events).toEqual([])

    const f2 = evaluateFaceFrame(
      { faceLandmarks: [leftFace, rightFace] },
      state,
      10800,
      cfg,
    )
    state = f2.nextState
    expect(f2.events).toEqual([])

    // Frame 3 at +1600ms (>= 3 frames & >= 1500ms): emits MULTIPLE_FACES_DETECTED
    const f3 = evaluateFaceFrame(
      { faceLandmarks: [leftFace, rightFace] },
      state,
      11600,
      cfg,
    )
    const multiEvt = f3.events.find(
      (e) => e.signal_type === "MULTIPLE_FACES_DETECTED",
    )
    expect(multiEvt).toBeDefined()
    expect(multiEvt?.confidence).toBeLessThanOrEqual(0.72)
  })

  test("preserves HEAD_AWAY during brief horizontal profile loss, and emits NO_FACE_DETECTED immediately for vertical tilt or transient turns", () => {
    const cfg = getDefaultMediaPipeConfig()
    let state = createInitialEvaluationState()

    // Strong right head turn held >= 1000ms -> HEAD_AWAY
    const turnedFace = buildSyntheticFaceLandmarks({ noseX: 0.61 })
    const turn1 = evaluateFaceFrame(
      { faceLandmarks: [turnedFace] },
      state,
      10000,
      cfg,
    )
    state = turn1.nextState
    expect(turn1.events.map((e) => e.signal_type)).toContain("HEAD_AWAY")

    const turn2 = evaluateFaceFrame(
      { faceLandmarks: [turnedFace] },
      state,
      11100,
      cfg,
    )
    state = turn2.nextState

    // Brief horizontal landmark loss (< 2000ms) -> continues HEAD_AWAY instead of NO_FACE_DETECTED
    const loss1 = evaluateFaceFrame({ faceLandmarks: [] }, state, 11500, cfg)
    state = loss1.nextState
    expect(state.headDirection).toBe("right")
    expect(loss1.events.map((e) => e.signal_type)).not.toContain(
      "NO_FACE_DETECTED",
    )

    // At 13200 (1700ms after first loss < 2000ms, 2100ms since last HEAD_AWAY >= 2000ms) -> inferred HEAD_AWAY
    const loss2 = evaluateFaceFrame({ faceLandmarks: [] }, state, 13200, cfg)
    state = loss2.nextState
    expect(loss2.events.map((e) => e.signal_type)).toContain("HEAD_AWAY")
    expect(loss2.events.map((e) => e.signal_type)).not.toContain(
      "NO_FACE_DETECTED",
    )

    // After grace period expires (>= 2000ms from first loss at 11500) -> NO_FACE_DETECTED
    const expired = evaluateFaceFrame({ faceLandmarks: [] }, state, 13600, cfg)
    expect(expired.nextState.lastPresenceKind).toBe("NONE")
    expect(expired.events.map((e) => e.signal_type)).toContain(
      "NO_FACE_DETECTED",
    )

    // Vertical tilt (e.g. standing up / tilting camera to ceiling) -> NO_FACE_DETECTED immediately
    let upState = createInitialEvaluationState()
    const upFace = buildSyntheticFaceLandmarks({ noseY: 0.32 })
    upState = evaluateFaceFrame(
      { faceLandmarks: [upFace] },
      upState,
      20000,
      cfg,
    ).nextState
    upState = evaluateFaceFrame(
      { faceLandmarks: [upFace] },
      upState,
      21200,
      cfg,
    ).nextState
    const upLoss = evaluateFaceFrame({ faceLandmarks: [] }, upState, 21700, cfg)
    expect(upLoss.events.map((e) => e.signal_type)).toContain(
      "NO_FACE_DETECTED",
    )

    // Brief (< 1000ms) horizontal turn before camera points to ceiling -> NO_FACE_DETECTED immediately
    let transientState = createInitialEvaluationState()
    transientState = evaluateFaceFrame(
      { faceLandmarks: [turnedFace] },
      transientState,
      30000,
      cfg,
    ).nextState
    const transientLoss = evaluateFaceFrame(
      { faceLandmarks: [] },
      transientState,
      30500,
      cfg,
    )
    expect(transientLoss.events.map((e) => e.signal_type)).toContain(
      "NO_FACE_DETECTED",
    )
  })

  test("suppresses GAZE_FORWARD while headDirection remains turned away", () => {
    const cfg = getDefaultMediaPipeConfig()
    const turnedHead = buildSyntheticFaceLandmarks({
      noseX: 0.61,
      includeIris: false,
    })
    const offEyeBlendshapes = {
      headIndex: 0,
      headName: "default",
      categories: [
        {
          categoryName: "eyeLookOutLeft",
          score: 0.8,
          index: 0,
          displayName: "",
        },
        {
          categoryName: "eyeLookInRight",
          score: 0.75,
          index: 1,
          displayName: "",
        },
      ],
    }
    const centeredEyeBlendshapes = {
      headIndex: 0,
      headName: "default",
      categories: [
        {
          categoryName: "eyeLookOutLeft",
          score: 0.02,
          index: 0,
          displayName: "",
        },
        {
          categoryName: "eyeLookInRight",
          score: 0.02,
          index: 1,
          displayName: "",
        },
      ],
    }

    let state = createInitialEvaluationState()
    const f1 = evaluateFaceFrame(
      { faceLandmarks: [turnedHead], faceBlendshapes: [offEyeBlendshapes] },
      state,
      10000,
      cfg,
    )
    state = f1.nextState
    expect(state.headDirection).toBe("right")
    expect(state.offScreenStartedAtMs).toBe(10000)

    // Eyes center inside skull while head is STILL turned right -> must NOT emit GAZE_FORWARD
    const f2 = evaluateFaceFrame(
      {
        faceLandmarks: [turnedHead],
        faceBlendshapes: [centeredEyeBlendshapes],
      },
      state,
      11000,
      cfg,
    )
    expect(f2.nextState.headDirection).toBe("right")
    expect(f2.events.map((e) => e.signal_type)).not.toContain("GAZE_FORWARD")
  })

  test("requires hysteresis clearance and 2 consecutive forward frames before emitting HEAD_FORWARD", () => {
    const cfg = getDefaultMediaPipeConfig()
    let state = createInitialEvaluationState()

    // Turn head right (yaw ~ 28 deg >= 18 deg)
    const turnedRight = buildSyntheticFaceLandmarks({ noseX: 0.562 })
    const r1 = evaluateFaceFrame(
      { faceLandmarks: [turnedRight] },
      state,
      10000,
      cfg,
    )
    state = r1.nextState
    expect(state.headDirection).toBe("right")

    // Slight dip still inside hysteresis band (yaw ~ 14 deg >= 13 deg exit) -> stays "right"
    const boundaryFace = buildSyntheticFaceLandmarks({ noseX: 0.531 })
    const rBand = evaluateFaceFrame(
      { faceLandmarks: [boundaryFace] },
      state,
      10500,
      cfg,
    )
    state = rBand.nextState
    expect(state.headDirection).toBe("right")
    expect(rBand.events.map((e) => e.signal_type)).not.toContain("HEAD_FORWARD")

    // Single clearly-forward frame (< 2 consecutive) -> still holds "right"
    const forwardFace = buildSyntheticFaceLandmarks({ noseX: 0.5 })
    const rFwd1 = evaluateFaceFrame(
      { faceLandmarks: [forwardFace] },
      state,
      11000,
      cfg,
    )
    state = rFwd1.nextState
    expect(state.headDirection).toBe("right")
    expect(rFwd1.events.map((e) => e.signal_type)).not.toContain("HEAD_FORWARD")

    // 2nd consecutive clearly-forward frame -> emits HEAD_FORWARD
    const rFwd2 = evaluateFaceFrame(
      { faceLandmarks: [forwardFace] },
      state,
      11500,
      cfg,
    )
    expect(rFwd2.nextState.headDirection).toBe("forward")
    expect(rFwd2.events.map((e) => e.signal_type)).toContain("HEAD_FORWARD")
  })

  test("requires absenceRecoveryMinFrames consecutive valid single-face frames before clearing absence", () => {
    const cfg = getDefaultMediaPipeConfig()
    let state = createInitialEvaluationState()
    state.lastPresenceKind = "SINGLE"

    // Enter absence
    state = evaluateFaceFrame(
      { faceLandmarks: [] },
      state,
      10000,
      cfg,
    ).nextState
    expect(state.noFaceStartedAtMs).toBe(10000)
    expect(state.lastPresenceKind).toBe("NONE")

    const validFace = buildSyntheticFaceLandmarks()

    // Frames 1 & 2 (< 3) during absence -> suppressed, no FACE_PRESENT, absence timer preserved
    const g1 = evaluateFaceFrame(
      { faceLandmarks: [validFace] },
      state,
      10500,
      cfg,
    )
    state = g1.nextState
    expect(state.noFaceStartedAtMs).toBe(10000)
    expect(g1.events.map((e) => e.signal_type)).not.toContain("FACE_PRESENT")

    const g2 = evaluateFaceFrame(
      { faceLandmarks: [validFace] },
      state,
      11000,
      cfg,
    )
    state = g2.nextState
    expect(state.noFaceStartedAtMs).toBe(10000)
    expect(g2.events.map((e) => e.signal_type)).not.toContain("FACE_PRESENT")

    // Frame 3 (>= absenceRecoveryMinFrames) -> clears absence and emits stable FACE_PRESENT
    const g3 = evaluateFaceFrame(
      { faceLandmarks: [validFace] },
      state,
      11500,
      cfg,
    )
    expect(g3.nextState.noFaceStartedAtMs).toBeNull()
    expect(g3.nextState.lastPresenceKind).toBe("SINGLE")
    const fpEvt = g3.events.find((e) => e.signal_type === "FACE_PRESENT")
    expect(fpEvt).toBeDefined()
    expect(fpEvt?.signal_metadata?.face_stable).toBe(true)
  })

  test("flags low detection confidence -> LOW_DETECTION_CONFIDENCE", () => {
    const cfg = getDefaultMediaPipeConfig()
    const state = createInitialEvaluationState()
    const weakFace = buildSyntheticFaceLandmarks({ visibility: 0.2 })

    const { nextState, events } = evaluateFaceFrame(
      { faceLandmarks: [weakFace] },
      state,
      10000,
      cfg,
    )
    expect(nextState.lastPresenceKind).toBe("LOW_CONFIDENCE")
    expect(events.map((e) => e.signal_type)).toContain(
      "LOW_DETECTION_CONFIDENCE",
    )
  })

  test("detects single face -> FACE_PRESENT and tracks stability + HEAD_DIRECTION_CHANGED", () => {
    const cfg = getDefaultMediaPipeConfig()
    let state = createInitialEvaluationState()

    // Forward frame 1 -> emits FACE_PRESENT
    const forwardFace = buildSyntheticFaceLandmarks({ noseX: 0.5 })
    const res1 = evaluateFaceFrame(
      { faceLandmarks: [forwardFace] },
      state,
      10000,
      cfg,
    )
    state = res1.nextState
    expect(res1.nextState.faceCount).toBe(1)
    expect(res1.nextState.headDirection).toBe("forward")
    expect(res1.events.map((e) => e.signal_type)).toContain("FACE_PRESENT")

    // Frames 2 & 3 -> faceStable becomes true
    state = evaluateFaceFrame(
      { faceLandmarks: [forwardFace] },
      state,
      10500,
      cfg,
    ).nextState
    state = evaluateFaceFrame(
      { faceLandmarks: [forwardFace] },
      state,
      11000,
      cfg,
    ).nextState
    expect(state.faceStable).toBe(true)

    // Turn head right -> emits HEAD_DIRECTION_CHANGED
    const rightFace = buildSyntheticFaceLandmarks({ noseX: 0.61 })
    const resTurn = evaluateFaceFrame(
      { faceLandmarks: [rightFace] },
      state,
      12000,
      cfg,
    )
    expect(resTurn.nextState.headDirection).toBe("right")
    expect(resTurn.events.map((e) => e.signal_type)).toContain(
      "HEAD_DIRECTION_CHANGED",
    )
  })

  test("extracts Euler angles from 4x4 matrix and classifies head pose directions", () => {
    const cfg = getDefaultMediaPipeConfig()
    const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    const pose = extractHeadPoseFromMatrix(identity)
    expect(pose).not.toBeNull()
    expect(classifyHeadDirection(pose, cfg)).toBe("forward")

    // Yaw rotation ~35 deg right (column-major)
    const rad = (35 * Math.PI) / 180
    const rotated = [
      Math.cos(rad),
      0,
      -Math.sin(rad),
      0,
      0,
      1,
      0,
      0,
      Math.sin(rad),
      0,
      Math.cos(rad),
      0,
      0,
      0,
      0,
      1,
    ]
    const yawPose = extractHeadPoseFromMatrix(rotated)
    expect(yawPose?.yawDegrees).toBeGreaterThan(25)
    expect(classifyHeadDirection(yawPose, cfg)).toBe("right")

    const upFace = buildSyntheticFaceLandmarks({ noseY: 0.32 })
    const upPose = extractHeadPoseFromLandmarks(upFace)
    expect(classifyHeadDirection(upPose, cfg)).toBe("up")
  })

  test("handles gaze estimation and unavailable eyes gracefully", () => {
    const cfg = getDefaultMediaPipeConfig()
    const noIrisFace = buildSyntheticFaceLandmarks({ includeIris: false })
    const unavailable = estimateApproximateGaze(
      noIrisFace,
      undefined,
      null,
      cfg,
    )
    expect(unavailable.available).toBe(false)

    const extremeBlendshapes = {
      headIndex: 0,
      headName: "default",
      categories: [
        {
          categoryName: "eyeLookOutLeft",
          score: 0.8,
          index: 0,
          displayName: "",
        },
        {
          categoryName: "eyeLookInRight",
          score: 0.75,
          index: 1,
          displayName: "",
        },
      ],
    }
    const offScreen = estimateApproximateGaze(
      noIrisFace,
      extremeBlendshapes,
      { yawDegrees: 0, pitchDegrees: 0, rollDegrees: 0 },
      cfg,
    )
    expect(offScreen.available).toBe(true)
    expect(offScreen.offScreenLikely).toBe(true)

    const forwardBlendshapes = {
      headIndex: 0,
      headName: "default",
      categories: [
        {
          categoryName: "eyeLookOutLeft",
          score: 0.02,
          index: 0,
          displayName: "",
        },
        {
          categoryName: "eyeLookInRight",
          score: 0.02,
          index: 1,
          displayName: "",
        },
      ],
    }
    let state = createInitialEvaluationState()
    // 1st off-screen frame starts timing; 2-frame hysteresis suppresses transient single-frame flicker
    const offFrame1 = evaluateFaceFrame(
      {
        faceLandmarks: [noIrisFace],
        faceBlendshapes: [extremeBlendshapes],
      },
      state,
      10000,
      cfg,
    )
    state = offFrame1.nextState
    expect(offFrame1.events.map((e) => e.signal_type)).not.toContain(
      "POSSIBLE_OFF_SCREEN_GAZE",
    )
    const offFrame2 = evaluateFaceFrame(
      {
        faceLandmarks: [noIrisFace],
        faceBlendshapes: [extremeBlendshapes],
      },
      state,
      10500,
      cfg,
    )
    state = offFrame2.nextState
    expect(offFrame2.events.map((e) => e.signal_type)).toContain(
      "POSSIBLE_OFF_SCREEN_GAZE",
    )

    // Recovery requires 2 consecutive forward gaze frames
    const backFrame1 = evaluateFaceFrame(
      {
        faceLandmarks: [noIrisFace],
        faceBlendshapes: [forwardBlendshapes],
      },
      state,
      11000,
      cfg,
    )
    state = backFrame1.nextState
    expect(backFrame1.events.map((e) => e.signal_type)).not.toContain(
      "GAZE_FORWARD",
    )
    const backFrame2 = evaluateFaceFrame(
      {
        faceLandmarks: [noIrisFace],
        faceBlendshapes: [forwardBlendshapes],
      },
      state,
      11500,
      cfg,
    )
    expect(backFrame2.events.map((e) => e.signal_type)).toContain(
      "GAZE_FORWARD",
    )
  })

  test("computes high confidence for real FaceLandmarker WASM landmarks with visibility=0 and flags clipped faces", () => {
    const cfg = getDefaultMediaPipeConfig()
    const realWasmLandmarks = buildSyntheticFaceLandmarks().map((lm) => ({
      x: lm.x,
      y: lm.y,
      z: lm.z,
      visibility: 0,
    }))

    const state = createInitialEvaluationState()
    const okRes = evaluateFaceFrame(
      { faceLandmarks: [realWasmLandmarks] },
      state,
      10000,
      cfg,
    )
    expect(okRes.nextState.lastPresenceKind).toBe("SINGLE")
    expect(okRes.nextState.confidence).toBeGreaterThanOrEqual(0.85)
    expect(okRes.events.map((e) => e.signal_type)).toContain("FACE_PRESENT")
    expect(okRes.events.map((e) => e.signal_type)).not.toContain(
      "LOW_DETECTION_CONFIDENCE",
    )

    // Tiny / severely clipped landmarks (visibility=0, presence=undefined) flag low confidence
    const tinyClipped = realWasmLandmarks.map((lm, idx) =>
      idx === 33 || idx === 263 || idx === 10 || idx === 152 || idx === 1
        ? { ...lm, x: 0.99, y: 1.08 }
        : lm,
    )
    const clippedRes = evaluateFaceFrame(
      { faceLandmarks: [tinyClipped] },
      createInitialEvaluationState(),
      11000,
      cfg,
    )
    expect(clippedRes.nextState.lastPresenceKind).toBe("LOW_CONFIDENCE")
    expect(clippedRes.events.map((e) => e.signal_type)).toContain(
      "LOW_DETECTION_CONFIDENCE",
    )
  })

  test("merges server config thresholds and cleans up monitor resources on dispose", () => {
    const base = getDefaultMediaPipeConfig()
    const merged = mergeServerMonitoringConfig(base, {
      processing_fps: 3,
      confidence_threshold: 0.65,
      head_yaw_threshold_degrees: 28,
      head_down_threshold_seconds: 8,
      eye_closure_threshold_seconds: 4.5,
    })
    expect(merged.processingFps).toBe(3)
    expect(merged.minFaceDetectionConfidence).toBe(0.65)
    expect(merged.headYawThresholdDegrees).toBe(28)
    expect(merged.headDownThresholdSeconds).toBe(8)
    expect(merged.prolongedEyeClosureMs).toBe(4500)

    const monitor = new MediaPipeFaceMonitor(merged)
    monitor.pause()
    monitor.resume()
    monitor.dispose()
    expect(monitor.getActiveFps()).toBe(3)
  })

  test("detects client capabilities across supported, constrained, unknown, unsupported, and init_failed states", () => {
    const cfg = getDefaultMediaPipeConfig()

    // 1. Standard supported device (8 cores, 8GB RAM, WASM + MediaDevices available)
    const standard = detectClientCapabilities(cfg, {
      hasWindow: true,
      hasMediaDevices: true,
      hasGetUserMedia: true,
      hasWebAssembly: true,
      hardwareConcurrency: 8,
      deviceMemory: 8,
      cameraPermissionState: "granted",
    })
    expect(standard.browserApi).toBe("supported")
    expect(standard.cameraApi).toBe("supported")
    expect(standard.cameraPermission).toBe("supported")
    expect(standard.wasm).toBe("supported")
    expect(standard.hardwareConcurrencyStatus).toBe("supported")
    expect(standard.deviceMemoryStatus).toBe("supported")
    expect(standard.inferenceExecution).toBe("supported")
    expect(standard.performanceTier).toBe("standard")
    expect(standard.canRunCvInference).toBe(true)
    expect(standard.recommendedFps).toBe(cfg.processingFps)

    // 2. Unknown hardwareConcurrency & deviceMemory (e.g. Safari/Firefox) -> still runs safely
    const unknownHw = detectClientCapabilities(cfg, {
      hasWindow: true,
      hasMediaDevices: true,
      hasGetUserMedia: true,
      hasWebAssembly: true,
      hardwareConcurrency: null,
      deviceMemory: null,
    })
    expect(unknownHw.hardwareConcurrencyStatus).toBe("unknown")
    expect(unknownHw.deviceMemoryStatus).toBe("unknown")
    expect(unknownHw.cameraPermission).toBe("unknown")
    expect(unknownHw.canRunCvInference).toBe(true)
    expect(unknownHw.performanceTier).toBe("standard")

    // 3. Constrained weak device (2 cores or 2GB RAM) -> throttles initial FPS down toward minFps
    const constrained = detectClientCapabilities(cfg, {
      hasWindow: true,
      hasMediaDevices: true,
      hasGetUserMedia: true,
      hasWebAssembly: true,
      hardwareConcurrency: 2,
      deviceMemory: 2,
    })
    expect(constrained.performanceTier).toBe("constrained")
    expect(constrained.canRunCvInference).toBe(true)
    expect(constrained.recommendedFps).toBeLessThan(cfg.processingFps)
    expect(constrained.recommendedFps).toBeGreaterThanOrEqual(cfg.minFps)

    // 4. Unsupported WebAssembly or denied camera permission -> graceful fallback (recommendedFps = 0)
    const noWasm = detectClientCapabilities(cfg, {
      hasWindow: true,
      hasMediaDevices: true,
      hasGetUserMedia: true,
      hasWebAssembly: false,
    })
    expect(noWasm.wasm).toBe("unsupported")
    expect(noWasm.canRunCvInference).toBe(false)
    expect(noWasm.performanceTier).toBe("unsupported")
    expect(noWasm.recommendedFps).toBe(0)

    // 5. Model or camera initialization failed -> init_failed status
    const initFailed = detectClientCapabilities(cfg, {
      hasWindow: true,
      hasMediaDevices: true,
      hasGetUserMedia: true,
      hasWebAssembly: true,
      modelInitFailed: true,
      failureReason: "model_404",
    })
    expect(initFailed.modelLoading).toBe("init_failed")
    expect(initFailed.inferenceExecution).toBe("init_failed")
    expect(initFailed.canRunCvInference).toBe(false)
    expect(initFailed.fallbackReason).toBe("model_404")
  })

  test("never fabricates gaze off-screen from head pose alone when eye data is unavailable", () => {
    const cfg = getDefaultMediaPipeConfig()
    const noIrisFace = buildSyntheticFaceLandmarks({
      includeIris: false,
      noseX: 0.65,
    })

    // Non-gaze blendshape only (e.g. mouthSmile) + strong head yaw must still report gaze unavailable
    const nonGazeBlendshapes = {
      headIndex: 0,
      headName: "default",
      categories: [
        {
          categoryName: "mouthSmileLeft",
          score: 0.7,
          index: 0,
          displayName: "",
        },
      ],
    }
    const gaze = estimateApproximateGaze(
      noIrisFace,
      nonGazeBlendshapes,
      { yawDegrees: 38, pitchDegrees: 25, rollDegrees: 0 },
      cfg,
    )
    expect(gaze.available).toBe(false)
    expect(gaze.offScreenLikely).toBe(false)

    // Frame evaluation emits HEAD_AWAY / HEAD_DIRECTION_CHANGED, never POSSIBLE_OFF_SCREEN_GAZE
    const res = evaluateFaceFrame(
      { faceLandmarks: [noIrisFace], faceBlendshapes: [nonGazeBlendshapes] },
      createInitialEvaluationState(),
      10000,
      cfg,
    )
    const types = res.events.map((e) => e.signal_type)
    expect(types).toContain("HEAD_DIRECTION_CHANGED")
    expect(types).toContain("HEAD_AWAY")
    expect(types).not.toContain("POSSIBLE_OFF_SCREEN_GAZE")
  })

  test("distinguishes brief eye closure from prolonged eye closure and missing eye data", () => {
    const cfg = getDefaultMediaPipeConfig()
    const face = buildSyntheticFaceLandmarks({ includeIris: false })

    // Missing eye data -> available=false
    const missingEye = evaluateEyeState(face, undefined, cfg)
    expect(missingEye.available).toBe(false)
    expect(missingEye.eyesClosed).toBe(false)

    const closedBlendshapes = {
      headIndex: 0,
      headName: "default",
      categories: [
        {
          categoryName: "eyeBlinkLeft",
          score: 0.85,
          index: 0,
          displayName: "",
        },
        {
          categoryName: "eyeBlinkRight",
          score: 0.88,
          index: 1,
          displayName: "",
        },
      ],
    }
    const openBlendshapes = {
      headIndex: 0,
      headName: "default",
      categories: [
        {
          categoryName: "eyeBlinkLeft",
          score: 0.05,
          index: 0,
          displayName: "",
        },
        {
          categoryName: "eyeBlinkRight",
          score: 0.04,
          index: 1,
          displayName: "",
        },
      ],
    }

    // 1. Brief blink (500ms < 3000ms) emits EYES_CLOSED, never PROLONGED_EYE_CLOSURE
    let state = createInitialEvaluationState()
    const f1 = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [closedBlendshapes] },
      state,
      10000,
      cfg,
    )
    state = f1.nextState
    expect(f1.events.map((e) => e.signal_type)).toContain("EYES_CLOSED")
    expect(f1.events.map((e) => e.signal_type)).not.toContain(
      "PROLONGED_EYE_CLOSURE",
    )

    const f2 = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [closedBlendshapes] },
      state,
      10500,
      cfg,
    )
    state = f2.nextState
    expect(f2.events.map((e) => e.signal_type)).not.toContain(
      "PROLONGED_EYE_CLOSURE",
    )

    // Re-open eyes resets timer
    state = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [openBlendshapes] },
      state,
      11000,
      cfg,
    ).nextState
    expect(state.eyesClosedStartedAtMs).toBeNull()

    // 2. Sustained closure (>= 3000ms) emits PROLONGED_EYE_CLOSURE
    state = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [closedBlendshapes] },
      state,
      20000,
      cfg,
    ).nextState
    const fProlonged = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [closedBlendshapes] },
      state,
      23200,
      cfg,
    )
    expect(fProlonged.events.map((e) => e.signal_type)).toContain(
      "PROLONGED_EYE_CLOSURE",
    )
  })

  test("emits repeated NO_FACE_DETECTED heartbeat after 2000ms so sustained absence reaches threshold cleanly", () => {
    const cfg = getDefaultMediaPipeConfig()
    let state = createInitialEvaluationState()
    state.lastPresenceKind = "SINGLE"

    const first = evaluateFaceFrame({ faceLandmarks: [] }, state, 10000, cfg)
    state = first.nextState
    expect(first.events.map((e) => e.signal_type)).toEqual(["NO_FACE_DETECTED"])

    // Before 2000ms elapsed -> does not spam duplicates
    const mid = evaluateFaceFrame({ faceLandmarks: [] }, state, 11000, cfg)
    state = mid.nextState
    expect(mid.events).toEqual([])

    // At >= 2000ms elapsed -> emits repeat NO_FACE_DETECTED heartbeat
    const repeat = evaluateFaceFrame({ faceLandmarks: [] }, state, 12100, cfg)
    expect(repeat.events.map((e) => e.signal_type)).toEqual([
      "NO_FACE_DETECTED",
    ])
  })

  test("resolveReachableAssetUrl uses primary when reachable and falls back cleanly on 404 or HTML fallback", async () => {
    const origFetch = globalThis.fetch
    try {
      // 1. Primary 200 non-HTML -> returns primary immediately
      globalThis.fetch = (async () =>
        new Response(null, {
          status: 200,
          headers: { "content-type": "application/octet-stream" },
        })) as typeof fetch
      await expect(
        resolveReachableAssetUrl(
          "/models/face_landmarker.task",
          "https://cdn.example/model.task",
        ),
      ).resolves.toBe("/models/face_landmarker.task")

      // 2. Primary 404 -> falls back to secondary URL
      globalThis.fetch = (async (input) => {
        const url = String(input)
        if (url.startsWith("/mediapipe/wasm")) {
          return new Response(null, { status: 404 })
        }
        return new Response(null, {
          status: 200,
          headers: { "content-type": "application/javascript" },
        })
      }) as typeof fetch
      await expect(
        resolveReachableAssetUrl(
          "/mediapipe/wasm",
          "https://cdn.example/wasm",
          "/vision_wasm_internal.js",
        ),
      ).resolves.toBe("https://cdn.example/wasm")

      // 3. Primary SPA HTML 200 -> rejected and falls back cleanly
      globalThis.fetch = (async (input) => {
        const url = String(input)
        if (url.startsWith("/models/")) {
          return new Response(null, {
            status: 200,
            headers: { "content-type": "text/html; charset=utf-8" },
          })
        }
        return new Response(null, {
          status: 200,
          headers: { "content-type": "application/octet-stream" },
        })
      }) as typeof fetch
      await expect(
        resolveReachableAssetUrl(
          "/models/face_landmarker.task",
          "https://cdn.example/model.task",
        ),
      ).resolves.toBe("https://cdn.example/model.task")

      // 4. Both fail -> throws explicit diagnostic error
      globalThis.fetch = (async () =>
        new Response(null, { status: 404 })) as typeof fetch
      await expect(
        resolveReachableAssetUrl(
          "/models/face_landmarker.task",
          "https://cdn.example/model.task",
        ),
      ).rejects.toThrow(/MediaPipe asset unavailable/)
    } finally {
      globalThis.fetch = origFetch
    }
  })

  test("H1 test-first: rotation matrix Rx/Ry/Rz, translation, degenerate matrix, and roll sign alignment", () => {
    const buildColumnMajorMatrix = (
      yawDeg: number,
      pitchDeg: number,
      rollDeg: number,
      tx = 0,
      ty = 0,
      tz = 0,
    ): number[] => {
      const toRad = Math.PI / 180
      const y = yawDeg * toRad
      const p = pitchDeg * toRad
      const r = rollDeg * toRad
      const cy = Math.cos(y)
      const sy = Math.sin(y)
      const cp = Math.cos(p)
      const sp = Math.sin(p)
      const cr = Math.cos(r)
      const sr = Math.sin(r)
      // R = Rz(r) * Ry(y) * Rx(p)
      const r00 = cr * cy
      const r01 = cr * sy * sp - sr * cp
      const r02 = cr * sy * cp + sr * sp
      const r10 = sr * cy
      const r11 = sr * sy * sp + cr * cp
      const r12 = sr * sy * cp - cr * sp
      const r20 = -sy
      const r21 = cy * sp
      const r22 = cy * cp
      return [
        r00,
        r10,
        r20,
        0,
        r01,
        r11,
        r21,
        0,
        r02,
        r12,
        r22,
        0,
        tx,
        ty,
        tz,
        1,
      ]
    }

    const cfg = getDefaultMediaPipeConfig()

    // 1. Pitch +28 deg (down) & -28 deg (up), unaffected by translation
    const downPose = extractHeadPoseFromMatrix(
      buildColumnMajorMatrix(0, 28, 0, 12.5, -4.2, -55),
    )
    expect(downPose).not.toBeNull()
    expect(downPose?.pitchDegrees).toBeCloseTo(28, 1)
    expect(classifyHeadDirection(downPose, cfg)).toBe("down")

    const upPose = extractHeadPoseFromMatrix(
      buildColumnMajorMatrix(0, -28, 0, -3.1, 8.0, -40),
    )
    expect(upPose?.pitchDegrees).toBeCloseTo(-28, 1)
    expect(classifyHeadDirection(upPose, cfg)).toBe("up")

    // 2. Yaw +32 deg (right) & -32 deg (left)
    const rightPose = extractHeadPoseFromMatrix(
      buildColumnMajorMatrix(32, 0, 0),
    )
    expect(rightPose?.yawDegrees).toBeCloseTo(32, 1)
    expect(classifyHeadDirection(rightPose, cfg)).toBe("right")

    const leftPose = extractHeadPoseFromMatrix(
      buildColumnMajorMatrix(-32, 0, 0),
    )
    expect(leftPose?.yawDegrees).toBeCloseTo(-32, 1)
    expect(classifyHeadDirection(leftPose, cfg)).toBe("left")

    // 3. Roll sign alignment: Rz(+20deg) rotates rightEye higher (-Y in image coords)
    const rollMatrixPose = extractHeadPoseFromMatrix(
      buildColumnMajorMatrix(0, 0, 20),
    )
    expect(rollMatrixPose?.rollDegrees).toBeCloseTo(20, 1)

    const lm = buildSyntheticFaceLandmarks()
    const ang = (20 * Math.PI) / 180
    // In screen image coords (+X right, +Y down), CCW +20 deg shifts right (+x) upward (-y)
    const rotScreen = (px: number, py: number) => {
      const dx = px - 0.5
      const dy = py - 0.5
      return {
        x: 0.5 + dx * Math.cos(ang) + dy * Math.sin(ang),
        y: 0.5 - dx * Math.sin(ang) + dy * Math.cos(ang),
      }
    }
    const le = rotScreen(0.4, 0.45)
    const re = rotScreen(0.6, 0.45)
    const tp = rotScreen(0.5, 0.3)
    const ch = rotScreen(0.5, 0.7)
    const ns = rotScreen(0.5, 0.5)
    lm[33] = { ...lm[33], ...le }
    lm[263] = { ...lm[263], ...re }
    lm[10] = { ...lm[10], ...tp }
    lm[152] = { ...lm[152], ...ch }
    lm[1] = { ...lm[1], ...ns }
    const rollLandmarkPose = extractHeadPoseFromLandmarks(lm)
    expect(rollLandmarkPose).not.toBeNull()
    expect(Math.sign(rollLandmarkPose?.rollDegrees ?? 0)).toBe(
      Math.sign(rollMatrixPose?.rollDegrees ?? 0),
    )
    expect(rollLandmarkPose?.rollDegrees ?? 0).toBeCloseTo(20, 0)

    // 4. Degenerate / reflection / NaN / short matrices must return null
    expect(
      extractHeadPoseFromMatrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]),
    ).toBeNull()
    const reflectMatrix = buildColumnMajorMatrix(0, 0, 0)
    reflectMatrix[0] = -1 // det = -1 reflection
    expect(extractHeadPoseFromMatrix(reflectMatrix)).toBeNull()
    const nonOrtho = buildColumnMajorMatrix(0, 0, 0)
    nonOrtho[4] = 2.5
    expect(extractHeadPoseFromMatrix(nonOrtho)).toBeNull()
    const nanMat = buildColumnMajorMatrix(0, 0, 0)
    nanMat[6] = Number.NaN
    expect(extractHeadPoseFromMatrix(nanMat)).toBeNull()
  })

  test("evaluates 6-point Euclidean EAR fallback when blendshapes absent (2 FPS non-PERCLOS disclaimer)", () => {
    const cfg = getDefaultMediaPipeConfig()
    const lmOpen = buildSyntheticFaceLandmarks()
    // Left eye open: [33..133] width=0.06, [160,144] & [158,153] vertical=0.025 -> EAR ~0.41
    lmOpen[33] = { x: 0.4, y: 0.45, z: 0 }
    lmOpen[133] = { x: 0.46, y: 0.45, z: 0 }
    lmOpen[160] = { x: 0.42, y: 0.4375, z: 0 }
    lmOpen[144] = { x: 0.42, y: 0.4625, z: 0 }
    lmOpen[158] = { x: 0.44, y: 0.4375, z: 0 }
    lmOpen[153] = { x: 0.44, y: 0.4625, z: 0 }
    // Right eye open
    lmOpen[362] = { x: 0.54, y: 0.45, z: 0 }
    lmOpen[263] = { x: 0.6, y: 0.45, z: 0 }
    lmOpen[385] = { x: 0.56, y: 0.4375, z: 0 }
    lmOpen[380] = { x: 0.56, y: 0.4625, z: 0 }
    lmOpen[387] = { x: 0.58, y: 0.4375, z: 0 }
    lmOpen[373] = { x: 0.58, y: 0.4625, z: 0 }

    const openEst = evaluateEyeState(lmOpen, undefined, cfg)
    expect(openEst.available).toBe(true)
    expect(openEst.eyesClosed).toBe(false)
    expect(openEst.confidenceBasis).toBe("landmark_geometry_proxy")
    expect(openEst.earValue ?? 0).toBeGreaterThan(0.2)

    const lmClosed = lmOpen.map((p) => ({ ...p }))
    lmClosed[160] = { x: 0.42, y: 0.449, z: 0 }
    lmClosed[144] = { x: 0.42, y: 0.451, z: 0 }
    lmClosed[158] = { x: 0.44, y: 0.449, z: 0 }
    lmClosed[153] = { x: 0.44, y: 0.451, z: 0 }
    lmClosed[385] = { x: 0.56, y: 0.449, z: 0 }
    lmClosed[380] = { x: 0.56, y: 0.451, z: 0 }
    lmClosed[387] = { x: 0.58, y: 0.449, z: 0 }
    lmClosed[373] = { x: 0.58, y: 0.451, z: 0 }

    const closedEst = evaluateEyeState(lmClosed, undefined, cfg)
    expect(closedEst.available).toBe(true)
    expect(closedEst.eyesClosed).toBe(true)
    expect(closedEst.earValue ?? 1).toBeLessThanOrEqual(0.14)
    expect(closedEst.confidenceBasis).toBe("landmark_geometry_proxy")
  })

  test("classifyFrameVisualQuality prioritizes 5 levels and requires baseline before SUSPECTED_LENS_OCCLUSION", () => {
    const cfg = getDefaultMediaPipeConfig()

    // 1. Inactive camera device -> NOT_EVALUATED
    const inactive = classifyFrameVisualQuality(
      {
        cameraDeviceState: "CAMERA_UNAVAILABLE",
        lumaMean: 120,
        lumaStd: 35,
        edgeEnergy: 18,
      },
      cfg,
    )
    expect(inactive.image_quality_state).toBe("NOT_EVALUATED")
    expect(inactive.lens_occlusion_state).toBe("NOT_EVALUATED")

    // 2. Dark flat frame from frame 0 (baselineFramesCount = 0) -> CAMERA_IMAGE_UNUSABLE + NONE (NOT occlusion!)
    const darkFromStart = classifyFrameVisualQuality(
      {
        cameraDeviceState: "CAMERA_ACTIVE",
        lumaMean: 5,
        lumaStd: 1.5,
        edgeEnergy: 0.4,
        baselineFramesCount: 0,
        baselineEdgeEnergy: null,
      },
      cfg,
    )
    expect(darkFromStart.image_quality_state).toBe("CAMERA_IMAGE_UNUSABLE")
    expect(darkFromStart.lens_occlusion_state).toBe("NONE")
    expect(darkFromStart.is_heuristic_only).toBe(false)

    // 3. Sudden >=80% edge drop after >=6 baseline usable frames -> SUSPECTED_LENS_OCCLUSION (heuristic only)
    const occluded = classifyFrameVisualQuality(
      {
        cameraDeviceState: "CAMERA_ACTIVE",
        lumaMean: 6,
        lumaStd: 2.0,
        edgeEnergy: 1.0,
        baselineFramesCount: 6,
        baselineEdgeEnergy: 20.0,
      },
      cfg,
    )
    expect(occluded.image_quality_state).toBe("CAMERA_IMAGE_UNUSABLE")
    expect(occluded.lens_occlusion_state).toBe("SUSPECTED_LENS_OCCLUSION")
    expect(occluded.is_heuristic_only).toBe(true)

    // 4. Low light / low contrast without flat failure -> LOW_VISIBILITY
    const lowVis = classifyFrameVisualQuality(
      {
        cameraDeviceState: "CAMERA_ACTIVE",
        lumaMean: 32,
        lumaStd: 18,
        edgeEnergy: 10,
      },
      cfg,
    )
    expect(lowVis.image_quality_state).toBe("LOW_VISIBILITY")
    expect(lowVis.lens_occlusion_state).toBe("NONE")

    // 5. Healthy bright crisp frame -> USABLE
    const usable = classifyFrameVisualQuality(
      {
        cameraDeviceState: "CAMERA_ACTIVE",
        lumaMean: 120,
        lumaStd: 38,
        edgeEnergy: 18,
      },
      cfg,
    )
    expect(usable.image_quality_state).toBe("USABLE")
  })

  test("LOW_VISIBILITY suppresses optical learner target events and emits LOW_VISIBILITY state only", () => {
    const cfg = getDefaultMediaPipeConfig()
    const state = createInitialEvaluationState()
    const lowVisResult = classifyFrameVisualQuality(
      {
        cameraDeviceState: "CAMERA_ACTIVE",
        lumaMean: 30,
        lumaStd: 16,
        edgeEnergy: 8,
      },
      cfg,
    )
    const evalOut = evaluateFaceFrame(
      { faceLandmarks: [] },
      state,
      15000,
      cfg,
      lowVisResult,
    )
    const types = evalOut.events.map((e) => e.signal_type)
    expect(types).toContain("LOW_VISIBILITY")
    expect(types).not.toContain("NO_FACE_DETECTED")
    expect(types).not.toContain("CAMERA_OCCLUDED")
    expect(evalOut.events[0]?.signal_metadata?.image_quality_state).toBe(
      "LOW_VISIBILITY",
    )
    expect(evalOut.events[0]?.signal_metadata?.face_detection_state).toBe(
      "NO_FACE",
    )
  })

  test("evaluateFacialExpression classifies neutral, talking_or_whispering, anxious_tense, and smiling_distracted", () => {
    const mkCats = (scores: Record<string, number>) => ({
      headIndex: 0,
      headName: "default",
      categories: Object.entries(scores).map(
        ([categoryName, score], index) => ({
          categoryName,
          score,
          index,
          displayName: "",
        }),
      ),
    })

    const neutral = evaluateFacialExpression(
      mkCats({ jawOpen: 0.05, browInnerUp: 0.1, mouthSmileLeft: 0.1 }),
      "forward",
      false,
    )
    expect(neutral.available).toBe(true)
    expect(neutral.label).toBe("neutral_focused")
    expect(neutral.mouthMoving).toBe(false)

    const talking = evaluateFacialExpression(
      mkCats({ jawOpen: 0.35 }),
      "forward",
      false,
    )
    expect(talking.label).toBe("talking_or_whispering")
    expect(talking.mouthMoving).toBe(true)

    const anxious = evaluateFacialExpression(
      mkCats({ browInnerUp: 0.5, eyeWideLeft: 0.4, eyeWideRight: 0.4 }),
      "forward",
      false,
    )
    expect(anxious.label).toBe("anxious_tense")

    const smilingAway = evaluateFacialExpression(
      mkCats({ mouthSmileLeft: 0.65, mouthSmileRight: 0.65 }),
      "right",
      true,
    )
    expect(smilingAway.label).toBe("smiling_distracted")
  })

  test("evaluateFaceFrame emits MOUTH_ACTIVITY_DETECTED, FACIAL_EXPRESSION_DETECTED, and repeated_side_glances", () => {
    const cfg = getDefaultMediaPipeConfig()
    let state = createInitialEvaluationState()
    const face = buildSyntheticFaceLandmarks({ includeIris: false })

    const mkBlend = (scores: Record<string, number>) => ({
      headIndex: 0,
      headName: "default",
      categories: Object.entries(scores).map(
        ([categoryName, score], index) => ({
          categoryName,
          score,
          index,
          displayName: "",
        }),
      ),
    })

    // 1. Sustained talking/mouth activity >= 2500ms -> MOUTH_ACTIVITY_DETECTED
    state = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [mkBlend({ jawOpen: 0.4 })] },
      state,
      10000,
      cfg,
    ).nextState
    const mouthOut = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [mkBlend({ jawOpen: 0.4 })] },
      state,
      12800,
      cfg,
    )
    expect(mouthOut.events.map((e) => e.signal_type)).toContain(
      "MOUTH_ACTIVITY_DETECTED",
    )

    // 2. Sustained anxious expression >= 3000ms -> FACIAL_EXPRESSION_DETECTED
    let exprState = createInitialEvaluationState()
    const anxiousBlend = mkBlend({
      browInnerUp: 0.55,
      eyeWideLeft: 0.45,
      eyeWideRight: 0.45,
    })
    exprState = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [anxiousBlend] },
      exprState,
      20000,
      cfg,
    ).nextState
    const exprOut = evaluateFaceFrame(
      { faceLandmarks: [face], faceBlendshapes: [anxiousBlend] },
      exprState,
      23500,
      cfg,
    )
    const exprEvt = exprOut.events.find(
      (e) => e.signal_type === "FACIAL_EXPRESSION_DETECTED",
    )
    expect(exprEvt).toBeDefined()
    expect(exprEvt?.signal_value).toBe("anxious_tense")

    // 3. Repeated side glances (3 off-screen episodes within 15s) -> repeated_side_glances
    let gazeState = createInitialEvaluationState()
    const offEye = mkBlend({ eyeLookOutLeft: 0.75, eyeLookInRight: 0.7 })
    const centerEye = mkBlend({ eyeLookOutLeft: 0.02, eyeLookInRight: 0.02 })
    let sawRepeated = false
    for (let i = 0; i < 3; i += 1) {
      const tBase = 30000 + i * 3000
      gazeState = evaluateFaceFrame(
        { faceLandmarks: [face], faceBlendshapes: [offEye] },
        gazeState,
        tBase,
        cfg,
      ).nextState
      const confirm = evaluateFaceFrame(
        { faceLandmarks: [face], faceBlendshapes: [offEye] },
        gazeState,
        tBase + 500,
        cfg,
      )
      gazeState = confirm.nextState
      if (
        confirm.events.some(
          (e) =>
            e.signal_type === "POSSIBLE_OFF_SCREEN_GAZE" &&
            e.signal_value === "repeated_side_glances",
        )
      ) {
        sawRepeated = true
      }
      gazeState = evaluateFaceFrame(
        { faceLandmarks: [face], faceBlendshapes: [centerEye] },
        gazeState,
        tBase + 1000,
        cfg,
      ).nextState
      gazeState = evaluateFaceFrame(
        { faceLandmarks: [face], faceBlendshapes: [centerEye] },
        gazeState,
        tBase + 1500,
        cfg,
      ).nextState
    }
    expect(sawRepeated).toBe(true)
  })
})

test.describe("WebRTC Proctoring Shared Utility Unit Tests", () => {
  test("enqueueKeyedAsyncOp serializes operations per key and cleans up map", async () => {
    const queueMap = new Map<string, Promise<void>>()
    const order: string[] = []

    const p1 = enqueueKeyedAsyncOp(queueMap, "watcher-1", async () => {
      order.push("start-1")
      await new Promise((r) => setTimeout(r, 30))
      order.push("end-1")
    })
    const p2 = enqueueKeyedAsyncOp(queueMap, "watcher-1", async () => {
      order.push("start-2")
      await new Promise((r) => setTimeout(r, 5))
      order.push("end-2")
    })
    const pOther = enqueueKeyedAsyncOp(queueMap, "watcher-2", async () => {
      order.push("other")
    })

    await Promise.all([p1, p2, pOther])
    expect(order.indexOf("start-1")).toBeLessThan(order.indexOf("end-1"))
    expect(order.indexOf("end-1")).toBeLessThan(order.indexOf("start-2"))
    expect(order.indexOf("start-2")).toBeLessThan(order.indexOf("end-2"))
    expect(order).toContain("other")
    expect(queueMap.size).toBe(0)
  })

  test("enqueueKeyedAsyncOp recovers cleanly when an earlier op rejects", async () => {
    const queueMap = new Map<string, Promise<void>>()
    const ran: string[] = []

    const p1 = enqueueKeyedAsyncOp(queueMap, "k", async () => {
      ran.push("fail")
      throw new Error("boom")
    })
    const p2 = enqueueKeyedAsyncOp(queueMap, "k", async () => {
      ran.push("after")
    })

    await Promise.all([p1, p2])
    expect(ran).toEqual(["fail", "after"])
    expect(queueMap.size).toBe(0)
  })

  test("iceServersHaveTurn detects turn:/turns: entries across string and array forms", () => {
    expect(iceServersHaveTurn(null)).toBe(false)
    expect(iceServersHaveTurn([])).toBe(false)
    expect(iceServersHaveTurn([{ urls: "stun:stun.l.google.com:19302" }])).toBe(
      false,
    )
    expect(
      iceServersHaveTurn([
        {
          urls: ["stun:stun.l.google.com:19302", "TURN:relay.example.com:3478"],
        },
      ]),
    ).toBe(true)
    expect(iceServersHaveTurn([{ urls: "turns:relay.example.com:5349" }])).toBe(
      true,
    )
  })
})
