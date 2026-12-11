import { expect, type Page, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const USER_PROFILE = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "learner@adaptivelearn.ai",
  full_name: "Nguyễn Văn A",
  roles: ["STUDENT"],
  permissions: ["profile:read", "course:read", "lesson:read"],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

const COURSE_1_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"
const COURSE_2_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2"
const COURSE_3_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa3"
const CLASS_1_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb1"
const CLASS_2_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2"
const CLASS_3_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb3"

const MOCK_ENROLLED_COURSES = [
  {
    course_id: COURSE_1_ID,
    class_id: CLASS_1_ID,
    course_title: "Cấu trúc Dữ liệu & Giải thuật",
    course_slug: "cau-truc-du-lieu",
    course_description: "Phân tích độ phức tạp và cấu trúc dữ liệu cốt lõi.",
    class_name: "DSA-2026-Sáng",
    teacher_name: "TS. Trần Minh",
    enrolled_at: "2026-10-01T08:00:00Z",
    total_lessons: 10,
    completed_lessons: 6,
    progress_percentage: 60,
    last_accessed_lesson_id: null,
    next_lesson_id: null,
  },
  {
    course_id: COURSE_2_ID,
    class_id: CLASS_2_ID,
    course_title: "Cơ sở Dữ liệu Quan hệ",
    course_slug: "co-so-du-lieu",
    course_description: "Thiết kế lược đồ, SQL nâng cao và tối ưu truy vấn.",
    class_name: "DB-2026-Chiều",
    teacher_name: "ThS. Lê Hoa",
    enrolled_at: "2026-10-03T08:00:00Z",
    total_lessons: 8,
    completed_lessons: 8,
    progress_percentage: 100,
    last_accessed_lesson_id: null,
    next_lesson_id: null,
  },
  {
    course_id: COURSE_3_ID,
    class_id: CLASS_3_ID,
    course_title: "Mạng Máy tính Căn bản",
    course_slug: "mang-may-tinh",
    course_description: null,
    class_name: "NET-101",
    teacher_name: null,
    enrolled_at: "2026-10-05T08:00:00Z",
    total_lessons: 5,
    completed_lessons: 1,
    progress_percentage: 20,
    last_accessed_lesson_id: null,
    next_lesson_id: null,
  },
]

const MOCK_AVAILABLE_CLASSES = [
  {
    id: CLASS_1_ID,
    course_id: COURSE_1_ID,
    course_title: "Cấu trúc Dữ liệu & Giải thuật",
    course_slug: "cau-truc-du-lieu",
    course_description: "Phân tích độ phức tạp và cấu trúc dữ liệu cốt lõi.",
    teacher_id: "22222222-2222-4222-8222-222222222222",
    teacher_name: "TS. Trần Minh",
    name: "DSA-2026-Sáng",
    description: "Lớp thực hành giải thuật hàng tuần",
    status: "PUBLISHED",
    student_count: 24,
    is_enrolled: false,
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z",
  },
]

const MOCK_CATALOG_COURSES = [
  {
    id: COURSE_1_ID,
    title: "Cấu trúc Dữ liệu & Giải thuật",
    slug: "cau-truc-du-lieu",
    description: "Phân tích độ phức tạp và cấu trúc dữ liệu cốt lõi.",
    creator_id: "22222222-2222-4222-8222-222222222222",
    status: "PUBLISHED",
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z",
  },
  {
    id: COURSE_2_ID,
    title: "Cơ sở Dữ liệu Quan hệ",
    slug: "co-so-du-lieu",
    description: "Thiết kế lược đồ, SQL nâng cao và tối ưu truy vấn.",
    creator_id: "22222222-2222-4222-8222-222222222222",
    status: "PUBLISHED",
    created_at: "2026-10-02T00:00:00Z",
    updated_at: "2026-10-02T00:00:00Z",
  },
]

async function setupBaseAuth(page: Page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("access_token", "mock-user-jwt")
  })
  await page.route("**/api/v1/**", async (route) => {
    await route.fulfill({ json: { items: [], total: 0 } })
  })
  await page.route("**/api/v1/auth/me", async (route) => {
    await route.fulfill({ json: USER_PROFILE })
  })
}

