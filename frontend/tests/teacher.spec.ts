import { expect, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const TEACHER_USER = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "teacher@adaptivelearn.ai",
  full_name: "TS. Lê Minh",
  roles: ["USER"],
  permissions: [
    "profile:read",
    "course:read",
    "course:create",
    "course:update",
    "lesson:read",
    "lesson:create",
    "assessment:read",
    "student:read",
  ],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

test.describe("Teacher Classroom Workspace — Access & Core States", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Redirects unauthenticated visitors to login page", async ({ page }) => {
    await page.goto("/teacher")
    await expect(page).toHaveURL(/.*login/)
  })

  test("Displays loading state while classes are being fetched", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-teacher-jwt")
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: TEACHER_USER })
    })
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 600))
      await route.fulfill({ status: 200, json: [] })
    })

    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-loading")).toBeVisible()
  })

  test("Displays error state when class endpoint fails", async ({ page }) => {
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
        status: 500,
        json: { detail: "Internal Server Error" },
      })
    })

    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-error")).toBeVisible({
      timeout: 15000,
    })
    await expect(page.getByText("Không thể tải Dữ liệu Lớp học")).toBeVisible()
    await expect(page.getByRole("button", { name: "Thử lại" })).toBeVisible()
  })

  test("Displays empty state when teacher has no classes assigned", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-teacher-jwt")
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: TEACHER_USER })
    })
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({ status: 200, json: [] })
    })

    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-empty-classes")).toBeVisible()
    await expect(page.getByText("Chưa có Lớp học được phân công")).toBeVisible()
  })
})

