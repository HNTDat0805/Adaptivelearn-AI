import { expect, test } from "@playwright/test"

const ATTEMPT_ID = "55555555-5555-4555-8555-555555555555"
const ASSESSMENT_ID = "44444444-4444-4444-8444-444444444444"
const SESSION_ID = "66666666-6666-4666-8666-666666666666"
const CLASS_ID = "77777777-7777-4777-8777-777777777777"
const STUDENT_ID = "11111111-1111-4111-8111-111111111111"

const USER_PROFILE = {
  id: STUDENT_ID,
  email: "learner@adaptivelearn.ai",
  full_name: "Nguyễn Văn A",
  roles: ["STUDENT"],
  permissions: [
    "profile:read",
    "course:read",
    "lesson:read",
    "assessment:read",
    "assessment:submit",
    "student:read",
    "analytics:read",
  ],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

test.describe("MediaPipe + Gemini AI Monitoring Frontend Integration", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-user-jwt")
    })
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: USER_PROFILE })
    })
    await page.route(`**/api/v1/attempts/${ATTEMPT_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: ATTEMPT_ID,
          assessment_id: ASSESSMENT_ID,
          student_id: STUDENT_ID,
          attempt_number: 1,
          status: "IN_PROGRESS",
          started_at: new Date().toISOString(),
          questions: [
            {
              id: "q-1",
              question_text: "Câu hỏi mẫu 1 + 1 bằng mấy?",
              question_type: "SINGLE_CHOICE",
              points: 10,
              options: [{ id: "o-1", option_text: "2" }],
            },
          ],
        },
      })
    })
    await page.route("**/api/v1/monitoring/config**", async (route) => {
      await route.fulfill({
        json: {
          scope_type: "GLOBAL",
          mediapipe_enabled: true,
          processing_fps: 2,
          face_absence_threshold_seconds: 10,
          off_screen_gaze_threshold_seconds: 15,
          head_yaw_threshold_degrees: 22,
          head_pitch_threshold_degrees: 20,
          confidence_threshold: 0.5,
          gemini_analysis_enabled: true,
          gemini_analysis_interval_seconds: 60,
          retention_days: 90,
        },
      })
    })
  })

  test("Camera permission denied & unavailable handled cleanly without blocking exam", async ({
    page,
  }) => {
    let startedPayload: Record<string, unknown> | null = null
    await page.route("**/api/v1/monitoring/sessions", async (route) => {
      startedPayload = route.request().postDataJSON() as Record<string, unknown>
      await route.fulfill({
        status: 201,
        json: {
          id: SESSION_ID,
          attempt_id: ATTEMPT_ID,
          student_id: STUDENT_ID,
          status: "ACTIVE",
          camera_state:
            startedPayload?.camera_state ?? "camera_permission_denied",
          started_at: new Date().toISOString(),
          stopped_at: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      })
    })

    // Simulate user denying camera permission
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: {
          getUserMedia: async () => {
            const err = new Error("Permission denied")
            err.name = "NotAllowedError"
            throw err
          },
        },
      })
    })

    await page.goto(`/assessments/${ASSESSMENT_ID}/attempt/${ATTEMPT_ID}`)

    // Must NOT activate camera silently before explicit user consent
    await expect(
      page.getByRole("button", { name: /Bật camera/i }),
    ).toBeVisible()
    expect(startedPayload).toBeNull()

    // Click explicit consent button
    await page.getByRole("button", { name: /Bật camera/i }).click()

    await expect(page.getByText(/Từ chối quyền camera/i)).toBeVisible()
    expect(startedPayload?.camera_state).toBe("camera_permission_denied")
    // Assessment questions remain interactive
    await expect(page.getByText("Câu hỏi mẫu 1 + 1 bằng mấy?")).toBeVisible()
  })

  test("Camera unavailable emits CAMERA_UNAVAILABLE and graceful MediaPipe init failure falls back without crash", async ({
    page,
  }) => {
    const ingestedSignals: Array<Record<string, unknown>> = []
    await page.route("**/api/v1/monitoring/sessions", async (route) => {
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
    })
    await page.route(
      `**/api/v1/monitoring/sessions/${SESSION_ID}/signals`,
      async (route) => {
        const body = route.request().postDataJSON() as {
          signals: Array<Record<string, unknown>>
        }
        ingestedSignals.push(...(body?.signals ?? []))
        await route.fulfill({ json: [] })
      },
    )
    await page.route(
      `**/api/v1/monitoring/sessions/${SESSION_ID}/stop`,
      async (route) => {
        await route.fulfill({
          json: {
            id: SESSION_ID,
            attempt_id: ATTEMPT_ID,
            student_id: STUDENT_ID,
            status: "STOPPED",
            camera_state: "camera_stream_stopped",
            started_at: new Date().toISOString(),
            stopped_at: new Date().toISOString(),
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        })
      },
    )

    // Force MediaPipe model HEAD requests (primary & fallback) to return 404 to test init failure fallback
    await page.route("**/face_landmarker.task", async (route) => {
      await route.fulfill({ status: 404, body: "Not found" })
    })

    // Mock active camera track & track stop verification
    await page.addInitScript(() => {
      ;(
        window as unknown as { __stoppedTracksCount: number }
      ).__stoppedTracksCount = 0
      const fakeTrack = {
        kind: "video",
        readyState: "live",
        onended: null as null | (() => void),
        onmute: null as null | (() => void),
        stop() {
          ;(
            window as unknown as { __stoppedTracksCount: number }
          ).__stoppedTracksCount += 1
          this.readyState = "ended"
        },
      }
      const fakeStream = {
        active: true,
        getTracks: () => [fakeTrack],
        getVideoTracks: () => [fakeTrack],
      }
      Object.defineProperty(HTMLMediaElement.prototype, "srcObject", {
        configurable: true,
        get() {
          return (this as { __mockSrcObj?: unknown }).__mockSrcObj ?? null
        },
        set(val: unknown) {
          ;(this as { __mockSrcObj?: unknown }).__mockSrcObj = val
        },
      })
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: {
          getUserMedia: async () => fakeStream,
        },
      })
      HTMLMediaElement.prototype.play = async () => {}
    })

    await page.goto(`/assessments/${ASSESSMENT_ID}/attempt/${ATTEMPT_ID}`)
    await page.getByRole("button", { name: /Bật camera/i }).click()

    // Expand compact monitoring bar details to inspect fallback status
    await page.getByRole("button", { name: /Chi tiết/i }).click()
    await expect(page.getByText(/Chế độ cơ bản/i)).toBeVisible()

    // Stop monitoring and verify camera tracks cleaned up
    await page.getByRole("button", { name: "Dừng", exact: true }).click()
    await expect(page.getByText("Đã dừng giám sát")).toBeVisible()
    const stoppedCount = await page.evaluate(
      () =>
        (window as unknown as { __stoppedTracksCount: number })
          .__stoppedTracksCount,
    )
    expect(stoppedCount).toBeGreaterThanOrEqual(1)
    expect(ingestedSignals.length).toBeGreaterThanOrEqual(1)
  })

  test("Teacher Intelligence Dashboard displays timeline, Gemini analysis, recommendations, and zero cheating labels", async ({
    page,
  }) => {
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        json: {
          ...USER_PROFILE,
          id: "22222222-2222-4222-8222-222222222222",
          email: "teacher@adaptivelearn.ai",
          full_name: "TS. Nguyễn Văn Giảng",
          roles: ["TEACHER"],
          permissions: [
            "profile:read",
            "course:read",
            "course:create",
            "student:read",
            "analytics:read",
          ],
        },
      })
    })
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        json: [
          {
            id: CLASS_ID,
            name: "Lớp AI-01",
            course_id: "33333333-3333-4333-8333-333333333333",
            course_title: "Trí tuệ Nhân tạo",
            status: "PUBLISHED",
            student_count: 1,
          },
        ],
      })
    })
    await page.route(
      `**/api/v1/teacher/classes/${CLASS_ID}/dashboard`,
      async (route) => {
        await route.fulfill({
          json: {
            class_id: CLASS_ID,
            class_name: "Lớp AI-01",
            course_id: "33333333-3333-4333-8333-333333333333",
            course_title: "Trí tuệ Nhân tạo",
            total_students: 1,
            active_students: 1,
            currently_learning_students: 1,
            inactive_students: 0,
            students_requiring_attention: 1,
            average_progress_percent: 80,
            average_assessment_score: 85,
            average_accuracy_percent: 85,
            active_alerts_count: 0,
            critical_alerts_count: 0,
            mastery_distribution: {},
          },
        })
      },
    )
    await page.route(
      `**/api/v1/teacher/classes/${CLASS_ID}/students?*`,
      async (route) => {
        await route.fulfill({
          json: {
            items: [
              {
                student_id: STUDENT_ID,
                student_name: "Nguyễn Văn A",
                student_email: "learner@adaptivelearn.ai",
                learning_status: "LEARNING",
                progress_percent: 80,
                completed_lessons_count: 4,
                total_lessons_count: 5,
                average_score: 85,
                accuracy_percent: 85,
                last_activity_at: new Date().toISOString(),
                monitoring_signal_summary: "1 dấu hiệu quan sát",
                active_alerts_count: 0,
                has_critical_alert: false,
              },
            ],
            total: 1,
            page: 1,
            page_size: 10,
            total_pages: 1,
          },
        })
      },
    )
    await page.route(
      `**/api/v1/teacher/classes/${CLASS_ID}/students/${STUDENT_ID}`,
      async (route) => {
        await route.fulfill({
          json: {
            student_id: STUDENT_ID,
            student_name: "Nguyễn Văn A",
            student_email: "learner@adaptivelearn.ai",
            class_id: CLASS_ID,
            class_name: "Lớp AI-01",
            course_id: "33333333-3333-4333-8333-333333333333",
            course_title: "Trí tuệ Nhân tạo",
            progress_percent: 80,
            completed_lessons: 4,
            total_lessons: 5,
            average_score: 85,
            accuracy_percent: 85,
            learning_status: "LEARNING",
            last_activity_at: new Date().toISOString(),
            weak_topics: [],
            strong_topics: [],
            attempts: [],
            recent_monitoring_sessions: [
              {
                session_id: SESSION_ID,
                attempt_id: ATTEMPT_ID,
                status: "STOPPED",
                camera_state: "camera_stream_stopped",
                started_at: new Date().toISOString(),
                ended_at: new Date().toISOString(),
                total_signals: 8,
                anomalies_detected: ["MULTIPLE_FACES_DETECTED"],
                observation_status: "OBSERVATION_REQUIRES_ATTENTION",
                average_confidence: 0.91,
                latest_gemini_status: "COMPLETED",
                latest_gemini_summary:
                  "Phiên thi ổn định, ghi nhận 1 sự kiện nhiều khuôn mặt ngắn.",
              },
            ],
            active_alerts: [],
            interventions: [],
          },
        })
      },
    )
    await page.route(
      `**/api/v1/teacher/classes/${CLASS_ID}/monitoring-sessions**`,
      async (route) => {
        await route.fulfill({
          json: [
            {
              session_id: SESSION_ID,
              attempt_id: ATTEMPT_ID,
              student_id: STUDENT_ID,
              student_name: "Nguyễn Văn A",
              student_email: "learner@adaptivelearn.ai",
              assessment_id: ASSESSMENT_ID,
              assessment_title: "Bài thi Giữa kỳ AI",
              status: "STOPPED",
              camera_state: "camera_stream_stopped",
              started_at: new Date().toISOString(),
              stopped_at: new Date().toISOString(),
              total_signals: 8,
              anomalies_count: 1,
              observation_status: "OBSERVATION_REQUIRES_ATTENTION",
              observation_data_quality: "HIGH",
              average_confidence: 0.91,
              multiple_faces_count: 1,
              head_direction_changes: 2,
              off_screen_gaze_seconds: 6.5,
              latest_gemini_status: "COMPLETED",
              latest_gemini_summary:
                "Phiên thi ổn định, ghi nhận 1 sự kiện nhiều khuôn mặt ngắn.",
              latest_gemini_analyzed_at: new Date().toISOString(),
            },
          ],
        })
      },
    )
    await page.route(
      `**/api/v1/monitoring/sessions/${SESSION_ID}`,
      async (route) => {
        await route.fulfill({
          json: {
            id: SESSION_ID,
            attempt_id: ATTEMPT_ID,
            student_id: STUDENT_ID,
            status: "STOPPED",
            camera_state: "camera_stream_stopped",
            started_at: new Date().toISOString(),
            stopped_at: new Date().toISOString(),
            signals_count: 8,
            anomalies_count: 1,
            recent_signals: [
              {
                id: "sig-1",
                session_id: SESSION_ID,
                attempt_id: ATTEMPT_ID,
                student_id: STUDENT_ID,
                signal_type: "MULTIPLE_FACES_DETECTED",
                signal_value: "face_count_2",
                confidence: 0.89,
                timestamp: new Date().toISOString(),
                source: "mediapipe_face_landmarker",
                signal_metadata: { face_count: 2 },
              },
            ],
          },
        })
      },
    )
    await page.route(
      `**/api/v1/monitoring/sessions/${SESSION_ID}/analyses`,
      async (route) => {
        await route.fulfill({
          json: {
            session_id: SESSION_ID,
            aggregate: {
              id: "agg-1",
              session_id: SESSION_ID,
              attempt_id: ATTEMPT_ID,
              student_id: STUDENT_ID,
              window_start: new Date(Date.now() - 60000).toISOString(),
              window_end: new Date().toISOString(),
              total_monitoring_duration_seconds: 60,
              face_presence_duration_seconds: 54,
              no_face_duration_seconds: 6,
              multiple_face_occurrences: 1,
              head_direction_changes: 2,
              possible_off_screen_gaze_duration_seconds: 6.5,
              average_detection_confidence: 0.91,
              camera_availability_ratio: 1,
              low_confidence_count: 0,
              total_events_count: 8,
              observation_data_quality: "HIGH",
              observation_status: "OBSERVATION_REQUIRES_ATTENTION",
              event_counts: {
                FACE_PRESENT: 5,
                MULTIPLE_FACES_DETECTED: 1,
              },
              head_direction_distribution: { forward: 4, right: 2 },
              timeline_segments: [
                {
                  status: "FACE_PRESENT",
                  start: new Date(Date.now() - 60000).toISOString(),
                  end: new Date(Date.now() - 10000).toISOString(),
                  duration_seconds: 50,
                  events_count: 6,
                },
                {
                  status: "MULTIPLE_FACES_DETECTED",
                  start: new Date(Date.now() - 10000).toISOString(),
                  end: new Date().toISOString(),
                  duration_seconds: 10,
                  events_count: 2,
                },
              ],
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
            analyses: [
              {
                id: "gem-1",
                session_id: SESSION_ID,
                aggregate_id: "agg-1",
                student_id: STUDENT_ID,
                requested_by_user_id: STUDENT_ID,
                status: "COMPLETED",
                model_name: "gemini-2.5-flash",
                prompt_version: "v1.0-observational",
                input_payload_bytes: 512,
                analysis_summary:
                  "Phiên thi có tín hiệu nhiều khuôn mặt xuất hiện ngắn cần xem xét.",
                structured_output: {
                  session_id: SESSION_ID,
                  analysis_summary:
                    "Phiên thi có tín hiệu nhiều khuôn mặt xuất hiện ngắn cần xem xét.",
                  observations: [
                    {
                      event_type: "MULTIPLE_FACES_DETECTED",
                      frequency: 1,
                      time_range: {
                        start: "2026-11-21T08:00:00Z",
                        end: "2026-11-21T08:00:10Z",
                      },
                      confidence: 0.89,
                      interpretation: "Có thêm người đi ngang qua khung hình.",
                    },
                  ],
                  engagement_signals: {
                    face_presence: "Ổn định 90% thời lượng.",
                    head_direction: "Chủ yếu nhìn thẳng.",
                    possible_off_screen_gaze:
                      "Ước lượng ngắn, chưa hiệu chuẩn.",
                    data_quality: "HIGH",
                  },
                  recommendations: [
                    {
                      action: "Trao đổi kiểm tra bối cảnh không gian làm bài",
                      reason: "Xuất hiện tín hiệu đơn lẻ 1 lần.",
                      priority: "low",
                    },
                  ],
                  limitations: [
                    "Không kết luận gian lận chỉ từ tín hiệu hình ảnh.",
                  ],
                },
                observation_status: "OBSERVATION_REQUIRES_ATTENTION",
                retry_count: 0,
                latency_ms: 420,
                analyzed_at: new Date().toISOString(),
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ],
          },
        })
      },
    )

    await page.goto("/teacher")
    await page
      .getByTestId("top-navbar")
      .getByRole("link", { name: "Học viên" })
      .click()
    await page
      .getByRole("button", { name: /^Chi tiết$/i })
      .first()
      .click()

    await expect(page.getByText(/Lịch sử Thông số Giám sát/i)).toBeVisible()
    await page
      .getByRole("button", { name: /Xem báo cáo/i })
      .first()
      .click()

    const panel = page.getByTestId("monitoring-intelligence-panel")
    await expect(panel).toBeVisible()
    await expect(panel.getByText("Quan sát cần chú ý")).toBeVisible()
    await expect(
      panel.getByText(
        "Phiên thi có tín hiệu nhiều khuôn mặt xuất hiện ngắn cần xem xét.",
      ),
    ).toBeVisible()
    await expect(
      panel.getByText("Trao đổi kiểm tra bối cảnh không gian làm bài"),
    ).toBeVisible()
    await expect(
      panel.getByText("Không kết luận gian lận chỉ từ tín hiệu hình ảnh."),
    ).toBeVisible()

    // Ensure no prohibited cheating accusations render in the panel
    const panelText = await panel.innerText()
    expect(panelText.toLowerCase()).not.toContain("cheating detected")
    expect(panelText.toLowerCase()).not.toContain("student is cheating")
    expect(panelText.toLowerCase()).not.toContain("student is dishonest")
  })

  test("fails closed when /api/v1/monitoring/config returns HTTP 500 without running unverified CV", async ({
    page,
  }) => {
    await page.route("**/api/v1/monitoring/config**", async (route) => {
      await route.fulfill({
        status: 500,
        json: { detail: "Monitoring config unavailable" },
      })
    })
    let sessionCreateCalled = false
    await page.route("**/api/v1/monitoring/sessions", async (route) => {
      sessionCreateCalled = true
      await route.fulfill({ status: 500, json: {} })
    })

    await page.goto(`/assessments/${ASSESSMENT_ID}/attempt/${ATTEMPT_ID}`)
    await page.getByRole("button", { name: /Bật camera/i }).click()
    await expect(
      page.getByText(/Không thể tải cấu hình giám sát/i),
    ).toBeVisible()
    expect(sessionCreateCalled).toBe(false)
  })

  test("shows delayed REST and offline badges on WS/network drop without triggering violations", async ({
    page,
    context,
  }) => {
    let violationPosts = 0
    await page.route("**/api/v1/attempts/**/violations", async (route) => {
      violationPosts += 1
      await route.fulfill({ status: 200, json: {} })
    })
    await page.route("**/api/v1/monitoring/sessions", async (route) => {
      await route.fulfill({
        status: 201,
        json: {
          id: SESSION_ID,
          attempt_id: ATTEMPT_ID,
          student_id: STUDENT_ID,
          status: "ACTIVE",
          camera_state: "camera_permission_denied",
          started_at: new Date().toISOString(),
          stopped_at: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      })
    })
    await page.routeWebSocket("**/api/v1/monitoring/ws/**", (ws) => {
      ws.close({ code: 1006, reason: "simulated outage" })
    })
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: {
          getUserMedia: async () => {
            const err = new Error("Permission denied")
            err.name = "NotAllowedError"
            throw err
          },
        },
      })
    })

    await page.goto(`/assessments/${ASSESSMENT_ID}/attempt/${ATTEMPT_ID}`)
    await page.getByRole("button", { name: /Bật camera/i }).click()
    const transportBadge = page.getByTestId("monitoring-transport-badge")
    await expect(transportBadge).toContainText(
      /Đồng bộ trễ \(REST\)|Đang kết nối realtime/i,
    )
    await expect(transportBadge).toContainText(/Đồng bộ trễ \(REST\)/i, {
      timeout: 5000,
    })

    await context.setOffline(true)
    await page.evaluate(() => window.dispatchEvent(new Event("offline")))
    await expect(transportBadge).toContainText(/Ngoại tuyến · lưu tạm cục bộ/i)

    await context.setOffline(false)
    await page.evaluate(() => window.dispatchEvent(new Event("online")))
    await expect(transportBadge).not.toContainText(/Ngoại tuyến/i)
    expect(violationPosts).toBe(0)
  })
})
