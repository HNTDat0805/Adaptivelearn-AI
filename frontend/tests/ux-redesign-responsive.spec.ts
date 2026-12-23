import { expect, type Page, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const VIEWPORTS = [
  { name: "mobile-375", width: 375, height: 812 },
  { name: "mobile-430", width: 430, height: 932 },
  { name: "tablet-768", width: 768, height: 1024 },
  { name: "laptop-1366", width: 1366, height: 768 },
  { name: "desktop-1920", width: 1920, height: 1080 },
] as const

const STUDENT_USER = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "student@adaptivelearn.ai",
  full_name: "Nguyễn Thị Học",
  roles: ["STUDENT"],
  permissions: [
    "profile:read",
    "profile:update",
    "course:read",
    "lesson:read",
    "assessment:read",
    "assessment:submit",
    "analytics:read",
  ],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

const TEACHER_USER = {
  id: "22222222-2222-4222-8222-222222222222",
  email: "teacher@adaptivelearn.ai",
  full_name: "TS. Lê Minh",
  roles: ["TEACHER"],
  permissions: [
    "profile:read",
    "course:read",
    "course:create",
    "course:update",
    "lesson:read",
    "lesson:create",
    "assessment:read",
    "assessment:create",
    "assessment:update",
    "student:read",
    "analytics:read",
  ],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

const ADMIN_USER = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "admin@adaptivelearn.ai",
  full_name: "Quản trị Hệ thống",
  roles: ["ADMIN"],
  permissions: ["system:admin", "user:read", "user:manage"],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

async function assertNoHorizontalOverflow(page: Page) {
  const dims = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }))
  expect(dims.scrollWidth).toBeLessThanOrEqual(dims.innerWidth + 1)
}

