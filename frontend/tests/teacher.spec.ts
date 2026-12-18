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
    ).toHaveCount(0)
    await expect(
      page.getByText(
        "Tạo và quản lý nhiều khóa học theo từng môn học, biên soạn bài giảng và xuất bản tới lớp học.",
      ),
    ).toHaveCount(0)
    await expect(
      page.getByRole("button", { name: "Tạo phòng học", exact: true }),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Tạo lớp học", exact: true }),
    ).toBeVisible()
    await expect(page.getByRole("button", { name: "Tạo lớp mới" })).toHaveCount(
      0,
    )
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

    // Single TopNavbar navigation only (duplicate lower tablist removed)
    await expect(page.getByRole("tablist")).toHaveCount(0)
    const topNav = page.getByTestId("top-navbar")
    await topNav.getByRole("link", { name: "Học viên" }).click()
    await expect(page.getByText(/Tổng số người học/i)).toBeVisible()
    await topNav.getByRole("link", { name: "Khóa học" }).click()
    await topNav.getByRole("link", { name: "Đánh giá" }).click()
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

  test("Teacher can create multiple courses across subjects, return to list with preserved filter, edit each course, and isolate non-owners", async ({
    page,
  }) => {
    const coursesStore: Array<Record<string, unknown>> = [
      {
        id: "77777777-7777-4777-8777-777777777771",
        creator_id: "99999999-9999-4999-8999-999999999999",
        title: "Khóa học Giảng viên Khác",
        slug: "other-teacher-course",
        description: "Không thuộc quyền sở hữu",
        status: "PUBLISHED",
        created_at: "2026-11-20T00:00:00Z",
        updated_at: "2026-11-20T00:00:00Z",
      },
    ]

    let activeUser = TEACHER_USER
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: activeUser })
    })
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({ json: [] })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      const req = route.request()
      const url = req.url()
      if (req.method() === "POST" && url.endsWith("/courses")) {
        const body = req.postDataJSON() as {
          title: string
          description?: string | null
        }
        const created = {
          id: `88888888-8888-4888-8888-88888888888${coursesStore.length}`,
          creator_id: activeUser.id,
          title: body.title,
          description: body.description ?? null,
          slug: `course-${coursesStore.length}`,
          status: "DRAFT",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }
        coursesStore.unshift(created)
        await route.fulfill({ status: 201, json: created })
        return
      }
      if (req.method() === "PATCH" && url.includes("/api/v1/courses/")) {
        const id = url.split("/api/v1/courses/")[1].split("?")[0]
        const target = coursesStore.find((c) => c.id === id)
        if (!target) {
          await route.fulfill({ status: 404, json: { detail: "Not found" } })
          return
        }
        if (target.creator_id !== activeUser.id) {
          await route.fulfill({
            status: 403,
            json: { error: { code: "COURSE_ACCESS_DENIED" } },
          })
          return
        }
        const body = req.postDataJSON() as Record<string, unknown>
        Object.assign(target, body, { updated_at: new Date().toISOString() })
        await route.fulfill({ status: 200, json: target })
        return
      }
      const parsedUrl = new URL(url)
      const mineOnly = parsedUrl.searchParams.get("mine_only") === "true"
      const items = mineOnly
        ? coursesStore.filter((c) => c.creator_id === activeUser.id)
        : coursesStore
      await route.fulfill({
        json: {
          items,
          pagination: {
            page: 1,
            page_size: 100,
            total: items.length,
            pages: 1,
          },
        },
      })
    })

    // 1. Even with 0 classes, teacher opens Create Course and creates Course 1
    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-empty-classes")).toBeVisible()
    await page.getByRole("button", { name: "Tạo Khóa học mới" }).click()

    const createView = page.getByTestId("teacher-course-create")
    await expect(createView).toBeVisible()
    await expect(
      createView.getByRole("button", { name: "Quay lại danh sách khóa học" }),
    ).toBeVisible()

    await page.locator("#courseTitle").fill("Toán Rời Rạc")
    await page.locator("#courseDesc").fill("Môn học Nền tảng Toán")
    await createView.getByRole("button", { name: "Lưu khóa học" }).click()

    // 2. Post-create offers all 3 required navigation options
    const successCard = page.getByTestId("course-create-success")
    await expect(successCard).toBeVisible()
    await expect(
      successCard.getByRole("button", { name: "Tiếp tục quản lý khóa học" }),
    ).toBeVisible()
    await expect(
      successCard.getByRole("button", { name: "Quay lại danh sách khóa học" }),
    ).toBeVisible()
    await expect(
      createView.getByRole("button", { name: "Quay lại danh sách khóa học" }),
    ).toHaveCount(1)
    await expect(
      successCard.getByRole("button", { name: "Tạo khóa học khác" }),
    ).toBeVisible()

    // 3. Create Course 2 for a different subject with clean form
    await successCard.getByRole("button", { name: "Tạo khóa học khác" }).click()
    await expect(page.locator("#courseTitle")).toHaveValue("")
    await page.locator("#courseTitle").fill("Cơ sở Dữ liệu")
    await page.locator("#courseDesc").fill("Môn học Hệ quản trị CSDL")
    await createView.getByRole("button", { name: "Lưu khóa học" }).click()
    await expect(successCard).toBeVisible()

    // 4. Return to course list and see both courses independently (and zero other teacher courses)
    await successCard
      .getByRole("button", { name: "Quay lại danh sách khóa học" })
      .click()
    const listView = page.getByTestId("teacher-course-list")
    await expect(listView).toBeVisible()
    await expect(listView.getByText("Toán Rời Rạc")).toBeVisible()
    await expect(listView.getByText("Cơ sở Dữ liệu")).toBeVisible()
    await expect(listView.getByText("Khóa học Giảng viên Khác")).toHaveCount(0)

    // 5. Filter state is preserved when visiting Detail and returning
    const searchBox = listView.getByLabel("Tìm kiếm khóa học")
    await searchBox.fill("Cơ sở")
    await expect(listView.getByText("Toán Rời Rạc")).toHaveCount(0)
    await expect(listView.getByText("Cơ sở Dữ liệu")).toBeVisible()

    await listView.getByRole("button", { name: "Chỉnh sửa" }).first().click()
    const editView = page.getByTestId("teacher-course-edit")
    await expect(editView).toBeVisible()
    await page.locator("#editCourseTitle").fill("Cơ sở Dữ liệu Nâng cao")
    await editView.getByRole("button", { name: "Lưu thay đổi" }).click()

    const detailView = page.getByTestId("teacher-course-detail")
    await expect(detailView).toBeVisible()
    await expect(
      detailView.getByRole("heading", { name: "Cơ sở Dữ liệu Nâng cao" }),
    ).toBeVisible()
    await expect(
      detailView.getByRole("button", { name: "Tải tài liệu lên" }),
    ).toHaveCount(1)
    await expect(
      detailView.getByRole("button", { name: "Đóng", exact: true }),
    ).toHaveCount(0)

    await detailView
      .getByRole("button", { name: "Quay lại danh sách khóa học" })
      .click()
    await expect(listView).toBeVisible()
    await expect(searchBox).toHaveValue("Cơ sở")
    await expect(listView.getByText("Cơ sở Dữ liệu Nâng cao")).toBeVisible()

    // Verify F5 reload preserves course detail view via URL params
    await listView.getByRole("button", { name: "Biên soạn Bài học" }).click()
    await expect(page.getByTestId("teacher-course-detail")).toBeVisible()
    await page.reload()
    await expect(page.getByTestId("teacher-course-detail")).toBeVisible()
    await expect(
      page
        .getByTestId("teacher-course-detail")
        .getByRole("heading", { name: "Cơ sở Dữ liệu Nâng cao" }),
    ).toBeVisible()
    await page
      .getByTestId("teacher-course-detail")
      .getByRole("button", { name: "Quay lại danh sách khóa học" })
      .click()
    await expect(listView).toBeVisible()

    await searchBox.fill("")
    await expect(listView.getByText("Toán Rời Rạc")).toBeVisible()

    // 6. Reloading page persists persisted courses from API & back button returns to Workspace
    await page.reload()
    await expect(page.getByTestId("teacher-course-list")).toBeVisible()
    await expect(page.getByText("Toán Rời Rạc")).toBeVisible()
    await expect(page.getByText("Cơ sở Dữ liệu Nâng cao")).toBeVisible()

    await page
      .getByRole("button", { name: "Quay lại Teacher Workspace" })
      .click()
    await expect(page.getByTestId("teacher-empty-classes")).toHaveCount(0)
    await expect(page.getByText("Khóa/Môn: Toán Rời Rạc")).toBeVisible()
    await expect(
      page.getByText("Khóa/Môn: Cơ sở Dữ liệu Nâng cao"),
    ).toBeVisible()

    // 7. Another USER does not see TEACHER_USER's courses and cannot open edit view for them
    const firstCourseId = String(coursesStore[0]?.id || "")
    activeUser = {
      ...TEACHER_USER,
      id: "aaaaaaaa-0000-4000-8000-000000000009",
      email: "other-teacher@adaptivelearn.ai",
    }
    await page.goto("/teacher?tab=courses")
    await expect(page.getByText("Toán Rời Rạc")).toHaveCount(0)
    await expect(page.getByText("Cơ sở Dữ liệu Nâng cao")).toHaveCount(0)

    await page.goto(`/teacher?tab=courses&view=edit&courseId=${firstCourseId}`)
    await expect(
      page.getByTestId("teacher-course-edit-unavailable"),
    ).toBeVisible()
    await expect(page.getByTestId("teacher-course-edit")).toHaveCount(0)
  })

  test("Groups classes by course, views students per class, avoids Sparkles in Question Bank, and scans/imports questions per subject", async ({
    page,
  }) => {
    const courseAId = "aaaa1111-1111-4111-8111-111111111111"
    const courseBId = "bbbb2222-2222-4222-8222-222222222222"
    const classAId = "cccc1111-1111-4111-8111-111111111111"
    const classBId = "dddd2222-2222-4222-8222-222222222222"

    const questionBankByCourse: Record<
      string,
      Array<Record<string, unknown>>
    > = {
      [courseAId]: [],
      [courseBId]: [],
    }
    let lastScanCourseId = ""
    let lastBulkCourseId = ""
    let lastAssessmentPatchedStatus = ""
    const assessmentsStore: Array<Record<string, unknown>> = []

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-teacher-jwt")
    })
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: TEACHER_USER })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: [
            {
              id: courseAId,
              creator_id: TEACHER_USER.id,
              title: "Toán Rời Rạc",
              description: "Đồ thị và logic",
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
            },
            {
              id: courseBId,
              creator_id: TEACHER_USER.id,
              title: "Cơ sở Dữ liệu",
              description: "SQL và thiết kế lược đồ",
              status: "PUBLISHED",
              created_at: "2026-10-02T00:00:00Z",
              updated_at: "2026-10-02T00:00:00Z",
            },
          ],
          total: 2,
        },
      })
    })
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        json: [
          {
            id: classAId,
            name: "Lớp Toán A1",
            course_id: courseAId,
            course_title: "Toán Rời Rạc",
            status: "PUBLISHED",
            student_count: 1,
            next_or_active_session: null,
          },
          {
            id: classBId,
            name: "Lớp CSDL B1",
            course_id: courseBId,
            course_title: "Cơ sở Dữ liệu",
            status: "PUBLISHED",
            student_count: 1,
            next_or_active_session: null,
          },
        ],
      })
    })
    await page.route("**/api/v1/teacher/classes/*/students*", async (route) => {
      const url = route.request().url()
      if (url.includes(classBId)) {
        await route.fulfill({
          json: {
            items: [
              {
                student_id: "stu-b1",
                student_name: "Nguyễn Văn Bình",
                student_email: "binh@adaptivelearn.ai",
                progress_percent: 82,
                mastery_level: "INTERMEDIATE",
                is_currently_learning: true,
                last_activity_at: new Date().toISOString(),
                active_alerts_count: 0,
              },
            ],
            total: 1,
            page: 1,
            page_size: 20,
          },
        })
        return
      }
      await route.fulfill({
        json: {
          items: [
            {
              student_id: "stu-a1",
              student_name: "Trần Thị An",
              student_email: "an@adaptivelearn.ai",
              progress_percent: 75,
              mastery_level: "BEGINNER",
              is_currently_learning: false,
              last_activity_at: new Date().toISOString(),
              active_alerts_count: 0,
            },
          ],
          total: 1,
          page: 1,
          page_size: 20,
        },
      })
    })
    await page.route("**/api/v1/questions/course/**", async (route) => {
      const url = route.request().url()
      const courseId = url.includes(courseBId) ? courseBId : courseAId
      if (url.includes("/scan") && route.request().method() === "POST") {
        lastScanCourseId = courseId
        await route.fulfill({
          json: {
            filename: "ngan-hang-csdl.txt",
            extracted_chars: 120,
            warnings: [],
            questions: [
              {
                index: 1,
                question_text: "Khóa chính (Primary Key) có tính chất nào?",
                question_type: "SINGLE_CHOICE",
                difficulty: "EASY",
                explanation: null,
                points: 1.0,
                options: [
                  {
                    option_text: "Duy nhất và không NULL",
                    position: 1,
                    is_correct: true,
                  },
                  {
                    option_text: "Cho phép trùng lặp",
                    position: 2,
                    is_correct: false,
                  },
                ],
                warnings: [],
              },
              {
                index: 2,
                question_text: "Lệnh SQL nào dùng để truy vấn dữ liệu?",
                question_type: "SINGLE_CHOICE",
                difficulty: "EASY",
                explanation: null,
                points: 1.0,
                options: [
                  { option_text: "SELECT", position: 1, is_correct: true },
                  { option_text: "DROP", position: 2, is_correct: false },
                ],
                warnings: [],
              },
            ],
          },
        })
        return
      }
      if (url.includes("/bulk") && route.request().method() === "POST") {
        lastBulkCourseId = courseId
        const body = route.request().postDataJSON() as {
          questions: Array<Record<string, unknown>>
        }
        const created = body.questions.map((q, idx) => ({
          id: `q-imported-${idx + 1}`,
          course_id: courseId,
          creator_id: TEACHER_USER.id,
          question_text: q.question_text,
          question_type: q.question_type,
          difficulty: q.difficulty,
          points: q.points ?? 1.0,
          options: q.options,
        }))
        questionBankByCourse[courseId] = [
          ...created,
          ...(questionBankByCourse[courseId] ?? []),
        ]
        await route.fulfill({
          status: 201,
          json: { created_count: created.length, items: created },
        })
        return
      }

      const items = questionBankByCourse[courseId] ?? []
      await route.fulfill({
        json: {
          items,
          pagination: { page: 1, page_size: 100, total: items.length },
        },
      })
    })
    await page.route("**/api/v1/assessments**", async (route) => {
      const url = route.request().url()
      const method = route.request().method()
      if (url.endsWith("/questions") && method === "POST") {
        await route.fulfill({
          status: 201,
          json: {
            id: "aq-imported-1",
            assessment_id: "ass-csdl-1",
            question_id: "q-imported-1",
            position: 1,
            points: 1.0,
          },
        })
        return
      }
      if (method === "POST" && url.endsWith("/assessments")) {
        const body = route.request().postDataJSON() as Record<string, unknown>
        const created = {
          id: "ass-csdl-1",
          course_id: body.course_id,
          class_id: body.class_id,
          creator_id: TEACHER_USER.id,
          title: String(body.title),
          assessment_type: String(body.assessment_type ?? "QUIZ"),
          status: "DRAFT",
          time_limit_minutes: body.time_limit_minutes ?? 30,
          max_attempts: 1,
          passing_score_percentage: body.passing_score_percentage ?? 60,
          require_camera: Boolean(body.require_camera),
          prevent_tab_switch: Boolean(body.prevent_tab_switch),
        }
        assessmentsStore.unshift(created)
        await route.fulfill({ status: 201, json: created })
        return
      }
      if (method === "PATCH" && url.includes("/assessments/ass-csdl-1")) {
        const body = route.request().postDataJSON() as { status?: string }
        lastAssessmentPatchedStatus = body.status ?? ""
        if (assessmentsStore[0] && body.status) {
          assessmentsStore[0].status = body.status
        }
        await route.fulfill({ status: 200, json: assessmentsStore[0] })
        return
      }
      await route.fulfill({
        json: {
          items: assessmentsStore,
          total: assessmentsStore.length,
        },
      })
    })

    await page.goto("/teacher")

    // 1. Classes grouped and filterable by course/subject
    const groupA = page.getByTestId(`course-class-group-${courseAId}`)
    const groupB = page.getByTestId(`course-class-group-${courseBId}`)
    await expect(groupA).toBeVisible()
    await expect(groupB).toBeVisible()
    await expect(groupA.getByText("Khóa/Môn: Toán Rời Rạc")).toBeVisible()
    await expect(groupB.getByText("Khóa/Môn: Cơ sở Dữ liệu")).toBeVisible()

    await page.getByLabel("Lọc lớp theo khóa học").click()
    await page.getByRole("option", { name: /Cơ sở Dữ liệu/i }).click()
    await expect(groupA).toHaveCount(0)
    await expect(groupB).toBeVisible()

    // 2. View students per class via quick "Học viên" button and switcher
    await groupB.getByRole("button", { name: "Học viên" }).click()
    await expect(
      page.getByRole("heading", { name: /Học viên lớp: Lớp CSDL B1/i }),
    ).toBeVisible()
    await expect(page.getByText("Nguyễn Văn Bình")).toBeVisible()
    await expect(page.getByText("Trần Thị An")).toHaveCount(0)

    const switcher = page.getByRole("group", { name: "Chuyển nhanh theo lớp" })
    await switcher.getByRole("button", { name: /Lớp Toán A1/i }).click()
    await expect(
      page.getByRole("heading", { name: /Học viên lớp: Lớp Toán A1/i }),
    ).toBeVisible()
    await expect(page.getByText("Trần Thị An")).toBeVisible()

    // Switch back to Lớp CSDL B1 (courseBId) before opening Đánh giá
    await switcher.getByRole("button", { name: /Lớp CSDL B1/i }).click()

    // 3. Simplified Assessment Creator has zero Sparkles icons, zero Draft/Publish buttons, imports bold-answered file & creates assessment
    const qbLink = page
      .getByTestId("top-navbar")
      .getByRole("link", { name: "Đánh giá" })
    await expect(qbLink.locator("svg.lucide-sparkles")).toHaveCount(0)
    await qbLink.click()

    await expect(
      page
        .getByRole("heading", { name: /Tạo bài kiểm tra/i })
        .locator("svg.lucide-sparkles"),
    ).toHaveCount(0)
    await expect(page.getByRole("button", { name: /Xuất bản/i })).toHaveCount(0)
    await expect(
      page.getByRole("button", { name: /Chuyển nháp/i }),
    ).toHaveCount(0)

    await page.locator("#assessment-title-input").fill("Kiểm tra CSDL #1")
    await page.getByRole("tab", { name: /Import từ file câu hỏi/i }).click()

    await page.getByTestId("question-import-file-input").setInputFiles({
      name: "ngan-hang-csdl.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(
        "1. Khóa chính (Primary Key) có tính chất nào?\n**A. Duy nhất và không NULL**\nB. Cho phép trùng lặp",
      ),
    })
    await expect.poll(() => lastScanCourseId).toBe(courseBId)

    const previewList = page.getByTestId("scanned-questions-preview")
    await expect(previewList).toBeVisible()
    await expect(
      previewList.getByTestId("scanned-question-1").getByRole("textbox"),
    ).toHaveValue("Khóa chính (Primary Key) có tính chất nào?")

    await page.getByTestId("add-scanned-questions-btn").click()
    await expect(page.getByTestId("staged-questions-list")).toContainText(
      "Khóa chính (Primary Key) có tính chất nào?",
    )
    await expect(page.getByTestId("staged-questions-list")).toContainText(
      "Lệnh SQL nào dùng để truy vấn dữ liệu?",
    )

    await page.getByTestId("create-assessment-submit-btn").click()
    await expect.poll(() => lastBulkCourseId).toBe(courseBId)
    await expect.poll(() => lastAssessmentPatchedStatus).toBe("PUBLISHED")
    await expect(
      page.getByTestId("class-assessment-card-ass-csdl-1"),
    ).toContainText("Kiểm tra CSDL #1")
  })

  test("Teacher can delete a class and delete a course with confirmation dialogs", async ({
    page,
  }) => {
    const courseId = "eeee1111-1111-4111-8111-111111111111"
    const classKeepId = "ffff1111-1111-4111-8111-111111111111"
    const classDelId = "ffff2222-2222-4222-8222-222222222222"

    let coursesStore: Array<Record<string, unknown>> = [
      {
        id: courseId,
        creator_id: TEACHER_USER.id,
        title: "Mạng Máy Tính",
        description: "TCP/IP và định tuyến",
        status: "PUBLISHED",
        created_at: "2026-10-01T00:00:00Z",
        updated_at: "2026-10-01T00:00:00Z",
      },
    ]
    let classesStore: Array<Record<string, unknown>> = [
      {
        id: classKeepId,
        name: "Mạng K24-A",
        course_id: courseId,
        course_title: "Mạng Máy Tính",
        status: "PUBLISHED",
        student_count: 10,
        next_or_active_session: null,
      },
      {
        id: classDelId,
        name: "Mạng K24-B",
        course_id: courseId,
        course_title: "Mạng Máy Tính",
        status: "DRAFT",
        student_count: 0,
        next_or_active_session: null,
      },
    ]
    let deletedClassId = ""
    let deletedCourseId = ""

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
      await route.fulfill({ json: classesStore })
    })
    await page.route("**/api/v1/classes/*", async (route) => {
      const req = route.request()
      if (req.method() === "DELETE") {
        const id = req.url().split("/").pop() || ""
        deletedClassId = id
        classesStore = classesStore.filter((c) => c.id !== id)
        await route.fulfill({ status: 204, body: "" })
        return
      }
      await route.fulfill({ json: {} })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      const req = route.request()
      if (req.method() === "DELETE") {
        const id = req.url().split("/").pop() || ""
        deletedCourseId = id
        coursesStore = coursesStore.filter((c) => c.id !== id)
        classesStore = classesStore.filter((c) => c.course_id !== id)
        await route.fulfill({ status: 204, body: "" })
        return
      }
      await route.fulfill({
        json: { items: coursesStore, total: coursesStore.length },
      })
    })

    await page.goto("/teacher")
    await expect(
      page.getByTestId(`teacher-class-card-${classDelId}`),
    ).toBeVisible()

    // 1. Delete class K24-B
    await page.getByRole("button", { name: "Xóa lớp Mạng K24-B" }).click()
    const delClassDialog = page.getByRole("dialog", {
      name: "Xác nhận xóa lớp học",
    })
    await expect(delClassDialog).toBeVisible()
    await delClassDialog
      .getByRole("button", { name: "Xác nhận xóa lớp" })
      .click()

    await expect.poll(() => deletedClassId).toBe(classDelId)
    await expect(
      page.getByTestId(`teacher-class-card-${classDelId}`),
    ).toHaveCount(0)
    await expect(
      page.getByTestId(`teacher-class-card-${classKeepId}`),
    ).toBeVisible()

    // 2. Switch to Courses view and delete course "Mạng Máy Tính"
    await page
      .getByTestId("top-navbar")
      .getByRole("link", { name: "Khóa học" })
      .click()
    await expect(page.getByText("Mạng Máy Tính")).toBeVisible()
    await page
      .getByRole("button", { name: "Xóa khóa học Mạng Máy Tính" })
      .click()
    const delCourseDialog = page.getByRole("dialog", {
      name: "Xác nhận xóa khóa học",
    })
    await expect(delCourseDialog).toBeVisible()
    await delCourseDialog
      .getByRole("button", { name: "Xác nhận xóa khóa học" })
      .click()

    await expect.poll(() => deletedCourseId).toBe(courseId)
    await expect(page.getByText("Bạn chưa có khóa học nào")).toBeVisible()
  })

  test("When courses already exist (e.g. Giải tích), hides empty-state redundant buttons and displays each course with its classes", async ({
    page,
  }) => {
    const courseCalcId = "aaaa0001-1111-4111-8111-111111111111"
    const courseAlgId = "bbbb0002-2222-4222-8222-222222222222"
    const createdClassId = "cccc0003-3333-4333-8333-333333333333"

    const coursesStore = [
      {
        id: courseCalcId,
        creator_id: TEACHER_USER.id,
        title: "Giải tích",
        description: "Giải tích hàm một biến",
        status: "PUBLISHED",
        created_at: "2026-12-01T00:00:00Z",
        updated_at: "2026-12-01T00:00:00Z",
      },
    ]
    const classesStore: Array<Record<string, unknown>> = []

    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({ json: classesStore })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      const req = route.request()
      if (req.method() === "POST" && req.url().endsWith("/courses")) {
        const body = req.postDataJSON() as {
          title: string
          description?: string | null
        }
        const createdCourse = {
          id: courseAlgId,
          creator_id: TEACHER_USER.id,
          title: body.title,
          description: body.description ?? null,
          status: "PUBLISHED",
          created_at: "2026-12-02T00:00:00Z",
          updated_at: "2026-12-02T00:00:00Z",
        }
        coursesStore.push(createdCourse)
        await route.fulfill({ status: 201, json: createdCourse })
        return
      }
      if (req.method() === "PATCH" && req.url().includes("/api/v1/courses/")) {
        const target = coursesStore.find((c) => req.url().includes(c.id))
        await route.fulfill({
          status: 200,
          json: { ...(target ?? coursesStore[0]), status: "PUBLISHED" },
        })
        return
      }
      if (req.method() === "POST" && req.url().endsWith("/classes")) {
        const body = req.postDataJSON() as {
          name: string
          description?: string | null
        }
        const created = {
          id: createdClassId,
          name: body.name,
          description: body.description ?? null,
          course_id: courseCalcId,
          course_title: "Giải tích",
          status: "PUBLISHED",
          student_count: 0,
          next_or_active_session: null,
        }
        classesStore.push(created)
        await route.fulfill({ status: 201, json: created })
        return
      }
      await route.fulfill({
        json: {
          items: coursesStore,
          pagination: {
            page: 1,
            page_size: 100,
            total: coursesStore.length,
            pages: 1,
          },
        },
      })
    })
    await page.route("**/api/v1/classes/**", async (route) => {
      await route.fulfill({
        json: {
          id: createdClassId,
          name: "Giải tích - Lớp 1",
          course_id: courseCalcId,
          status: "PUBLISHED",
        },
      })
    })

    await page.goto("/teacher")

    // 1. Existing course "Giải tích" (0 classes) shows course group directly, NOT empty-state redundant buttons
    await expect(page.getByTestId("teacher-empty-classes")).toHaveCount(0)
    await expect(page.getByText("Chưa có Lớp học được phân công")).toHaveCount(
      0,
    )
    await expect(
      page.getByRole("button", { name: /Tạo Lớp học mới/i }),
    ).toHaveCount(0)
    await expect(
      page.getByRole("button", { name: /Tạo Khóa học mới/i }),
    ).toHaveCount(0)
    await expect(
      page.getByRole("button", { name: "Tạo phòng học", exact: true }),
    ).toHaveCount(0)
    await expect(
      page.getByRole("button", { name: "Tạo lớp học", exact: true }),
    ).toHaveCount(1)

    const calcGroup = page.getByTestId(`course-class-group-${courseCalcId}`)
    await expect(calcGroup).toBeVisible()
    await expect(calcGroup.getByText("Khóa/Môn: Giải tích")).toBeVisible()
    await expect(calcGroup.getByText("Đã xuất bản")).toBeVisible()
    await expect(calcGroup.getByText("0 lớp")).toBeVisible()
    await expect(
      calcGroup.getByText("Chưa có lớp học nào thuộc khóa Giải tích"),
    ).toBeVisible()

    // 2. Create class for "Giải tích" -> return to hub -> shows "Giải tích" with its class
    await page.getByRole("button", { name: "Tạo lớp học", exact: true }).click()
    await page.locator("#newClassName").fill("Giải tích - Lớp 1")
    await page.getByRole("button", { name: "Tạo Lớp học", exact: true }).click()

    const detail = page.getByTestId("teacher-class-detail")
    await expect(detail).toBeVisible()
    await detail.getByRole("button", { name: "Quay lại" }).click()

    await expect(
      calcGroup.getByTestId(`teacher-class-card-${createdClassId}`),
    ).toBeVisible()
    await expect(calcGroup.getByText("Giải tích - Lớp 1")).toBeVisible()
    await expect(calcGroup.getByText("1 lớp")).toBeVisible()

    // 3. Create a second course ("Đại số Tuyến tính") and return to Classroom view -> both courses show with their classes
    await page
      .getByTestId("top-navbar")
      .getByRole("link", { name: "Khóa học" })
      .click()
    await page.getByRole("button", { name: "Tạo khóa học" }).click()
    await page.locator("#courseTitle").fill("Đại số Tuyến tính")
    await page
      .getByTestId("teacher-course-create")
      .getByRole("button", { name: "Lưu khóa học" })
      .click()
    await page
      .getByTestId("top-navbar")
      .getByRole("link", { name: "Tổng quan giảng dạy" })
      .click()

    const algGroup = page.getByTestId(`course-class-group-${courseAlgId}`)
    await expect(algGroup).toBeVisible()
    await expect(
      algGroup.getByText("Khóa/Môn: Đại số Tuyến tính"),
    ).toBeVisible()
    await expect(algGroup.getByText("0 lớp")).toBeVisible()
    await expect(
      algGroup.getByRole("button", { name: "Mở lớp cho khóa này" }),
    ).toBeVisible()
  })

  test("Course syllabus back navigation returns Teacher to Courses list or course detail instead of Dashboard", async ({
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
    await page.route("**/api/v1/courses**", async (route) => {
      if (route.request().url().endsWith(`/courses/${courseId}`)) {
        await route.fulfill({ json: courseItem })
        return
      }
      await route.fulfill({
        json: {
          items: [courseItem],
          pagination: { page: 1, page_size: 100, total: 1, pages: 1 },
        },
      })
    })

    // 1. Visiting syllabus directly as TEACHER returns to /teacher?tab=courses
    await page.goto(`/courses/${courseId}`)
    const backToCourses = page.getByRole("link", {
      name: "Quay lại khóa học & lớp học",
    })
    await expect(backToCourses).toBeVisible()
    await backToCourses.click()
    await expect(page).toHaveURL(/\/teacher\?tab=courses/)
    await expect(page.getByTestId("teacher-course-list")).toBeVisible()

    // 2. Visiting syllabus from course detail returns to /teacher?tab=courses&view=detail
    await page.goto(`/courses/${courseId}?from=teacher-detail`)
    const backToDetail = page.getByRole("link", {
      name: "Quay lại chi tiết khóa học",
    })
    await expect(backToDetail).toBeVisible()
    await backToDetail.click()
    await expect(page).toHaveURL(
      new RegExp(`/teacher\\?tab=courses&view=detail&courseId=${courseId}`),
    )
    await expect(page.getByTestId("teacher-course-detail")).toBeVisible()
  })
})
