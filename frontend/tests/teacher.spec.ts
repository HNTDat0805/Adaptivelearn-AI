import { expect, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const TEACHER_USER = {
  id: "11111111-1111-4111-8111-111111111111",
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
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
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
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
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

  test("Renders Class-only Teacher Dashboard without Course links or grouping", async ({
    page,
  }) => {
    await page.goto("/teacher")

    await expect(
      page.getByRole("heading", { name: "Lớp học của tôi", exact: true }),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Tạo phòng học", exact: true }),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Tạo lớp học", exact: true }),
    ).toBeVisible()

    // No standalone legacy tabs or Course navigation links
    await expect(
      page.getByRole("tab", { name: /Giám sát trực tiếp/i }),
    ).toHaveCount(0)
    await expect(page.getByRole("tab", { name: /Phân tích/i })).toHaveCount(0)
    await expect(page.getByRole("tablist")).toHaveCount(0)

    const topNav = page.getByTestId("top-navbar")
    await expect(
      topNav.getByRole("link", { name: "Lớp học của tôi" }),
    ).toBeVisible()
    await expect(topNav.getByRole("link", { name: "Khóa học" })).toHaveCount(0)

    // Flat class card grid with quick class-scoped actions
    await expect(
      page.getByRole("heading", { name: "Calculus I - Cohort A" }),
    ).toBeVisible()
    await expect(page.getByText("24 học viên")).toBeVisible()
    await expect(
      page.locator('[data-testid^="course-class-group-"]'),
    ).toHaveCount(0)

    const classCard = page
      .locator('[data-testid^="teacher-class-card-"]')
      .first()
    await expect(
      classCard.getByRole("button", { name: "Đề cương" }),
    ).toBeVisible()
    await expect(
      classCard.getByRole("button", { name: "Bài kiểm tra" }),
    ).toBeVisible()
    await expect(
      classCard.getByRole("button", { name: "Học viên" }),
    ).toBeVisible()
    await expect(
      classCard.getByRole("button", { name: "Quản lý lớp" }),
    ).toBeVisible()

    await topNav.getByRole("link", { name: "Học viên" }).click()
    await expect(page.getByText(/Tổng số người học/i)).toBeVisible()
    await topNav.getByRole("link", { name: "Đánh giá" }).click()
    await expect(
      page.getByRole("heading", { name: "Tạo bài kiểm tra" }),
    ).toBeVisible()
  })

  test("Direct class creation silently provisions backing course and navigates to Class Detail with Quay lại", async ({
    page,
  }) => {
    const class1Id = "11111111-1111-4111-8111-111111111111"
    const createdCourseId = "44444444-4444-4444-8444-444444444444"
    const createdClassId = "33333333-3333-4333-8333-333333333333"
    let courseCreatedPayload: Record<string, unknown> | null = null
    let classCreatedPayload: Record<string, unknown> | null = null

    const classesStore = [
      {
        id: class1Id,
        name: "Calculus I - Cohort A",
        course_id: "22222222-2222-4222-8222-222222222222",
        course_title: "Calculus I",
        status: "PUBLISHED",
        student_count: 24,
        next_or_active_session: null,
      },
    ]

    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({ json: classesStore })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      const req = route.request()
      if (req.method() === "POST" && req.url().endsWith("/courses")) {
        courseCreatedPayload = req.postDataJSON() as Record<string, unknown>
        await route.fulfill({
          status: 201,
          json: {
            id: createdCourseId,
            title: courseCreatedPayload.title,
            description: courseCreatedPayload.description ?? null,
            status: "DRAFT",
          },
        })
        return
      }
      if (
        req.method() === "PATCH" &&
        req.url().includes(`/courses/${createdCourseId}`)
      ) {
        await route.fulfill({
          json: { id: createdCourseId, status: "PUBLISHED" },
        })
        return
      }
      if (req.method() === "POST" && req.url().includes("/classes")) {
        classCreatedPayload = req.postDataJSON() as Record<string, unknown>
        const created = {
          id: createdClassId,
          name: String(classCreatedPayload.name || ""),
          description: classCreatedPayload.description ?? null,
          course_id: createdCourseId,
          course_title: String(classCreatedPayload.name || ""),
          status: "PUBLISHED",
          student_count: 0,
          next_or_active_session: null,
        }
        classesStore.push(created)
        await route.fulfill({ status: 201, json: created })
        return
      }
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/classes/**", async (route) => {
      await route.fulfill({
        json: { id: createdClassId, status: "PUBLISHED" },
      })
    })

    await page.goto("/teacher")

    // Open Manage Class detail and return cleanly
    await page.getByRole("button", { name: "Quản lý lớp" }).click()
    const detail = page.getByTestId("teacher-class-detail")
    await expect(detail).toBeVisible()
    await expect(detail.getByText("Calculus I - Cohort A")).toBeVisible()
    await expect(
      detail.getByRole("button", { name: "Đề cương & Bài giảng" }),
    ).toBeVisible()
    await expect(
      detail.getByRole("button", { name: "Bài kiểm tra" }),
    ).toBeVisible()
    await detail.getByRole("button", { name: "Quay lại" }).click()
    await expect(detail).toBeHidden()

    // Direct Create Class dialog has NO Course selection dropdown
    await page.getByRole("button", { name: "Tạo lớp học", exact: true }).click()
    await expect(page.getByText("Khóa học Liên kết")).toHaveCount(0)
    await page.locator("#newClassName").fill("Giải tích 23DTHD2")
    await page.locator("#newClassDesc").fill("Lớp sáng thứ 3")
    await page.getByRole("button", { name: "Tạo Lớp học", exact: true }).click()

    await expect
      .poll(() => courseCreatedPayload?.title)
      .toBe("Giải tích 23DTHD2")
    await expect.poll(() => classCreatedPayload?.name).toBe("Giải tích 23DTHD2")
    await expect(detail).toBeVisible()
    await expect(detail.getByText("Giải tích 23DTHD2")).toBeVisible()
    await detail.getByRole("button", { name: "Quay lại" }).click()
    await expect(
      page.getByTestId(`teacher-class-card-${createdClassId}`),
    ).toBeVisible()
  })

  test("Class-scoped Đề cương, Bài kiểm tra import, and Delete class confirmation work smoothly", async ({
    page,
  }) => {
    const courseId = "22222222-2222-4222-8222-222222222222"
    const classId = "11111111-1111-4111-8111-111111111111"
    let classesStore = [
      {
        id: classId,
        name: "Mạng Máy Tính - K24",
        course_id: courseId,
        course_title: "Mạng Máy Tính",
        status: "PUBLISHED",
        student_count: 15,
        next_or_active_session: null,
      },
    ]
    let deletedClassId: string | null = null

    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({ json: classesStore })
    })
    await page.route(`**/api/v1/classes/${classId}`, async (route) => {
      if (route.request().method() === "DELETE") {
        deletedClassId = classId
        classesStore = []
        await route.fulfill({ status: 204 })
        return
      }
      await route.fulfill({ json: classesStore[0] ?? {} })
    })
    await page.route(
      `**/api/v1/courses/${courseId}/lessons**`,
      async (route) => {
        await route.fulfill({ json: { items: [], total: 0 } })
      },
    )

    await page.goto("/teacher")

    // Open class syllabus directly
    const classCard = page.getByTestId(`teacher-class-card-${classId}`)
    await classCard.getByRole("button", { name: "Đề cương" }).click()
    await expect(page.getByTestId("teacher-class-syllabus")).toBeVisible()
    await expect(
      page.getByText("Biên soạn Đề cương & Tài liệu: Mạng Máy Tính - K24"),
    ).toBeVisible()
    await page.getByRole("button", { name: "Quay lại lớp học của tôi" }).click()
    await expect(classCard).toBeVisible()

    // Delete class with confirmation dialog
    await page
      .getByRole("button", { name: "Xóa lớp Mạng Máy Tính - K24" })
      .click()
    const delDialog = page.getByRole("dialog", { name: "Xác nhận xóa lớp học" })
    await expect(delDialog).toBeVisible()
    await delDialog.getByRole("button", { name: "Xác nhận xóa lớp" }).click()
    await expect.poll(() => deletedClassId).toBe(classId)
    await expect(page.getByTestId("teacher-empty-classes")).toBeVisible()
  })

  test("Direct-URL course syllabus back navigation safely returns Teacher to Class Dashboard", async ({
    page,
  }) => {
    const courseId = "aaaa1111-1111-4111-8111-111111111111"
    const courseItem = {
      id: courseId,
      creator_id: TEACHER_USER.id,
      title: "Giải tích",
      description: "Giải tích hàm một biến",
      status: "PUBLISHED",
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    }

    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({ json: [] })
    })
    await page.route(`**/api/v1/courses/${courseId}`, async (route) => {
      await route.fulfill({ json: courseItem })
    })
    await page.route(`**/api/v1/courses/${courseId}/classes`, async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route(
      `**/api/v1/courses/${courseId}/lessons**`,
      async (route) => {
        await route.fulfill({ json: { items: [], total: 0 } })
      },
    )

    await page.goto(`/courses/${courseId}`)
    const backLink = page.getByRole("link", {
      name: "Quay lại lớp học của tôi",
    })
    await expect(backLink).toBeVisible()
    await backLink.click()
    await expect(page).toHaveURL(/\/teacher\?tab=classroom/)
    await expect(page.getByRole("link", { name: /Xem Đề cương/i })).toHaveCount(
      0,
    )
  })
})