test.describe("Teacher Classroom-First Redesign & Secondary Monitoring", () => {
  const mockClassId = "11111111-1111-1111-1111-111111111111"
  const mockAlertId = "44444444-4444-4444-4444-444444444444"

  test.beforeEach(async ({ page }) => {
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
            id: mockClassId,
            name: "Calculus I - Cohort A",
            course_id: "22222222-2222-2222-2222-222222222222",
            course_title: "Calculus I",
            status: "PUBLISHED",
            student_count: 24,
            next_or_active_session: null,
          },
        ],
      })
    })
    await page.route(
      `**/api/v1/teacher/classes/${mockClassId}/dashboard`,
      async (route) => {
        await route.fulfill({
          json: {
            class_id: mockClassId,
            class_name: "Calculus I - Cohort A",
            course_id: "22222222-2222-2222-2222-222222222222",
            course_title: "Calculus I",
            total_students: 24,
            active_students: 20,
            currently_learning_students: 8,
            inactive_students: 4,
            students_requiring_attention: 3,
            average_progress_percent: 68.5,
            average_assessment_score: 79.2,
            average_accuracy_percent: 81.0,
            active_alerts_count: 1,
            critical_alerts_count: 0,
            mastery_distribution: {
              Beginner: 3,
              Intermediate: 15,
              Advanced: 6,
            },
          },
        })
      },
    )
    await page.route("**/api/v1/teacher/alerts*", async (route) => {
      await route.fulfill({
        json: {
          items: [
            {
              id: mockAlertId,
              class_id: mockClassId,
              student_id: "33333333-3333-3333-3333-333333333333",
              student_name: "Jane Doe",
              student_email: "jane@test.com",
              alert_type: "POOR_PERFORMANCE",
              severity: "MEDIUM",
              status: "ACTIVE",
              title: "Alert: Jane Doe",
              message: "Student needs assistance",
              signal_data: null,
              acknowledged_at: null,
              acknowledged_by: null,
              resolved_at: null,
              resolved_by: null,
              resolution_notes: null,
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          ],
          total: 1,
          page: 1,
          page_size: 20,
        },
      })
    })
  })

  test("Renders Minimal Classroom-first header, Online Classroom, My Classes, and hides legacy AI tabs & KPIs", async ({
    page,
  }) => {
    await page.goto("/teacher")

    // Main header & strictly 2 actions
    await expect(
      page.getByRole("heading", { name: "Lớp học của tôi" }),
    ).toBeVisible()
    await expect(
      page.getByText("Quản lý lớp học và tổ chức các buổi học trực tuyến."),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Tạo phòng học", exact: true }),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Tạo lớp học", exact: true }),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Quản lý lớp học" }),
    ).toHaveCount(0)

    // Standalone AI monitoring/analytics/alert tabs must NOT exist
    await expect(
      page.getByRole("tab", { name: /Giám sát trực tiếp/i }),
    ).toHaveCount(0)
    await expect(page.getByRole("tab", { name: /Phân tích/i })).toHaveCount(0)
    await expect(page.getByRole("tab", { name: /Cảnh báo/i })).toHaveCount(0)
    await expect(
      page.getByRole("tab", { name: /Can thiệp hỗ trợ/i }),
    ).toHaveCount(0)

    // My Classes visible & clean
    await expect(page.getByText("Calculus I - Cohort A")).toBeVisible()
    await expect(page.getByText("24 học viên")).toBeVisible()
    await expect(page.getByText("Người học đã ghi danh")).toHaveCount(0)

    // Secondary tabs (Roster, Courses, Assessments) work smoothly
    await page.getByRole("tab", { name: /Danh sách học viên/i }).click()
    await expect(page.getByText(/Tổng số người học/i)).toBeVisible()
    await page.getByRole("tab", { name: /Khóa học & Nội dung/i }).click()
    await page.getByRole("tab", { name: /Ngân hàng Câu hỏi/i }).click()
  })

  test("Quản lý lớp and Tạo lớp học both navigate to Teacher Class Detail view with Quay lại", async ({
    page,
  }) => {
    const newClassId = "55555555-5555-5555-5555-555555555555"
    const classes: Array<Record<string, unknown>> = [
      {
        id: mockClassId,
        name: "Calculus I - Cohort A",
        course_id: "22222222-2222-2222-2222-222222222222",
        course_title: "Calculus I",
        status: "PUBLISHED",
        student_count: 24,
        next_or_active_session: null,
      },
    ]

    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({ json: classes })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      if (route.request().url().endsWith("/classes")) {
        const created = {
          id: newClassId,
          name: "Linear Algebra K26",
          description: "Buổi tối Thứ 3-5",
          course_id: "22222222-2222-2222-2222-222222222222",
          course_title: "Calculus I",
          status: "PUBLISHED",
          student_count: 0,
          next_or_active_session: null,
        }
        classes.push(created)
        await route.fulfill({ status: 201, json: created })
        return
      }
      await route.fulfill({
        json: {
          items: [
            {
              id: "22222222-2222-2222-2222-222222222222",
              title: "Calculus I",
              status: "PUBLISHED",
              creator_id: TEACHER_USER.id,
            },
          ],
          total: 1,
        },
      })
    })
    await page.route("**/api/v1/classes/**", async (route) => {
      await route.fulfill({
        json: {
          id: newClassId,
          name: "Linear Algebra K26",
          course_id: "22222222-2222-2222-2222-222222222222",
          status: "PUBLISHED",
        },
      })
    })
    await page.route(
      `**/api/v1/teacher/classes/${mockClassId}/students*`,
      async (route) => {
        await route.fulfill({
          json: {
            items: [
              {
                student_id: "33333333-3333-3333-3333-333333333333",
                student_name: "Nguyễn Văn An",
                student_email: "an@adaptivelearn.ai",
                learning_status: "LEARNING",
                progress_percent: 75,
                completed_lessons_count: 3,
                total_lessons_count: 4,
                average_score: 8.5,
                accuracy_percent: 85,
                last_activity_at: null,
                monitoring_signal_summary: null,
                active_alerts_count: 0,
              },
            ],
            total: 1,
            page: 1,
            page_size: 6,
          },
        })
      },
    )

    await page.goto("/teacher")
    await page.getByRole("button", { name: "Quản lý lớp" }).first().click()

    const detail = page.getByTestId("teacher-class-detail")
    await expect(detail).toBeVisible()
    await expect(
      detail.getByRole("heading", { name: "Calculus I - Cohort A" }),
    ).toBeVisible()
    await expect(detail.getByText(mockClassId)).toBeVisible()
    await expect(detail.getByText("Nguyễn Văn An")).toBeVisible()

    // Return back to Class & Classroom hub
    await detail.getByRole("button", { name: "Quay lại" }).click()
    await expect(detail).toBeHidden()

    // Creating a new class transitions straight to its Class Detail
    await page.getByRole("button", { name: "Tạo lớp học", exact: true }).click()
    await page.locator("#newClassName").fill("Linear Algebra K26")
    await page.getByRole("button", { name: "Tạo Lớp học", exact: true }).click()

    await expect(detail).toBeVisible()
    await expect(
      detail.getByRole("heading", { name: "Linear Algebra K26" }),
    ).toBeVisible()
  })
})
