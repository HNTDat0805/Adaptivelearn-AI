import { expect, test } from "@playwright/test"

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
})
