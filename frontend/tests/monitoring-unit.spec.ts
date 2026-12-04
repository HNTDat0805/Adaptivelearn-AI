import { expect, test } from "@playwright/test"
import {
  getDefaultMediaPipeConfig,
  mergeServerMonitoringConfig,
} from "../src/lib/monitoring/config"
import {
  classifyHeadDirection,
  createInitialEvaluationState,
  detectClientCapabilities,
  estimateApproximateGaze,
  evaluateEyeState,
  evaluateFaceFrame,
  extractHeadPoseFromLandmarks,
  extractHeadPoseFromMatrix,
  MediaPipeFaceMonitor,
  resolveReachableAssetUrl,
} from "../src/lib/monitoring/mediapipeEngine"

function buildSyntheticFaceLandmarks(overrides?: {
  noseX?: number
  noseY?: number
  visibility?: number
  includeIris?: boolean
  irisOffsetX?: number
}) {
  const total = overrides?.includeIris === false ? 468 : 478
  const landmarks = Array.from({ length: total }, () => ({
    x: 0.5,
    y: 0.5,
    z: 0,
    visibility: overrides?.visibility ?? 0.95,
    presence: overrides?.visibility ?? 0.95,
  }))
  // Eye corners & forehead/chin/nose reference points
  const vis = overrides?.visibility ?? 0.95
  landmarks[1] = {
    x: overrides?.noseX ?? 0.5,
    y: overrides?.noseY ?? 0.5,
    z: -0.05,
    visibility: vis,
    presence: vis,
  }
  landmarks[33] = { x: 0.4, y: 0.45, z: 0, visibility: vis, presence: vis }
  landmarks[133] = { x: 0.46, y: 0.45, z: 0, visibility: vis, presence: vis }
  landmarks[362] = { x: 0.54, y: 0.45, z: 0, visibility: vis, presence: vis }
  landmarks[263] = { x: 0.6, y: 0.45, z: 0, visibility: vis, presence: vis }
  landmarks[10] = { x: 0.5, y: 0.3, z: 0, visibility: vis, presence: vis }
  landmarks[152] = { x: 0.5, y: 0.7, z: 0, visibility: vis, presence: vis }

  if (total >= 478) {
    const offset = overrides?.irisOffsetX ?? 0
    landmarks[468] = {
      x: 0.43 + offset,
      y: 0.45,
      z: 0,
      visibility: 0.95,
      presence: 0.95,
    }
    landmarks[473] = {
      x: 0.57 + offset,
      y: 0.45,
      z: 0,
      visibility: 0.95,
      presence: 0.95,
    }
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

  test("detects multiple faces -> MULTIPLE_FACES_DETECTED", () => {
    const cfg = getDefaultMediaPipeConfig()
    const state = createInitialEvaluationState()
    const face = buildSyntheticFaceLandmarks()

    const { nextState, events } = evaluateFaceFrame(
      { faceLandmarks: [face, face] },
      state,
      10000,
      cfg,
    )
    expect(nextState.faceCount).toBe(2)
    expect(events.map((e) => e.signal_type)).toContain(
      "MULTIPLE_FACES_DETECTED",
    )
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
    const offFrame = evaluateFaceFrame(
      {
        faceLandmarks: [noIrisFace],
        faceBlendshapes: [extremeBlendshapes],
      },
      state,
      10000,
      cfg,
    )
    state = offFrame.nextState
    expect(offFrame.events.map((e) => e.signal_type)).toContain(
      "POSSIBLE_OFF_SCREEN_GAZE",
    )
    const backFrame = evaluateFaceFrame(
      {
        faceLandmarks: [noIrisFace],
        faceBlendshapes: [forwardBlendshapes],
      },
      state,
      11000,
      cfg,
    )
    expect(backFrame.events.map((e) => e.signal_type)).toContain("GAZE_FORWARD")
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
    })
    expect(merged.processingFps).toBe(3)
    expect(merged.minFaceDetectionConfidence).toBe(0.65)
    expect(merged.headYawThresholdDegrees).toBe(28)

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

  test("emits repeated NO_FACE_DETECTED heartbeat after 3000ms so sustained absence reaches threshold cleanly", () => {
    const cfg = getDefaultMediaPipeConfig()
    let state = createInitialEvaluationState()
    state.lastPresenceKind = "SINGLE"

    const first = evaluateFaceFrame({ faceLandmarks: [] }, state, 10000, cfg)
    state = first.nextState
    expect(first.events.map((e) => e.signal_type)).toEqual(["NO_FACE_DETECTED"])

    // Before 3000ms elapsed -> does not spam duplicates
    const mid = evaluateFaceFrame({ faceLandmarks: [] }, state, 12000, cfg)
    state = mid.nextState
    expect(mid.events).toEqual([])

    // At >= 3000ms elapsed -> emits repeat NO_FACE_DETECTED heartbeat
    const repeat = evaluateFaceFrame({ faceLandmarks: [] }, state, 13100, cfg)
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
})
