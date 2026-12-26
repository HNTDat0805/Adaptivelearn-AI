import { expect, test } from "@playwright/test"

const USER_PROFILE = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "learner@adaptivelearn.ai",
  full_name: "Nguyễn Văn A",
  roles: ["STUDENT"],
  permissions: [
    "profile:read",
    "profile:update",
    "course:read",
    "lesson:read",
    "assessment:read",
    "assessment:submit",
  ],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

const COURSE_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
const CLASS_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
const LESSON_1_ID = "cccccccc-cccc-4ccc-8ccc-ccccccccccc1"
const LESSON_2_ID = "cccccccc-cccc-4ccc-8ccc-ccccccccccc2"
const DOC_1_ID = "dddddddd-dddd-4ddd-8ddd-ddddddddddd1"

test.describe("Nested Courses Routing, Progress & Document Download", () => {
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

    await page.route("**/api/v1/student/courses**", async (route) => {
      await route.fulfill({
        json: [
          {
            course_id: COURSE_ID,
            course_title: "Toán Rời Rạc Ứng Dụng",
            course_description: "Khóa học nền tảng thuật toán",
            class_id: CLASS_ID,
            class_name: "Lớp K1",
            total_lessons: 2,
            completed_lessons: 1,
            progress_percentage: 50,
            last_accessed_lesson_id: LESSON_2_ID,
          },
        ],
      })
    })

    await page.route("**/api/v1/classes/enrollments/me**", async (route) => {
      await route.fulfill({
        json: {
          items: [
            {
              id: "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
              student_id: USER_PROFILE.id,
              class_id: CLASS_ID,
              status: "ACTIVE",
              enrolled_at: "2026-10-01T00:00:00Z",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 20, total: 1, pages: 1 },
        },
      })
    })

    await page.route(`**/api/v1/courses/${COURSE_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: COURSE_ID,
          title: "Toán Rời Rạc Ứng Dụng",
          slug: "toan-roi-rac",
          description: "Khóa học nền tảng thuật toán",
          creator_id: "22222222-2222-4222-8222-222222222222",
          status: "PUBLISHED",
          created_at: "2026-10-01T00:00:00Z",
          updated_at: "2026-10-01T00:00:00Z",
        },
      })
    })

    await page.route(
      `**/api/v1/courses/${COURSE_ID}/classes`,
      async (route) => {
        await route.fulfill({
          json: {
            items: [
              {
                id: CLASS_ID,
                course_id: COURSE_ID,
                teacher_id: "22222222-2222-4222-8222-222222222222",
                name: "Lớp K1",
                description: "Lớp chuẩn",
                status: "PUBLISHED",
                created_at: "2026-10-01T00:00:00Z",
                updated_at: "2026-10-01T00:00:00Z",
              },
            ],
            pagination: { page: 1, page_size: 20, total: 1, pages: 1 },
          },
        })
      },
    )

    await page.route(
      `**/api/v1/courses/${COURSE_ID}/lessons`,
      async (route) => {
        await route.fulfill({
          json: {
            items: [
              {
                id: LESSON_1_ID,
                course_id: COURSE_ID,
                title: "Bài 1: Logic Mệnh Đề",
                description: "Cơ bản",
                position: 1,
                status: "PUBLISHED",
                created_at: "2026-10-01T00:00:00Z",
                updated_at: "2026-10-01T00:00:00Z",
              },
              {
                id: LESSON_2_ID,
                course_id: COURSE_ID,
                title: "Bài 2: Đồ Thị & Cây",
                description: "Nâng cao",
                position: 2,
                status: "PUBLISHED",
                created_at: "2026-10-01T00:00:00Z",
                updated_at: "2026-10-01T00:00:00Z",
              },
            ],
            pagination: { page: 1, page_size: 20, total: 2, pages: 1 },
          },
        })
      },
    )

    await page.route(
      `**/api/v1/courses/${COURSE_ID}/progress`,
      async (route) => {
        // Deliberately mark lesson 2 (out-of-order) complete to prove ID-based mapping works
        await route.fulfill({
          json: {
            course_id: COURSE_ID,
            total_lessons: 2,
            completed_lessons: 1,
            progress_percentage: 50,
            completed_lesson_ids: [LESSON_2_ID],
            last_accessed_lesson_id: LESSON_2_ID,
            next_lesson_id: LESSON_1_ID,
          },
        })
      },
    )

    await page.route(`**/api/v1/lessons/${LESSON_1_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: LESSON_1_ID,
          course_id: COURSE_ID,
          title: "Bài 1: Logic Mệnh Đề",
          description: "Nội dung chi tiết logic mệnh đề.",
          position: 1,
          status: "PUBLISHED",
          created_at: "2026-10-01T00:00:00Z",
          updated_at: "2026-10-01T00:00:00Z",
          videos: [],
          documents: [
            {
              id: DOC_1_ID,
              lesson_id: LESSON_1_ID,
              title: "Giáo trình Logic PDF",
              description: null,
              storage_path: "courses/docs/logic.pdf",
              file_name: "logic.pdf",
              mime_type: "application/pdf",
              file_size: 1024,
              position: 1,
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
              access_url: `/api/v1/documents/${DOC_1_ID}/download`,
            },
          ],
          is_completed: false,
          last_accessed_at: null,
        },
      })
    })
  })

  test("renders course detail and lesson detail via nested /courses routes with ID-based progress and authenticated download", async ({
    page,
  }) => {
    let downloadAuthHeader: string | undefined
    await page.route(
      `**/api/v1/documents/${DOC_1_ID}/download`,
      async (route) => {
        downloadAuthHeader = route.request().headers().authorization
        await route.fulfill({
          status: 200,
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="logic.pdf"',
          },
          body: Buffer.from("%PDF-1.4 test"),
        })
      },
    )

    // 1. Navigate from /courses list to /courses/$courseId
    await page.goto("/courses")
    await expect(
      page.getByRole("heading", { name: "Lớp học của tôi" }),
    ).toBeVisible()
    await page.getByRole("link", { name: "Vào học ngay" }).click()

    await expect(page).toHaveURL(new RegExp(`/courses/${COURSE_ID}$`))
    await expect(page.getByRole("heading", { name: "Lớp K1" })).toBeVisible()

    // 2. Verify completed_lesson_ids mapped LESSON_2_ID ("Ôn lại") rather than slicing LESSON_1_ID
    const lesson1Card = page.locator("div", { hasText: "Bài 1: Logic Mệnh Đề" })
    const lesson2Card = page.locator("div", { hasText: "Bài 2: Đồ Thị & Cây" })
    await expect(
      lesson1Card.getByRole("button", { name: "Bắt đầu" }).first(),
    ).toBeVisible()
    await expect(
      lesson2Card.getByRole("button", { name: "Ôn lại" }).first(),
    ).toBeVisible()

    // 3. Refresh deep-linked course page and verify persistence
    await page.reload()
    await expect(page.getByRole("heading", { name: "Lớp K1" })).toBeVisible()

    // 4. Navigate to nested lesson detail URL & refresh
    await page.getByRole("link", { name: "Bài 1: Logic Mệnh Đề" }).click()
    await expect(page).toHaveURL(
      new RegExp(`/courses/${COURSE_ID}/lessons/${LESSON_1_ID}$`),
    )
    await expect(
      page.getByRole("heading", { name: "Bài 1: Logic Mệnh Đề" }),
    ).toBeVisible()

    await page.reload()
    await expect(
      page.getByRole("heading", { name: "Bài 1: Logic Mệnh Đề" }),
    ).toBeVisible()

    // 5. Trigger document download and assert Bearer token was sent to /api/v1/documents/{id}/download
    const downloadPromise = page.waitForEvent("download")
    await page
      .getByRole("button", { name: "Tải tài liệu Giáo trình Logic PDF" })
      .click()
    const download = await downloadPromise
    expect(download.suggestedFilename()).toBe("logic.pdf")
    expect(downloadAuthHeader).toBe("Bearer mock-user-jwt")
  })

  test("Student Dashboard prioritizes next_lesson_id for Học tiếp and renders recent assessment results", async ({
    page,
  }) => {
    const attemptId = "ffffffff-ffff-4fff-8fff-ffffffffffff"
    const assessmentId = "99999999-9999-4999-8999-999999999999"

    await page.route("**/api/v1/student/dashboard**", async (route) => {
      await route.fulfill({
        json: {
          courses: [
            {
              course_id: COURSE_ID,
              class_id: CLASS_ID,
              course_title: "Toán Rời Rạc Ứng Dụng",
              course_slug: "toan-roi-rac",
              class_name: "Lớp K1",
              total_lessons: 2,
              completed_lessons: 1,
              progress_percentage: 50,
              last_accessed_lesson_id: LESSON_2_ID,
              next_lesson_id: LESSON_1_ID,
            },
          ],
          recent_lessons: [
            {
              lesson_id: LESSON_2_ID,
              lesson_title: "Bài 2: Đồ Thị & Cây",
              course_id: COURSE_ID,
              course_title: "Toán Rời Rạc Ứng Dụng",
              is_completed: true,
              last_accessed_at: "2026-11-24T08:00:00Z",
            },
          ],
          recent_assessments: [
            {
              attempt_id: attemptId,
              assessment_id: assessmentId,
              assessment_title: "Kiểm tra Giữa kỳ Logic",
              assessment_type: "QUIZ",
              course_id: COURSE_ID,
              course_title: "Toán Rời Rạc Ứng Dụng",
              attempt_number: 1,
              status: "GRADED",
              started_at: "2026-11-24T07:00:00Z",
              submitted_at: "2026-11-24T07:30:00Z",
              total_score: 8,
              max_score: 10,
              percentage: 80,
              passed: true,
            },
          ],
          recommendations: [],
        },
      })
    })

    await page.goto("/user/dashboard")
    const resumeLink = page
      .getByRole("link")
      .filter({ has: page.getByRole("button", { name: "Học tiếp" }) })
    await expect(resumeLink).toHaveAttribute(
      "href",
      `/courses/${COURSE_ID}/lessons/${LESSON_1_ID}`,
    )

    const recentSection = page.getByRole("region", {
      name: "Kết quả gần đây",
    })
    await expect(recentSection).toBeVisible()
    await expect(
      recentSection.getByText("Kiểm tra Giữa kỳ Logic"),
    ).toBeVisible()
    await expect(
      recentSection.getByRole("link", { name: /Kiểm tra Giữa kỳ Logic/i }),
    ).toHaveAttribute(
      "href",
      `/assessments/${assessmentId}/result/${attemptId}`,
    )
  })

  test("automatically evaluates lesson engagement and confirms completion without manual button", async ({
    page,
  }) => {
    let lessonCompleted = false
    let progressPayload: Record<string, unknown> | null = null

    await page.route(`**/api/v1/lessons/${LESSON_1_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: LESSON_1_ID,
          course_id: COURSE_ID,
          title: "Bài 1: Logic Mệnh Đề",
          description: "Nội dung chi tiết logic mệnh đề.",
          position: 1,
          status: "PUBLISHED",
          created_at: "2026-10-01T00:00:00Z",
          updated_at: "2026-10-01T00:00:00Z",
          videos: [],
          documents: [
            {
              id: DOC_1_ID,
              lesson_id: LESSON_1_ID,
              title: "Giáo trình Logic PDF",
              description: null,
              storage_path: "courses/docs/logic.pdf",
              file_name: "logic.pdf",
              mime_type: "application/pdf",
              file_size: 1024,
              position: 1,
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
              access_url: `/api/v1/documents/${DOC_1_ID}/download`,
            },
          ],
          is_completed: lessonCompleted,
          last_accessed_at: null,
        },
      })
    })

    await page.route(
      `**/api/v1/lessons/${LESSON_1_ID}/progress`,
      async (route) => {
        progressPayload = route.request().postDataJSON() as Record<
          string,
          unknown
        >
        lessonCompleted = Boolean(progressPayload?.is_completed)
        await route.fulfill({
          json: {
            id: "prog-1",
            student_id: STUDENT_USER.id,
            lesson_id: LESSON_1_ID,
            course_id: COURSE_ID,
            is_completed: lessonCompleted,
            completed_at: lessonCompleted ? "2026-12-26T08:00:00Z" : null,
            last_accessed_at: "2026-12-26T08:00:00Z",
            created_at: "2026-12-26T08:00:00Z",
            updated_at: "2026-12-26T08:00:00Z",
          },
        })
      },
    )

    await page.route(
      `**/api/v1/documents/${DOC_1_ID}/download`,
      async (route) => {
        await route.fulfill({
          status: 200,
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="logic.pdf"',
          },
          body: Buffer.from("%PDF-1.4 test"),
        })
      },
    )

    await page.clock.install()
    await page.goto(`/courses/${COURSE_ID}/lessons/${LESSON_1_ID}`)

    // No manual complete button exists
    await expect(
      page.getByRole("button", { name: /Đánh dấu hoàn thành/i }),
    ).toHaveCount(0)

    const evalCard = page.getByTestId("lesson-auto-evaluation-card").last()
    await expect(evalCard).toBeVisible()
    await expect(page.getByTestId("lesson-completion-badge")).not.toContainText(
      "Đã hoàn thành",
    )

    // Scroll to end of lesson content
    await page.getByTestId("lesson-content-end").scrollIntoViewIfNeeded()

    // Download the attached document to satisfy the document criterion
    const downloadPromise = page.waitForEvent("download")
    await page
      .getByRole("button", { name: "Tải tài liệu Giáo trình Logic PDF" })
      .click()
    await downloadPromise

    // Advance active visible study time past the 10s minimum threshold
    for (let i = 0; i < 11; i += 1) {
      await page.clock.runFor(1000)
    }

    await expect.poll(() => progressPayload?.is_completed).toBe(true)
    await expect(page.getByTestId("lesson-completion-badge")).toContainText(
      "Đã hoàn thành",
    )
    await expect(evalCard).toContainText(
      "Đã tự động xác nhận hoàn thành bài học",
    )
  })
})