test.describe("Course & Class Page Redesign", () => {
  test("USER with zero enrollments sees compact banner and prominent open classes & catalog discovery", async ({
    page,
  }) => {
    await setupBaseAuth(page)
    await page.route("**/api/v1/student/courses**", async (route) => {
      await route.fulfill({ json: [] })
    })
    await page.route("**/api/v1/classes**", async (route) => {
      await route.fulfill({
        json: {
          items: MOCK_AVAILABLE_CLASSES,
          pagination: { page: 1, page_size: 100, total: 1, pages: 1 },
        },
      })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: MOCK_CATALOG_COURSES,
          pagination: { page: 1, page_size: 20, total: 2, pages: 1 },
        },
      })
    })

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/courses")

    await expect(
      page.getByRole("heading", { name: "Khóa học & Lớp học" }),
    ).toBeVisible()
    await expect(
      page.getByText(
        "Khám phá khóa học, tham gia lớp học và tiếp tục hành trình học tập.",
      ),
    ).toBeVisible()

    await expect(
      page.getByRole("button", { name: "Tham gia bằng mã lớp" }),
    ).toHaveCount(1)

    // Compact empty banner (< 260px height, never giant blank area)
    const banner = page.getByTestId("enrolled-empty-banner")
    await expect(banner).toBeVisible()
    await expect(
      banner.getByText("Bạn chưa tham gia lớp học nào"),
    ).toBeVisible()
    const bannerBox = await banner.boundingBox()
    expect(bannerBox).not.toBeNull()
    if (bannerBox) {
      expect(bannerBox.height).toBeLessThan(260)
    }

    // Discovery sections promoted directly below
    const openSection = page.getByTestId("discovery-open-classes")
    const catalogSection = page.getByTestId("discovery-course-catalog")
    await expect(openSection).toBeVisible()
    await expect(openSection.getByText("DSA-2026-Sáng")).toBeVisible()
    await expect(openSection.getByText("TS. Trần Minh")).toBeVisible()
    await expect(openSection.getByText("24 học viên")).toBeVisible()

    await expect(catalogSection).toBeVisible()
    await expect(
      catalogSection.getByText("Cơ sở Dữ liệu Quan hệ"),
    ).toBeVisible()
  })

  test("USER with enrolled courses sees responsive 3/2/1-column Course Card Grid with real backend progress", async ({
    page,
  }) => {
    await setupBaseAuth(page)
    await page.route("**/api/v1/student/courses**", async (route) => {
      await route.fulfill({ json: MOCK_ENROLLED_COURSES })
    })
    await page.route("**/api/v1/classes**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 100, total: 0, pages: 0 },
        },
      })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: MOCK_CATALOG_COURSES,
          pagination: { page: 1, page_size: 20, total: 2, pages: 1 },
        },
      })
    })

    // Desktop 1440px -> 3 columns
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/courses")

    const grid = page.getByTestId("enrolled-courses-grid")
    await expect(grid).toBeVisible()
    await expect(page.getByText("6/10 bài")).toBeVisible()
    await expect(page.getByText("60%")).toBeVisible()
    await expect(page.getByText("8/8 bài")).toBeVisible()
    await expect(page.getByText("100%")).toBeVisible()
    await expect(page.getByText("TS. Trần Minh")).toBeVisible()

    const card1 = page.getByTestId(`enrolled-course-card-${COURSE_1_ID}`)
    const card2 = page.getByTestId(`enrolled-course-card-${COURSE_2_ID}`)
    const card3 = page.getByTestId(`enrolled-course-card-${COURSE_3_ID}`)

    const [d1, d2, d3] = await Promise.all([
      card1.boundingBox(),
      card2.boundingBox(),
      card3.boundingBox(),
    ])
    expect(d1 && d2 && d3).toBeTruthy()
    if (d1 && d2 && d3) {
      // All 3 cards sit on the first row on desktop
      expect(Math.abs(d1.y - d2.y)).toBeLessThan(8)
      expect(Math.abs(d2.y - d3.y)).toBeLessThan(8)
    }

    // Tablet 768px -> 2 columns
    await page.setViewportSize({ width: 768, height: 1024 })
    const [t1, t2, t3] = await Promise.all([
      card1.boundingBox(),
      card2.boundingBox(),
      card3.boundingBox(),
    ])
    if (t1 && t2 && t3) {
      expect(Math.abs(t1.y - t2.y)).toBeLessThan(8)
      expect(t3.y).toBeGreaterThan(t1.y + t1.height - 8)
    }

    // Mobile 375px -> 1 column & zero horizontal overflow
    await page.setViewportSize({ width: 375, height: 812 })
    const [m1, m2] = await Promise.all([
      card1.boundingBox(),
      card2.boundingBox(),
    ])
    if (m1 && m2) {
      expect(m2.y).toBeGreaterThan(m1.y + m1.height - 8)
    }
    const overflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }))
    expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.innerWidth + 1)
  })

  test("handles empty open classes, catalog browsing, and search no-results with reset", async ({
    page,
  }) => {
    await setupBaseAuth(page)
    await page.route("**/api/v1/student/courses**", async (route) => {
      await route.fulfill({ json: MOCK_ENROLLED_COURSES })
    })
    await page.route("**/api/v1/classes**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 100, total: 0, pages: 0 },
        },
      })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: MOCK_CATALOG_COURSES,
          pagination: { page: 1, page_size: 20, total: 2, pages: 1 },
        },
      })
    })

    await page.goto("/courses")

    // Search with no match in enrolled tab
    const searchInput = page.getByLabel("Tìm kiếm khóa học hoặc lớp học")
    await searchInput.fill("KhongTonTaiXYZ")
    await expect(page.getByTestId("enrolled-search-empty")).toBeVisible()
    await page.getByRole("button", { name: "Xóa từ khóa tìm kiếm" }).click()
    await expect(page.getByTestId("enrolled-courses-grid")).toBeVisible()

    // Open classes empty state
    await page.getByRole("tab", { name: /Lớp học đang mở/i }).click()
    await expect(page.getByTestId("classes-empty-state")).toBeVisible()
    await expect(page.getByText("Chưa có lớp học nào đang mở")).toBeVisible()

    // Catalog tab renders published courses
    await page.getByRole("tab", { name: /Danh mục khóa học/i }).click()
    await expect(
      page.getByTestId(`catalog-course-card-${COURSE_1_ID}`),
    ).toBeVisible()
    await expect(
      page.getByTestId(`catalog-course-card-${COURSE_2_ID}`),
    ).toBeVisible()
  })

  test("validates invalid class code and joins valid class code successfully", async ({
    page,
  }) => {
    await setupBaseAuth(page)
    await page.route("**/api/v1/student/courses**", async (route) => {
      await route.fulfill({ json: [] })
    })
    await page.route("**/api/v1/classes**", async (route) => {
      const url = route.request().url()
      if (url.includes("/enrollments") && route.request().method() === "POST") {
        if (url.includes(CLASS_1_ID)) {
          await route.fulfill({
            status: 201,
            json: {
              id: "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
              student_id: USER_PROFILE.id,
              class_id: CLASS_1_ID,
              status: "ACTIVE",
              enrolled_at: "2026-10-02T00:00:00Z",
              created_at: "2026-10-02T00:00:00Z",
              updated_at: "2026-10-02T00:00:00Z",
            },
          })
          return
        }
        await route.fulfill({
          status: 404,
          json: { error: { message: "Class not found" } },
        })
        return
      }
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 100, total: 0, pages: 0 },
        },
      })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 20, total: 0, pages: 0 },
        },
      })
    })

    await page.goto("/courses")
    await page
      .getByRole("button", { name: "Tham gia bằng mã lớp" })
      .first()
      .click()

    const dialog = page.getByRole("dialog")
    await expect(
      dialog.getByRole("heading", { name: "Tham gia lớp học" }),
    ).toBeVisible()

    // Invalid UUID format
    const codeInput = dialog.getByLabel("Mã lớp học")
    await codeInput.fill("invalid-code")
    await dialog.getByRole("button", { name: "Xác nhận tham gia" }).click()
    await expect(
      dialog.getByText("Mã lớp học chưa đúng định dạng."),
    ).toBeVisible()

    // Valid UUID format but unknown on backend -> 404 toast
    await codeInput.fill("99999999-9999-4999-8999-999999999999")
    await dialog.getByRole("button", { name: "Xác nhận tham gia" }).click()
    await expect(
      page.getByText("Không tìm thấy lớp học với mã này."),
    ).toBeVisible()

    // Valid UUID -> 201 success toast & dialog closes
    await codeInput.fill(CLASS_1_ID)
    await dialog.getByRole("button", { name: "Xác nhận tham gia" }).click()
    await expect(page.getByText("Tham gia lớp học thành công!")).toBeVisible()
    await expect(dialog).toBeHidden()
  })

  test("renders API loading skeleton, API error state, and recovers on retry", async ({
    page,
  }) => {
    await setupBaseAuth(page)

    let failEnrolled = true
    await page.route("**/api/v1/student/courses**", async (route) => {
      await new Promise((r) => setTimeout(r, 250))
      if (failEnrolled) {
        await route.fulfill({
          status: 500,
          json: { detail: "Internal server error" },
        })
        return
      }
      await route.fulfill({ json: MOCK_ENROLLED_COURSES })
    })
    await page.route("**/api/v1/classes**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 100, total: 0, pages: 0 },
        },
      })
    })
    await page.route("**/api/v1/courses**", async (route) => {
      await route.fulfill({
        json: {
          items: [],
          pagination: { page: 1, page_size: 20, total: 0, pages: 0 },
        },
      })
    })

    await page.goto("/courses")

    // Loading state visible while first request is pending
    await expect(page.getByTestId("courses-grid-skeleton")).toBeVisible()

    // Error state appears after TanStack Query retries complete
    const errorState = page.getByTestId("enrolled-error-state")
    await expect(errorState).toBeVisible({ timeout: 20000 })
    await expect(
      errorState.getByText("Không thể tải khóa học đã tham gia"),
    ).toBeVisible()

    // Retry recovers cleanly to loaded grid
    failEnrolled = false
    await errorState.getByRole("button", { name: "Thử lại" }).click()
    await expect(page.getByTestId("enrolled-courses-grid")).toBeVisible()
  })
})
