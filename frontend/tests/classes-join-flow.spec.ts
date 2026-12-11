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

const AVAILABLE_CLASS = {
  id: CLASS_ID,
  course_id: COURSE_ID,
  course_title: "Lập trình Python Thực chiến",
  course_slug: "lap-trinh-python-thuc-chien",
  course_description: "Khóa học Python cho người mới bắt đầu",
  teacher_id: "22222222-2222-4222-8222-222222222222",
  teacher_name: "Giảng viên Minh",
  name: "Lớp PY-101 Sáng thứ 7",
  description: "Nhóm học trực tuyến cuối tuần",
  status: "PUBLISHED",
  student_count: 12,
  is_enrolled: false,
  created_at: "2026-10-01T00:00:00Z",
  updated_at: "2026-10-01T00:00:00Z",
}

test.describe("Class Management & Learner Join Flow", () => {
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
    await page.route("**/api/v1/student/dashboard", async (route) => {
      await route.fulfill({
        json: {
          enrolled_courses_count: 0,
          completed_lessons_count: 0,
          recent_assessments: [],
          active_enrollments: [],
        },
      })
    })
  })

  test("USER sees Join Class CTA on dashboard, browses open classes, and enrolls", async ({
    page,
  }) => {
    let enrolled = false

    await page.route("**/api/v1/student/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: enrolled
            ? [
                {
                  id: COURSE_ID,
                  title: "Lập trình Python Thực chiến",
                  slug: "lap-trinh-python-thuc-chien",
                  description: "Khóa học Python cho người mới bắt đầu",
                  status: "PUBLISHED",
                  progress_percentage: 0,
                  completed_lessons: 0,
                  total_lessons: 3,
                },
              ]
            : [],
          pagination: {
            page: 1,
            page_size: 20,
            total: enrolled ? 1 : 0,
            pages: enrolled ? 1 : 0,
          },
        },
      })
    })

    await page.route("**/api/v1/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: [
            {
              id: COURSE_ID,
              title: "Lập trình Python Thực chiến",
              slug: "lap-trinh-python-thuc-chien",
              description: "Khóa học Python",
              creator_id: "22222222-2222-4222-8222-222222222222",
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 20, total: 1, pages: 1 },
        },
      })
    })

    await page.route("**/api/v1/classes/enrollments/me**", async (route) => {
      await route.fulfill({
        json: {
          items: enrolled
            ? [
                {
                  id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
                  student_id: USER_PROFILE.id,
                  class_id: CLASS_ID,
                  status: "ACTIVE",
                  enrolled_at: "2026-10-02T00:00:00Z",
                  created_at: "2026-10-02T00:00:00Z",
                  updated_at: "2026-10-02T00:00:00Z",
                },
              ]
            : [],
          pagination: {
            page: 1,
            page_size: 20,
            total: enrolled ? 1 : 0,
            pages: enrolled ? 1 : 0,
          },
        },
      })
    })

    await page.route("**/api/v1/classes**", async (route) => {
      const url = route.request().url()
      if (url.includes("/enrollments") && route.request().method() === "POST") {
        enrolled = true
        await route.fulfill({
          status: 201,
          json: {
            id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
            student_id: USER_PROFILE.id,
            class_id: CLASS_ID,
            status: "ACTIVE",
            enrolled_at: "2026-10-02T00:00:00Z",
            created_at: "2026-10-02T00:00:00Z",
            updated_at: "2026-10-02T00:00:00Z",
          },
        })
        return
      }
      await route.fulfill({
        json: {
          items: [{ ...AVAILABLE_CLASS, is_enrolled: enrolled }],
          pagination: { page: 1, page_size: 20, total: 1, pages: 1 },
        },
      })
    })

    await page.goto("/user/dashboard")
    const joinDashLink = page
      .getByRole("link", { name: /Tham gia lớp học/i })
      .first()
    await expect(joinDashLink).toBeVisible()
    await joinDashLink.click()

    await expect(page).toHaveURL(/\/user\/courses/)
    await expect(
      page.getByRole("tab", { name: /Lớp học đang mở/i }),
    ).toBeVisible()
    await expect(page.getByText("Lớp PY-101 Sáng thứ 7")).toBeVisible()

    // Join-by-code dialog opens and closes cleanly
    await page.getByRole("button", { name: /Tham gia bằng mã lớp/i }).click()
    await expect(page.getByRole("dialog")).toBeVisible()
    await page.keyboard.press("Escape")

    // Join open class card
    await page.getByRole("button", { name: /^Tham gia lớp học$/i }).click()
    await expect(
      page.getByRole("link", { name: /Vào học ngay/i }).first(),
    ).toBeVisible()
  })

  test("Course detail hides locked syllabus calls until enrolled and displays open class list", async ({
    page,
  }) => {
    let calledLessons = false
    let calledProgress = false

    await page.route(`**/api/v1/courses/${COURSE_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: COURSE_ID,
          title: "Lập trình Python Thực chiến",
          slug: "lap-trinh-python-thuc-chien",
          description: "Khóa học Python",
          creator_id: "22222222-2222-4222-8222-222222222222",
          status: "PUBLISHED",
          created_at: "2026-10-01T00:00:00Z",
          updated_at: "2026-10-01T00:00:00Z",
        },
      })
    })
    await page.route(
      `**/api/v1/courses/${COURSE_ID}/classes**`,
      async (route) => {
        await route.fulfill({
          json: {
            items: [
              {
                id: CLASS_ID,
                course_id: COURSE_ID,
                teacher_id: "22222222-2222-4222-8222-222222222222",
                name: "Lớp PY-101 Sáng thứ 7",
                description: "Nhóm học trực tuyến cuối tuần",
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
    await page.route("**/api/v1/classes/enrollments/me**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 20, total: 0, pages: 0 },
        },
      })
    })
    await page.route("**/api/v1/assessments**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 20, total: 0, pages: 0 },
        },
      })
    })
    await page.route(
      `**/api/v1/courses/${COURSE_ID}/lessons**`,
      async (route) => {
        calledLessons = true
        await route.fulfill({
          status: 403,
          json: { error: { code: "FORBIDDEN" } },
        })
      },
    )
    await page.route(
      `**/api/v1/courses/${COURSE_ID}/progress**`,
      async (route) => {
        calledProgress = true
        await route.fulfill({
          status: 403,
          json: { error: { code: "FORBIDDEN" } },
        })
      },
    )

    await page.goto(`/user/courses/${COURSE_ID}`)
    await expect(page.getByText(/Danh sách Lớp học \(1\)/i)).toBeVisible()
    await expect(
      page.getByText(/Tham gia lớp học để mở khóa đề cương và bài giảng/i),
    ).toBeVisible()
    expect(calledLessons).toBe(false)
    expect(calledProgress).toBe(false)
  })

  test("/teacher handles empty and non-array class responses without runtime crash", async ({
    page,
  }) => {
    const pageErrors: string[] = []
    page.on("pageerror", (err) => pageErrors.push(err.message))

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        json: {
          ...USER_PROFILE,
          roles: ["TEACHER"],
          permissions: [
            "profile:read",
            "course:read",
            "course:create",
            "student:read",
          ],
        },
      })
    })
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({ json: [] })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 20, total: 0, pages: 0 },
        },
      })
    })
    await page.route("**/api/v1/questions**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 20, total: 0, pages: 0 },
        },
      })
    })
    await page.route("**/api/v1/assessments**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 20, total: 0, pages: 0 },
        },
      })
    })

    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-empty-classes")).toBeVisible()
    await expect(
      page.getByRole("button", { name: /Tạo Lớp học mới/i }),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: /Tạo Khóa học mới/i }),
    ).toBeVisible()
    expect(pageErrors).toEqual([])
  })
})
