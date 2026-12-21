import { expect, test, type WebSocketRoute } from "@playwright/test"

const STUDENT_ID = "11111111-1111-4111-8111-111111111111"
const TEACHER_ID = "22222222-2222-4222-8222-222222222222"
const COURSE_ID = "33333333-3333-4333-8333-333333333333"
const CLASS_ID = "44444444-4444-4444-8444-444444444444"
const ASSESSMENT_ID = "55555555-5555-4555-8555-555555555555"
const ATTEMPT_ID = "66666666-6666-4666-8666-666666666666"
const SESSION_ID = "77777777-7777-4777-8777-777777777777"
const Q1_ID = "88888888-8888-4888-8888-888888888881"
const O1_ID = "99999999-9999-4999-8999-999999999991"

test.describe("Strict Exam Proctoring & Teacher Live Inspector", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("EXAM enforces mandatory camera gate, warns on strikes 1-2, and auto-submits on strike 3", async ({
    page,
  }) => {
    let _allowCamera = false
    let violationCount = 0
    let attemptStatus = "IN_PROGRESS"

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-student-jwt")
      Object.defineProperty(HTMLMediaElement.prototype, "srcObject", {
        configurable: true,
        get() {
          return (this as { __mockSrc?: unknown }).__mockSrc ?? null
        },
        set(val: unknown) {
          ;(this as { __mockSrc?: unknown }).__mockSrc = val
        },
      })
      HTMLMediaElement.prototype.play = async () => {}
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: {
          getUserMedia: async () => {
            if (!(window as unknown as { __allowCam?: boolean }).__allowCam) {
              const err = new Error("Permission denied")
              err.name = "NotAllowedError"
              throw err
            }
            const track = {
              kind: "video",
              readyState: "live",
              enabled: true,
              onended: null as null | (() => void),
              onmute: null as null | (() => void),
              stop() {
                this.readyState = "ended"
              },
            }
            return {
              active: true,
              getTracks: () => [track],
              getVideoTracks: () => [track],
            }
          },
        },
      })
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        json: {
          id: STUDENT_ID,
          email: "student@exam.test",
          full_name: "Nguyễn Văn Thi",
          roles: ["STUDENT"],
          permissions: ["profile:read", "assessment:read", "assessment:submit"],
          is_active: true,
          is_verified: true,
          created_at: "2026-10-01T00:00:00Z",
        },
      })
    })

    await page.route("**/api/v1/monitoring/config**", async (route) => {
      await route.fulfill({
        json: {
          scope_type: "GLOBAL",
          mediapipe_enabled: false,
          processing_fps: 2,
          face_absence_threshold_seconds: 5,
          off_screen_gaze_threshold_seconds: 6,
          head_yaw_threshold_degrees: 18,
          head_pitch_threshold_degrees: 20,
          confidence_threshold: 0.5,
          gemini_analysis_enabled: false,
          gemini_analysis_interval_seconds: 60,
          retention_days: 90,
        },
      })
    })

    await page.route("**/api/v1/monitoring/sessions", async (route) => {
      const body = route.request().postDataJSON() as { camera_state?: string }
      await route.fulfill({
        status: 201,
        json: {
          id: SESSION_ID,
          attempt_id: ATTEMPT_ID,
          student_id: STUDENT_ID,
          status: "ACTIVE",
          camera_state: body?.camera_state ?? "camera_stream_started",
          started_at: new Date().toISOString(),
          stopped_at: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      })
    })

    await page.route(
      `**/api/v1/monitoring/sessions/${SESSION_ID}/**`,
      async (route) => {
        await route.fulfill({ json: [] })
      },
    )

    await page.route(
      `**/api/v1/assessments/${ASSESSMENT_ID}`,
      async (route) => {
        await route.fulfill({
          json: {
            id: ASSESSMENT_ID,
            course_id: COURSE_ID,
            title: "Thi Cuối kỳ Python",
            assessment_type: "EXAM",
            status: "PUBLISHED",
            time_limit_minutes: 45,
            max_attempts: 1,
            passing_score_percentage: 50,
            require_camera: true,
            prevent_tab_switch: true,
            max_violations: 3,
          },
        })
      },
    )

    await page.route(`**/api/v1/attempts/${ATTEMPT_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: ATTEMPT_ID,
          assessment_id: ASSESSMENT_ID,
          student_id: STUDENT_ID,
          attempt_number: 1,
          status: attemptStatus,
          started_at: new Date().toISOString(),
          expires_at: new Date(Date.now() + 30 * 60_000).toISOString(),
          server_now: new Date().toISOString(),
          assessment_type: "EXAM",
          assessment_title: "Thi Cuối kỳ Python",
          require_camera: true,
          prevent_tab_switch: true,
          max_violations: 3,
          violation_count: violationCount,
          violation_events: [],
          questions: [
            {
              id: Q1_ID,
              question_text: "Câu 1: Python là ngôn ngữ gì?",
              question_type: "SINGLE_CHOICE",
              points: 10,
              options: [{ id: O1_ID, option_text: "Thông dịch", position: 1 }],
            },
          ],
        },
      })
    })

    await page.route(
      `**/api/v1/attempts/${ATTEMPT_ID}/violations`,
      async (route) => {
        violationCount += 1
        const autoSubmitted = violationCount >= 3
        if (autoSubmitted) attemptStatus = "GRADED"
        await route.fulfill({
          json: {
            attempt_id: ATTEMPT_ID,
            violation_count: violationCount,
            max_violations: 3,
            remaining_warnings: Math.max(0, 3 - violationCount),
            limit_reached: autoSubmitted,
            auto_submitted: autoSubmitted,
            attempt_status: autoSubmitted ? "GRADED" : "IN_PROGRESS",
            auto_submitted_reason: autoSubmitted
              ? "MAX_VIOLATIONS_EXCEEDED:TAB_SWITCH"
              : null,
            violation_events: [],
            result: autoSubmitted
              ? {
                  id: "res-1",
                  attempt_id: ATTEMPT_ID,
                  assessment_id: ASSESSMENT_ID,
                  student_id: STUDENT_ID,
                  total_score: 10,
                  max_score: 10,
                  percentage: 100,
                  passed: true,
                  correct_count: 1,
                  incorrect_count: 0,
                  graded_at: new Date().toISOString(),
                  violation_count: 3,
                  auto_submitted_reason: "MAX_VIOLATIONS_EXCEEDED:TAB_SWITCH",
                }
              : null,
          },
        })
      },
    )

    await page.route(
      `**/api/v1/attempts/${ATTEMPT_ID}/result`,
      async (route) => {
        await route.fulfill({
          json: {
            id: "res-1",
            attempt_id: ATTEMPT_ID,
            assessment_id: ASSESSMENT_ID,
            student_id: STUDENT_ID,
            total_score: 10,
            max_score: 10,
            percentage: 100,
            passed: true,
            correct_count: 1,
            incorrect_count: 0,
            graded_at: new Date().toISOString(),
            violation_count: 3,
            auto_submitted_reason: "MAX_VIOLATIONS_EXCEEDED:TAB_SWITCH",
          },
        })
      },
    )

    await page.goto(`/assessments/${ASSESSMENT_ID}/attempt/${ATTEMPT_ID}`)

    // 1. Questions are blocked behind mandatory camera gate when camera is denied
    await expect(page.getByTestId("mandatory-camera-gate")).toBeVisible()
    await expect(page.getByText("Câu 1: Python là ngôn ngữ gì?")).toHaveCount(0)

    // Allow camera & retry -> questions appear, Pause/Stop hidden
    _allowCamera = true
    await page.evaluate(() => {
      ;(window as unknown as { __allowCam?: boolean }).__allowCam = true
    })
    await page.getByRole("button", { name: /Mở camera để làm bài/i }).click()

    await expect(page.getByText("Câu 1: Python là ngôn ngữ gì?")).toBeVisible()
    await expect(page.getByTestId("exam-violation-counter")).toHaveText(/0\/3/)
    await expect(
      page.getByRole("button", { name: "Dừng", exact: true }),
    ).toHaveCount(0)

    // 2. Simulate 3 tab switches (using visibilityState + visibilitychange, spaced > 2000ms)
    const triggerTabSwitch = async () => {
      await page.evaluate(() => {
        Object.defineProperty(document, "hidden", {
          configurable: true,
          value: true,
        })
        document.dispatchEvent(new Event("visibilitychange"))
        Object.defineProperty(document, "hidden", {
          configurable: true,
          value: false,
        })
      })
    }

    // Strike 1
    await triggerTabSwitch()
    await expect(
      page.getByTestId("exam-violation-warning-dialog"),
    ).toBeVisible()
    await expect(page.getByText(/Cảnh báo vi phạm lần 1\/3/i)).toBeVisible()
    await page.getByRole("button", { name: /Tôi đã hiểu/i }).click()

    // Wait past 2s dedup window for Strike 2
    await page.waitForTimeout(2100)
    await triggerTabSwitch()
    await expect(page.getByText(/Cảnh báo vi phạm lần 2\/3/i)).toBeVisible()
    await page.getByRole("button", { name: /Tôi đã hiểu/i }).click()

    // Wait past 2s dedup window for Strike 3 -> immediate auto-submit & redirect
    await page.waitForTimeout(2100)
    await triggerTabSwitch()

    await page.waitForURL(
      `**/assessments/${ASSESSMENT_ID}/result/${ATTEMPT_ID}`,
    )
    await expect(page.getByTestId("auto-submitted-banner")).toBeVisible()
    await expect(
      page.getByText(/Bài thi đã được hệ thống tự động nộp/i),
    ).toBeVisible()
    await expect(page.getByText(/chuyển tab trình duyệt/i)).toBeVisible()
    await expect(page.getByText(/MAX_VIOLATIONS_EXCEEDED/i)).toHaveCount(0)
  })

  test("Teacher Live Proctoring tab displays active student and opens Live Student Inspector", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-teacher-jwt")
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        json: {
          id: TEACHER_ID,
          email: "teacher@exam.test",
          full_name: "TS. Lê Minh",
          roles: ["TEACHER"],
          permissions: ["profile:read", "course:read", "assessment:read"],
          is_active: true,
          is_verified: true,
          created_at: "2026-10-01T00:00:00Z",
        },
      })
    })

    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        json: [
          {
            id: CLASS_ID,
            name: "Lớp K65-CNTT",
            course_id: COURSE_ID,
            course_title: "Python Nâng cao",
            status: "PUBLISHED",
            student_count: 1,
          },
        ],
      })
    })

    await page.route(
      `**/api/v1/teacher/classes/${CLASS_ID}/live`,
      async (route) => {
        await route.fulfill({
          json: [
            {
              attempt_id: ATTEMPT_ID,
              session_id: SESSION_ID,
              student_id: STUDENT_ID,
              student_name: "Nguyễn Văn Thi",
              assessment_id: ASSESSMENT_ID,
              assessment_title: "Thi Cuối kỳ Python",
              status: "ACTIVE",
              camera_state: "camera_stream_started",
              started_at: new Date().toISOString(),
              recent_anomalies_count: 2,
              latest_signal_type: "POSSIBLE_OFF_SCREEN_GAZE",
              attention_status: "REVIEW_SUGGESTED",
              observation_status: "OBSERVATION_REQUIRES_ATTENTION",
              average_confidence: 0.88,
              multiple_faces_count: 0,
              head_direction_changes: 3,
              off_screen_gaze_seconds: 8.5,
              violation_count: 1,
              max_violations: 3,
              violation_events: [
                {
                  violation_number: 1,
                  violation_type: "TAB_SWITCH",
                  detail: "Chuyển sang tab khác",
                  occurred_at: new Date().toISOString(),
                },
              ],
              require_camera: true,
              prevent_tab_switch: true,
              latest_expression: "anxious_tense",
              latest_gaze_direction: "left",
              latest_head_direction: "forward",
              is_student_connected: true,
            },
          ],
        })
      },
    )

    await page.goto("/teacher?tab=proctoring")

    const tab = page.getByTestId("live-exam-proctoring-tab")
    await expect(tab).toBeVisible()

    const studentCard = page.getByTestId("live-exam-student-card").first()
    await expect(studentCard).toBeVisible()
    await expect(studentCard.getByText("Nguyễn Văn Thi")).toBeVisible()
    await expect(studentCard.getByText("Vi phạm: 1/3")).toBeVisible()
    await expect(
      studentCard.getByText(/Ánh mắt: Nhìn sang trái/i),
    ).toBeVisible()
    await expect(studentCard.getByText(/Căng thẳng \/ lo âu/i)).toBeVisible()

    await studentCard
      .getByRole("button", { name: /Kiểm tra trực tiếp/i })
      .click()

    const inspector = page.getByTestId("live-student-inspector-sheet")
    await expect(inspector).toBeVisible()
    await expect(
      inspector.getByText("Kiểm tra Trực tiếp: Nguyễn Văn Thi"),
    ).toBeVisible()
    await expect(
      inspector.getByText(/Lần 1: Chuyển tab trình duyệt/i),
    ).toBeVisible()
    await expect(
      inspector.getByPlaceholder(/Vui lòng nhìn thẳng/i),
    ).toBeVisible()
  })

  test("Smooth 1-way WebRTC streams live student camera video to Teacher Inspector", async ({
    browser,
  }) => {
    const studentCtx = await browser.newContext({
      storageState: { cookies: [], origins: [] },
    })
    const teacherCtx = await browser.newContext({
      storageState: { cookies: [], origins: [] },
    })
    const studentPage = await studentCtx.newPage()
    const teacherPage = await teacherCtx.newPage()

    try {
      let studentWs: WebSocketRoute | null = null
      let teacherWs: WebSocketRoute | null = null
      const WATCHER_ID = "watcher-rtc-01"

      const safeSend = (
        ws: WebSocketRoute | null,
        payload: Record<string, unknown>,
      ) => {
        if (!ws) return
        try {
          ws.send(JSON.stringify(payload))
        } catch {
          // Ignore teardown race
        }
      }

      // Student setup with real animated <canvas>.captureStream(15)
      await studentPage.addInitScript(() => {
        window.localStorage.setItem("access_token", "mock-student-jwt")
        Object.defineProperty(navigator, "mediaDevices", {
          configurable: true,
          value: {
            getUserMedia: async () => {
              const canvas = document.createElement("canvas")
              canvas.width = 320
              canvas.height = 180
              const ctx = canvas.getContext("2d")
              let tick = 0
              const draw = () => {
                if (!ctx) return
                ctx.fillStyle = "#1f6feb"
                ctx.fillRect(0, 0, canvas.width, canvas.height)
                ctx.fillStyle = "#ffffff"
                ctx.fillRect((tick * 9) % 280, 60, 40, 40)
                tick += 1
              }
              draw()
              const timer = window.setInterval(draw, 80)
              const stream = canvas.captureStream(15)
              const track = stream.getVideoTracks()[0]
              if (track) {
                const origStop = track.stop.bind(track)
                track.stop = () => {
                  window.clearInterval(timer)
                  origStop()
                }
              }
              return stream
            },
          },
        })
      })
      await studentPage.route("**/api/v1/**", async (route) => {
        await route.fulfill({ json: { items: [], total: 0 } })
      })
      await studentPage.route("**/api/v1/auth/me", async (route) => {
        await route.fulfill({
          json: {
            id: STUDENT_ID,
            email: "student@exam.test",
            full_name: "Nguyễn Văn Thi",
            roles: ["STUDENT"],
            permissions: [
              "profile:read",
              "assessment:read",
              "assessment:submit",
            ],
            is_active: true,
            is_verified: true,
            created_at: "2026-10-01T00:00:00Z",
          },
        })
      })
      await studentPage.route(
        "**/api/v1/monitoring/config**",
        async (route) => {
          await route.fulfill({
            json: {
              scope_type: "GLOBAL",
              mediapipe_enabled: false,
              processing_fps: 2,
              face_absence_threshold_seconds: 5,
              off_screen_gaze_threshold_seconds: 6,
              head_yaw_threshold_degrees: 18,
              head_pitch_threshold_degrees: 20,
              confidence_threshold: 0.5,
              gemini_analysis_enabled: false,
              gemini_analysis_interval_seconds: 60,
              retention_days: 90,
            },
          })
        },
      )
      await studentPage.route(
        "**/api/v1/monitoring/sessions",
        async (route) => {
          await route.fulfill({
            status: 201,
            json: {
              id: SESSION_ID,
              attempt_id: ATTEMPT_ID,
              student_id: STUDENT_ID,
              status: "ACTIVE",
              camera_state: "camera_stream_started",
              started_at: new Date().toISOString(),
              stopped_at: null,
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          })
        },
      )
      await studentPage.route(
        `**/api/v1/monitoring/sessions/${SESSION_ID}/**`,
        async (route) => {
          await route.fulfill({ json: [] })
        },
      )
      await studentPage.route(
        `**/api/v1/assessments/${ASSESSMENT_ID}`,
        async (route) => {
          await route.fulfill({
            json: {
              id: ASSESSMENT_ID,
              course_id: COURSE_ID,
              title: "Thi Cuối kỳ Python",
              assessment_type: "EXAM",
              status: "PUBLISHED",
              time_limit_minutes: 45,
              max_attempts: 1,
              passing_score_percentage: 50,
              require_camera: true,
              prevent_tab_switch: true,
              max_violations: 3,
            },
          })
        },
      )
      await studentPage.route(
        `**/api/v1/attempts/${ATTEMPT_ID}`,
        async (route) => {
          await route.fulfill({
            json: {
              id: ATTEMPT_ID,
              assessment_id: ASSESSMENT_ID,
              student_id: STUDENT_ID,
              attempt_number: 1,
              status: "IN_PROGRESS",
              started_at: new Date().toISOString(),
              expires_at: new Date(Date.now() + 30 * 60_000).toISOString(),
              server_now: new Date().toISOString(),
              assessment_type: "EXAM",
              assessment_title: "Thi Cuối kỳ Python",
              require_camera: true,
              prevent_tab_switch: true,
              max_violations: 3,
              violation_count: 0,
              violation_events: [],
              questions: [
                {
                  id: Q1_ID,
                  question_text: "Câu 1: Python là ngôn ngữ gì?",
                  question_type: "SINGLE_CHOICE",
                  points: 10,
                  options: [
                    { id: O1_ID, option_text: "Thông dịch", position: 1 },
                  ],
                },
              ],
            },
          })
        },
      )
      await studentPage.routeWebSocket(
        new RegExp(`/api/v1/monitoring/ws/${SESSION_ID}\\?`),
        (ws) => {
          studentWs = ws
          if (teacherWs) {
            safeSend(ws, {
              type: "proctor_watch_state",
              watching: true,
              watcher_count: 1,
              watcher_ids: [WATCHER_ID],
              ice_servers: [],
            })
            safeSend(teacherWs, {
              type: "student_connection_state",
              session_id: SESSION_ID,
              online: true,
            })
          }
          ws.onMessage((raw) => {
            try {
              const msg = JSON.parse(String(raw)) as {
                type?: string
                watcher_id?: string
                payload?: unknown
                frame_data_url?: string | null
                captured_at?: string
                telemetry?: Record<string, unknown>
              }
              if (msg.type === "ping") {
                safeSend(ws, { type: "pong" })
                return
              }
              if (
                msg.type === "proctor_webrtc_offer" ||
                msg.type === "proctor_webrtc_ice"
              ) {
                safeSend(teacherWs, {
                  type: msg.type,
                  session_id: SESSION_ID,
                  watcher_id: msg.watcher_id ?? WATCHER_ID,
                  payload: msg.payload,
                })
                return
              }
              if (msg.type === "live_frame") {
                safeSend(teacherWs, {
                  type: "live_frame",
                  session_id: SESSION_ID,
                  frame_data_url: msg.frame_data_url ?? null,
                  captured_at: msg.captured_at,
                  telemetry: msg.telemetry ?? {},
                })
              }
            } catch {
              // Ignore non-JSON payloads
            }
          })
          ws.onClose(() => {
            if (studentWs === ws) studentWs = null
          })
        },
      )

      // Teacher setup
      await teacherPage.addInitScript(() => {
        window.localStorage.setItem("access_token", "mock-teacher-jwt")
      })
      await teacherPage.route("**/api/v1/**", async (route) => {
        await route.fulfill({ json: { items: [], total: 0 } })
      })
      await teacherPage.route("**/api/v1/auth/me", async (route) => {
        await route.fulfill({
          json: {
            id: TEACHER_ID,
            email: "teacher@exam.test",
            full_name: "TS. Lê Minh",
            roles: ["TEACHER"],
            permissions: ["profile:read", "course:read", "assessment:read"],
            is_active: true,
            is_verified: true,
            created_at: "2026-10-01T00:00:00Z",
          },
        })
      })
      await teacherPage.route("**/api/v1/teacher/classes", async (route) => {
        await route.fulfill({
          json: [
            {
              id: CLASS_ID,
              name: "Lớp K65-CNTT",
              course_id: COURSE_ID,
              course_title: "Python Nâng cao",
              status: "PUBLISHED",
              student_count: 1,
            },
          ],
        })
      })
      await teacherPage.route(
        `**/api/v1/teacher/classes/${CLASS_ID}/live`,
        async (route) => {
          await route.fulfill({
            json: [
              {
                attempt_id: ATTEMPT_ID,
                session_id: SESSION_ID,
                student_id: STUDENT_ID,
                student_name: "Nguyễn Văn Thi",
                assessment_id: ASSESSMENT_ID,
                assessment_title: "Thi Cuối kỳ Python",
                status: "ACTIVE",
                camera_state: "camera_stream_started",
                started_at: new Date().toISOString(),
                recent_anomalies_count: 0,
                attention_status: "NORMAL",
                observation_status: "NORMAL_OBSERVATION",
                average_confidence: 0.92,
                multiple_faces_count: 0,
                head_direction_changes: 0,
                off_screen_gaze_seconds: 0,
                violation_count: 0,
                max_violations: 3,
                violation_events: [],
                require_camera: true,
                prevent_tab_switch: true,
                latest_expression: "neutral_focused",
                latest_gaze_direction: "forward",
                latest_head_direction: "forward",
                is_student_connected: true,
              },
            ],
          })
        },
      )
      await teacherPage.routeWebSocket(
        new RegExp(`/api/v1/monitoring/ws/${SESSION_ID}/inspect`),
        (ws) => {
          teacherWs = ws
          safeSend(ws, {
            type: "inspector_connected",
            session_id: SESSION_ID,
            watcher_id: WATCHER_ID,
            session_status: "ACTIVE",
            student_online: Boolean(studentWs),
            ice_servers: [],
          })
          if (studentWs) {
            safeSend(studentWs, {
              type: "proctor_watch_state",
              watching: true,
              watcher_count: 1,
              watcher_ids: [WATCHER_ID],
              ice_servers: [],
            })
          }
          ws.onMessage((raw) => {
            try {
              const msg = JSON.parse(String(raw)) as {
                type?: string
                payload?: unknown
              }
              if (msg.type === "ping") {
                safeSend(ws, { type: "pong" })
                return
              }
              if (msg.type === "proctor_webrtc_request") {
                safeSend(studentWs, {
                  type: "proctor_webrtc_request",
                  session_id: SESSION_ID,
                  watcher_id: WATCHER_ID,
                  ice_servers: [],
                })
                return
              }
              if (
                msg.type === "proctor_webrtc_answer" ||
                msg.type === "proctor_webrtc_ice"
              ) {
                safeSend(studentWs, {
                  type: msg.type,
                  session_id: SESSION_ID,
                  watcher_id: WATCHER_ID,
                  payload: msg.payload,
                })
              }
            } catch {
              // Ignore non-JSON payloads
            }
          })
          ws.onClose(() => {
            if (teacherWs === ws) teacherWs = null
          })
        },
      )

      await studentPage.goto(
        `/assessments/${ASSESSMENT_ID}/attempt/${ATTEMPT_ID}`,
      )
      await expect(
        studentPage.getByText("Câu 1: Python là ngôn ngữ gì?"),
      ).toBeVisible({ timeout: 15000 })

      await teacherPage.goto("/teacher?tab=proctoring")
      const card = teacherPage.getByTestId("live-exam-student-card").first()
      await expect(card).toBeVisible()
      await card.getByRole("button", { name: /Kiểm tra trực tiếp/i }).click()

      const inspector = teacherPage.getByTestId("live-student-inspector-sheet")
      await expect(inspector).toBeVisible()

      const liveVideo = inspector.getByTestId("proctor-live-video")
      await expect(liveVideo).toBeVisible({ timeout: 15000 })
      await expect
        .poll(
          async () =>
            liveVideo.evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)
      await expect(inspector.getByText("LIVE · HD")).toBeVisible()
    } finally {
      await studentCtx.close()
      await teacherCtx.close()
    }
  })

  test("Falls back to HTTP proctoring signaling when WebSocket is blocked and streams LIVE · HD + reminder", async ({
    browser,
  }) => {
    const studentCtx = await browser.newContext({
      storageState: { cookies: [], origins: [] },
    })
    const teacherCtx = await browser.newContext({
      storageState: { cookies: [], origins: [] },
    })
    const studentPage = await studentCtx.newPage()
    const teacherPage = await teacherCtx.newPage()

    interface StoredProctorSignal {
      id: number
      sender_role: "student" | "watcher"
      watcher_id: string | null
      type: string
      session_id: string
      payload: unknown
      created_at: string
    }

    const signals: StoredProctorSignal[] = []
    let nextId = 1
    let wsBlockedCount = 0

    const getActiveWatchers = (): string[] => {
      const state = new Map<string, string>()
      for (const s of signals) {
        if (s.sender_role !== "watcher" || !s.watcher_id) continue
        if (
          s.type === "watcher_online" ||
          s.type === "watcher_heartbeat" ||
          s.type === "watcher_offline"
        ) {
          state.set(s.watcher_id, s.type)
        }
      }
      const active: string[] = []
      for (const [wid, ev] of state.entries()) {
        if (ev !== "watcher_offline") active.push(wid)
      }
      return active.sort()
    }

    const isStudentOnline = (): boolean => {
      let last: string | null = null
      for (const s of signals) {
        if (s.sender_role !== "student") continue
        if (
          s.type === "student_online" ||
          s.type === "student_heartbeat" ||
          s.type === "student_offline"
        ) {
          last = s.type
        }
      }
      return last !== null && last !== "student_offline"
    }

    try {
      await studentPage.addInitScript(() => {
        window.localStorage.setItem("access_token", "mock-student-http-proctor")
        const makeAnimatedStream = () => {
          const canvas = document.createElement("canvas")
          canvas.width = 320
          canvas.height = 180
          const ctx = canvas.getContext("2d")
          let tick = 0
          const draw = () => {
            if (!ctx) return
            ctx.fillStyle = "#0ea5e9"
            ctx.fillRect(0, 0, canvas.width, canvas.height)
            ctx.fillStyle = "#ffffff"
            ctx.fillRect((tick * 9) % 270, 60, 40, 40)
            tick += 1
          }
          draw()
          const timer = window.setInterval(draw, 100)
          const stream = canvas.captureStream(15)
          const track = stream.getVideoTracks()[0]
          if (track) {
            const origStop = track.stop.bind(track)
            track.stop = () => {
              window.clearInterval(timer)
              origStop()
            }
          }
          return stream
        }
        Object.defineProperty(navigator, "mediaDevices", {
          configurable: true,
          value: {
            getUserMedia: async () => makeAnimatedStream(),
          },
        })
      })

      await studentPage.route("**/api/v1/**", async (route) => {
        await route.fulfill({ json: { items: [], total: 0 } })
      })
      await studentPage.route("**/api/v1/auth/me", async (route) => {
        await route.fulfill({
          json: {
            id: STUDENT_ID,
            email: "student@exam.test",
            full_name: "Nguyễn Văn Thi HTTP",
            roles: ["STUDENT"],
            permissions: ["profile:read", "course:read", "assessment:read"],
            is_active: true,
            is_verified: true,
            created_at: "2026-10-01T00:00:00Z",
          },
        })
      })
      await studentPage.route(
        `**/api/v1/assessments/${ASSESSMENT_ID}`,
        async (route) => {
          await route.fulfill({
            json: {
              id: ASSESSMENT_ID,
              title: "Thi HTTP Fallback",
              assessment_type: "EXAM",
              status: "PUBLISHED",
              course_id: COURSE_ID,
              class_id: CLASS_ID,
              time_limit_minutes: 30,
              require_camera: true,
              prevent_tab_switch: true,
              max_violations: 3,
              total_questions: 1,
            },
          })
        },
      )
      await studentPage.route(
        `**/api/v1/attempts/${ATTEMPT_ID}`,
        async (route) => {
          await route.fulfill({
            json: {
              id: ATTEMPT_ID,
              assessment_id: ASSESSMENT_ID,
              assessment_title: "Thi HTTP Fallback",
              assessment_type: "EXAM",
              student_id: STUDENT_ID,
              status: "IN_PROGRESS",
              started_at: new Date().toISOString(),
              expires_at: new Date(Date.now() + 30 * 60_000).toISOString(),
              require_camera: true,
              prevent_tab_switch: true,
              max_violations: 3,
              violation_count: 0,
              violation_events: [],
              questions: [
                {
                  id: "q-http-1",
                  question_text: "Câu 1: HTTP fallback có mượt không?",
                  question_type: "MULTIPLE_CHOICE",
                  points: 10,
                  options: [{ id: "o1", option_text: "Có" }],
                },
              ],
              answers: [],
            },
          })
        },
      )
      await studentPage.route("**/api/v1/monitoring/config", async (route) => {
        await route.fulfill({
          json: {
            mediapipe_enabled: false,
            processing_fps: 2,
            face_absence_threshold_seconds: 10,
            off_screen_gaze_threshold_seconds: 15,
            head_yaw_threshold_degrees: 22,
            head_pitch_threshold_degrees: 20,
            confidence_threshold: 0.5,
            gemini_analysis_enabled: false,
            gemini_analysis_interval_seconds: 60,
            retention_days: 90,
          },
        })
      })
      await studentPage.route(
        "**/api/v1/monitoring/sessions",
        async (route) => {
          if (route.request().method() === "POST") {
            await route.fulfill({
              status: 201,
              json: {
                id: SESSION_ID,
                attempt_id: ATTEMPT_ID,
                student_id: STUDENT_ID,
                status: "ACTIVE",
                camera_state: "camera_stream_started",
                proctoring_transport: "websocket",
                started_at: new Date().toISOString(),
                stopped_at: null,
                client_metadata: {},
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            })
            return
          }
          await route.fulfill({ json: [] })
        },
      )
      await studentPage.route(
        `**/api/v1/monitoring/sessions/${SESSION_ID}/signals`,
        async (route) => {
          await route.fulfill({ json: [] })
        },
      )
      await studentPage.route(
        `**/api/v1/monitoring/sessions/${SESSION_ID}/proctor-signals/student**`,
        async (route) => {
          const req = route.request()
          if (req.method() === "POST") {
            const body = (req.postDataJSON() ?? {}) as {
              signals?: Array<{
                signal_type: string
                watcher_id?: string | null
                payload?: unknown
              }>
            }
            const items = body.signals ?? []
            for (const item of items) {
              signals.push({
                id: nextId++,
                sender_role: "student",
                watcher_id: item.watcher_id ?? null,
                type: item.signal_type,
                session_id: SESSION_ID,
                payload: item.payload ?? null,
                created_at: new Date().toISOString(),
              })
            }
            const wids = getActiveWatchers()
            await route.fulfill({
              json: {
                accepted: items.length,
                latest_id: nextId - 1,
                watching: wids.length > 0,
                watcher_ids: wids,
                ice_servers: [],
              },
            })
            return
          }
          const afterIdParam = new URL(req.url()).searchParams.get("after_id")
          const afterId = afterIdParam !== null ? Number(afterIdParam) : null
          const wids = getActiveWatchers()
          if (afterId === null) {
            await route.fulfill({
              json: {
                latest_id: nextId - 1,
                watching: wids.length > 0,
                watcher_ids: wids,
                ice_servers: [],
                signals: [],
              },
            })
            return
          }
          const matched = signals.filter(
            (s) =>
              s.sender_role === "watcher" &&
              s.type !== "watcher_heartbeat" &&
              s.id > afterId,
          )
          await route.fulfill({
            json: {
              latest_id:
                matched.length > 0 ? matched[matched.length - 1].id : afterId,
              watching: wids.length > 0,
              watcher_ids: wids,
              ice_servers: [],
              signals: matched,
            },
          })
        },
      )
      await studentPage.routeWebSocket(
        new RegExp(`/api/v1/monitoring/ws/${SESSION_ID}`),
        (ws) => {
          wsBlockedCount += 1
          ws.close({ code: 1011, reason: "WS blocked" })
        },
      )

      await teacherPage.addInitScript(() => {
        window.localStorage.setItem("access_token", "mock-teacher-http-proctor")
      })
      await teacherPage.route("**/api/v1/**", async (route) => {
        await route.fulfill({ json: { items: [], total: 0 } })
      })
      await teacherPage.route("**/api/v1/auth/me", async (route) => {
        await route.fulfill({
          json: {
            id: TEACHER_ID,
            email: "teacher@exam.test",
            full_name: "TS. Lê Minh HTTP",
            roles: ["TEACHER"],
            permissions: ["profile:read", "course:read", "assessment:read"],
            is_active: true,
            is_verified: true,
            created_at: "2026-10-01T00:00:00Z",
          },
        })
      })
      await teacherPage.route("**/api/v1/teacher/classes", async (route) => {
        await route.fulfill({
          json: [
            {
              id: CLASS_ID,
              name: "Lớp K65-CNTT",
              course_id: COURSE_ID,
              course_title: "Python Nâng cao",
              status: "PUBLISHED",
              student_count: 1,
            },
          ],
        })
      })
      await teacherPage.route(
        `**/api/v1/teacher/classes/${CLASS_ID}/live`,
        async (route) => {
          await route.fulfill({
            json: [
              {
                attempt_id: ATTEMPT_ID,
                session_id: SESSION_ID,
                student_id: STUDENT_ID,
                student_name: "Nguyễn Văn Thi HTTP",
                assessment_id: ASSESSMENT_ID,
                assessment_title: "Thi HTTP Fallback",
                status: "ACTIVE",
                camera_state: "camera_stream_started",
                started_at: new Date().toISOString(),
                recent_anomalies_count: 0,
                attention_status: "NORMAL",
                violation_count: 0,
                max_violations: 3,
                violation_events: [],
                require_camera: true,
                prevent_tab_switch: true,
                latest_expression: "neutral_focused",
                latest_gaze_direction: "forward",
                latest_head_direction: "forward",
                is_student_connected: true,
                proctoring_transport: "websocket",
              },
            ],
          })
        },
      )
      await teacherPage.route(
        `**/api/v1/monitoring/sessions/${SESSION_ID}/proctor-signals/inspect**`,
        async (route) => {
          const req = route.request()
          if (req.method() === "POST") {
            const body = (req.postDataJSON() ?? {}) as {
              watcher_id?: string
              signals?: Array<{ signal_type: string; payload?: unknown }>
            }
            const items = body.signals ?? []
            for (const item of items) {
              signals.push({
                id: nextId++,
                sender_role: "watcher",
                watcher_id: body.watcher_id ?? null,
                type: item.signal_type,
                session_id: SESSION_ID,
                payload: item.payload ?? null,
                created_at: new Date().toISOString(),
              })
            }
            const online = isStudentOnline()
            await route.fulfill({
              json: {
                accepted: items.length,
                latest_id: nextId - 1,
                student_online: online,
                delivered: online,
                ice_servers: [],
              },
            })
            return
          }
          const url = new URL(req.url())
          const wid = url.searchParams.get("watcher_id")
          const afterIdParam = url.searchParams.get("after_id")
          const afterId = afterIdParam !== null ? Number(afterIdParam) : null
          const online = isStudentOnline()
          if (afterId === null) {
            await route.fulfill({
              json: {
                latest_id: nextId - 1,
                student_online: online,
                ice_servers: [],
                signals: [],
              },
            })
            return
          }
          const matched = signals.filter(
            (s) =>
              s.sender_role === "student" &&
              s.type !== "student_heartbeat" &&
              s.id > afterId &&
              (s.watcher_id === null || s.watcher_id === wid),
          )
          await route.fulfill({
            json: {
              latest_id:
                matched.length > 0 ? matched[matched.length - 1].id : afterId,
              student_online: online,
              ice_servers: [],
              signals: matched,
            },
          })
        },
      )
      await teacherPage.routeWebSocket(
        new RegExp(`/api/v1/monitoring/ws/${SESSION_ID}/inspect`),
        (ws) => {
          wsBlockedCount += 1
          ws.close({ code: 1011, reason: "WS blocked" })
        },
      )

      await studentPage.goto(
        `/assessments/${ASSESSMENT_ID}/attempt/${ATTEMPT_ID}`,
      )
      await expect(
        studentPage.getByText("Câu 1: HTTP fallback có mượt không?"),
      ).toBeVisible({ timeout: 15000 })

      await teacherPage.goto("/teacher?tab=proctoring")
      const card = teacherPage.getByTestId("live-exam-student-card").first()
      await expect(card).toBeVisible()
      await card.getByRole("button", { name: /Kiểm tra trực tiếp/i }).click()

      const inspector = teacherPage.getByTestId("live-student-inspector-sheet")
      await expect(inspector).toBeVisible()

      const liveVideo = inspector.getByTestId("proctor-live-video")
      await expect(liveVideo).toBeVisible({ timeout: 20000 })
      await expect
        .poll(
          async () =>
            liveVideo.evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 20000 },
        )
        .toBe(true)
      await expect(inspector.getByText("LIVE · HD")).toBeVisible()
      expect(wsBlockedCount).toBeGreaterThan(0)
    } finally {
      await studentCtx.close()
      await teacherCtx.close()
    }
  })
})