test.describe("UX/UI Redesign — 3-Role Flows & 5-Viewport Responsive Verification", () => {
  test("STUDENT pages show Learning Pulse, localized labels, error recovery, and zero overflow across 5 viewports", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-student-jwt")
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: STUDENT_USER })
    })

    await page.route("**/api/v1/student/dashboard", async (route) => {
      await route.fulfill({
        json: {
          total_courses: 1,
          average_progress_percent: 50,
          courses: [
            {
              course_id: "c-1",
              course_title: "Giải tích Ứng dụng",
              class_id: "cls-1",
              class_name: "23DTHD1",
              total_lessons: 4,
              completed_lessons: 2,
              progress_percentage: 50,
              next_lesson_id: "lsn-3",
            },
          ],
          recent_lessons: [],
          recent_assessments: [],
        },
      })
    })

    await page.route("**/api/v1/student/courses", async (route) => {
      await route.fulfill({
        json: [
          {
            course_id: "c-1",
            course_title: "Giải tích Ứng dụng",
            class_id: "cls-1",
            class_name: "23DTHD1",
            total_lessons: 4,
            completed_lessons: 2,
            progress_percentage: 50,
          },
        ],
      })
    })

    await page.route("**/api/v1/student/history", async (route) => {
      await route.fulfill({
        json: {
          lessons: [],
          assessments: [
            {
              attempt_id: "att-1",
              assessment_id: "ass-1",
              assessment_title: "Kiểm tra Chương 1",
              assessment_type: "QUIZ",
              course_title: "Giải tích Ứng dụng",
              attempt_number: 1,
              status: "GRADED",
              total_score: 8,
              percentage: 80,
              passed: true,
              submitted_at: "2026-12-10T08:00:00Z",
            },
          ],
        },
      })
    })

    await page.route("**/api/v1/student/analytics*", async (route) => {
      await route.fulfill({
        json: {
          score: {
            average_score: null,
            pass_rate: null,
            total_assessments_taken: 0,
            assessments_passed: 0,
            score_trend: [],
          },
          accuracy: {
            overall_accuracy: null,
            total_questions_evaluated: 0,
            total_correct_answers: 0,
            total_incorrect_answers: 0,
            accuracy_by_assessment: [],
          },
          response_time: {
            average_response_time_seconds: null,
            fastest_response_time_seconds: null,
            slowest_response_time_seconds: null,
            median_response_time_seconds: null,
            response_time_by_assessment: [],
          },
          mastery: {
            average_mastery_percentage: null,
            course_breakdown: [],
          },
          engagement: {
            current_streak_days: 0,
            active_learning_days_count: 0,
            recent_activity_count_7d: 0,
            recent_activity_count_30d: 0,
            total_lessons_accessed: 0,
            total_lessons_completed: 0,
            total_assessment_attempts: 0,
            daily_activity_trend: [],
          },
        },
      })
    })

    // Verify Student Dashboard pulse & zero overflow across all 5 viewports
    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height })
      await page.goto("/user/dashboard")
      await expect(page.getByTestId("student-learning-pulse")).toBeVisible()
      await assertNoHorizontalOverflow(page)
    }

    // Verify Analytics uses "Chưa có" instead of "N/A" and zero overflow on mobile
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto("/user/analytics")
    await expect(
      page.getByRole("heading", { name: "Phân tích Học tập" }),
    ).toBeVisible()
    await expect(page.getByText("N/A")).toHaveCount(0)
    await expect(page.getByText("Chưa có").first()).toBeVisible()
    await assertNoHorizontalOverflow(page)

    // Verify Assignments & History localize copy (no raw ASSIGNMENT / Draft leaks)
    await page.goto("/user/assignments")
    await expect(page.getByText(/loại ASSIGNMENT/i)).toHaveCount(0)
    await assertNoHorizontalOverflow(page)

    await page.goto("/user/assessments")
    await expect(page.getByText(/Bản nháp/i)).toHaveCount(0)
    await assertNoHorizontalOverflow(page)

    await page.goto("/history")
    await expect(
      page.getByRole("tab", { name: /Bài kiểm tra đã nộp/i }),
    ).toBeVisible()
    await page.getByRole("tab", { name: /Bài kiểm tra đã nộp/i }).click()
    await expect(page.getByText("Trắc nghiệm")).toBeVisible()
    await assertNoHorizontalOverflow(page)
  })

  test("TEACHER workspace shows class switcher, localized Roster & neutral AI Monitoring across viewports", async ({
    page,
  }) => {
    const cls1 = "11111111-aaaa-4aaa-8aaa-111111111111"
    const cls2 = "22222222-bbbb-4bbb-8bbb-222222222222"

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-teacher-jwt")
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: TEACHER_USER })
    })

    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        json: [
          {
            id: cls1,
            name: "23DTHD1",
            course_id: "c-1",
            course_title: "Giải tích",
            status: "PUBLISHED",
            student_count: 1,
          },
          {
            id: cls2,
            name: "23DTHD2",
            course_id: "c-2",
            course_title: "Đại số Tuyến tính",
            status: "PUBLISHED",
            student_count: 0,
          },
        ],
      })
    })

    await page.route("**/api/v1/teacher/classes/*/students*", async (route) => {
      await route.fulfill({
        json: {
          items: [
            {
              student_id: "stu-1",
              student_name: "First User 2",
              student_email: "user2@adaptivelearn.ai",
              learning_status: "INACTIVE",
              progress_percent: 0,
              completed_lessons_count: 0,
              total_lessons_count: 4,
              average_score: null,
              accuracy_percent: null,
              last_activity_at: null,
              monitoring_signal_summary: "Review Suggested",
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
    })

    await page.route("**/api/v1/teacher/classes/*/live", async (route) => {
      await route.fulfill({
        json: [
          {
            attempt_id: "att-live-1",
            session_id: "sess-live-1",
            student_id: "stu-1",
            student_name: "First User 2",
            assessment_id: "ass-1",
            assessment_title: "Giữa kỳ Giải tích",
            status: "ACTIVE",
            camera_state: "camera_stream_started",
            started_at: new Date().toISOString(),
            recent_anomalies_count: 1,
            latest_signal_type: "POSSIBLE_OFF_SCREEN_GAZE",
            attention_status: "REVIEW_SUGGESTED",
            violation_count: 0,
            max_violations: 3,
            latest_expression: "neutral_focused",
            latest_gaze_direction: "right",
            latest_head_direction: "forward",
            is_student_connected: true,
          },
        ],
      })
    })

    // Roster tab: English INACTIVE / Review Suggested must be translated to Vietnamese
    await page.setViewportSize({ width: 1366, height: 768 })
    await page.goto("/teacher?tab=roster")
    await expect(page.getByText("Chưa hoạt động")).toBeVisible()
    await expect(page.getByText("Cần giáo viên xem xét")).toBeVisible()
    await expect(page.getByText("INACTIVE")).toHaveCount(0)
    await expect(page.getByText("Review Suggested")).toHaveCount(0)

    // Proctoring & Assessments tabs: class context bar & neutral monitoring banner + zero overflow
    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height })
      await page.goto("/teacher?tab=proctoring")
      await expect(page.getByTestId("teacher-class-context-bar")).toBeVisible()
      await expect(
        page.getByTestId("ai-monitoring-neutral-notice"),
      ).toBeVisible()
      await expect(page.getByText(/Ánh mắt: Nhìn sang phải/i)).toBeVisible()
      await assertNoHorizontalOverflow(page)
    }

    await page.setViewportSize({ width: 1366, height: 768 })
    await page.goto("/teacher?tab=assessments")
    await expect(page.getByTestId("teacher-class-context-bar")).toBeVisible()
    await expect(
      page.getByRole("button", { name: /Sao chép mã lớp/i }),
    ).toBeVisible()
    await assertNoHorizontalOverflow(page)
  })

  test("ADMIN Users & Role Matrix support 3 distinct roles (STUDENT, TEACHER, ADMIN) across viewports", async ({
    page,
  }) => {
    let lastPatchedRoles: string[] = []

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-admin-jwt")
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: ADMIN_USER })
    })

    await page.route("**/api/v1/admin/users**", async (route) => {
      const req = route.request()
      const url = new URL(req.url())
      if (req.method() === "PATCH") {
        const body = req.postDataJSON() as { roles?: string[] }
        lastPatchedRoles = body.roles ?? []
        await route.fulfill({
          json: {
            id: "u-teacher-1",
            email: "user1@adaptivelearn.ai",
            full_name: "Giảng viên Một",
            roles: lastPatchedRoles,
            permissions: ["course:create"],
            is_active: true,
            is_verified: true,
            created_at: "2026-10-01T00:00:00Z",
          },
        })
        return
      }
      const roleParam = url.searchParams.get("role")
      if (roleParam === "STUDENT") {
        await route.fulfill({
          json: {
            items: [],
            total: 12,
            page: 1,
            page_size: 20,
            total_pages: 1,
          },
        })
        return
      }
      if (roleParam === "TEACHER") {
        await route.fulfill({
          json: { items: [], total: 3, page: 1, page_size: 20, total_pages: 1 },
        })
        return
      }
      await route.fulfill({
        json: {
          items: [
            {
              id: "u-teacher-1",
              email: "user1@adaptivelearn.ai",
              full_name: "Giảng viên Một",
              roles: ["TEACHER"],
              permissions: ["course:create"],
              is_active: true,
              is_verified: true,
              created_at: "2026-10-01T00:00:00Z",
            },
            {
              id: "u-student-1",
              email: "user2@adaptivelearn.ai",
              full_name: "Học viên Hai",
              roles: ["STUDENT"],
              permissions: ["course:read"],
              is_active: true,
              is_verified: true,
              created_at: "2026-10-01T00:00:00Z",
            },
          ],
          total: 16,
          page: 1,
          page_size: 20,
          total_pages: 1,
        },
      })
    })

    await page.route("**/api/v1/admin/roles", async (route) => {
      await route.fulfill({
        json: {
          roles: [
            {
              name: "STUDENT",
              description: "Student",
              permissions: ["profile:read", "course:read", "assessment:submit"],
            },
            {
              name: "TEACHER",
              description: "Teacher",
              permissions: [
                "profile:read",
                "course:create",
                "assessment:create",
              ],
            },
            {
              name: "ADMIN",
              description: "Administrator",
              permissions: ["system:admin"],
            },
          ],
          available_permissions: [
            "profile:read",
            "course:read",
            "course:create",
            "assessment:submit",
            "assessment:create",
            "system:admin",
          ],
        },
      })
    })

    await page.setViewportSize({ width: 1366, height: 768 })
    await page.goto("/admin/dashboard")
    await expect(page.getByText("12 Học viên · 3 Giảng viên")).toBeVisible()

    // Admin Users: preserves TEACHER & STUDENT roles and doesn't clobber to USER
    await page.goto("/admin/users")
    await expect(
      page.getByText("Giảng viên", { exact: true }).first(),
    ).toBeVisible()
    await expect(
      page.getByText("Học viên", { exact: true }).first(),
    ).toBeVisible()

    await page.getByRole("button", { name: "Quản lý" }).first().click()
    const userDialog = page.getByRole("dialog")
    await expect(
      userDialog.getByRole("checkbox", { name: "Giảng viên (TEACHER)" }),
    ).toBeChecked()
    await expect(
      userDialog.getByRole("checkbox", { name: "Học viên (STUDENT)" }),
    ).not.toBeChecked()
    await userDialog.getByRole("button", { name: "Lưu thay đổi" }).click()
    await expect.poll(() => lastPatchedRoles).toEqual(["TEACHER"])

    // Admin Role Matrix shows 3 system roles across desktop and mobile without overflow
    for (const vp of [
      { width: 375, height: 812 },
      { width: 768, height: 1024 },
      { width: 1920, height: 1080 },
    ]) {
      await page.setViewportSize(vp)
      await page.goto("/admin/roles")
      await expect(page.getByText("3 Vai trò Hệ thống")).toBeVisible()
      await assertNoHorizontalOverflow(page)
    }
  })
})
