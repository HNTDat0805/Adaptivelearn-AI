import { expect, type Page, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const STUDENT_USER = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "student@adaptivelearn.ai",
  full_name: "Nguyễn Văn Học",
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
  ...STUDENT_USER,
  id: "22222222-2222-4222-8222-222222222222",
  email: "teacher@adaptivelearn.ai",
  full_name: "Trần Thị Giảng",
  roles: ["TEACHER"],
  permissions: [
    "profile:read",
    "profile:update",
    "course:read",
    "course:create",
    "course:update",
    "lesson:read",
    "lesson:create",
    "lesson:update",
    "assessment:read",
    "assessment:create",
    "assessment:update",
    "assessment:grade",
    "student:read",
    "analytics:read",
  ],
}

const DUAL_USER = {
  ...STUDENT_USER,
  id: "33333333-3333-4333-8333-333333333333",
  email: "dual@adaptivelearn.ai",
  full_name: "Lê Đa Vai Trò",
  roles: ["STUDENT", "TEACHER"],
  permissions: Array.from(
    new Set([...STUDENT_USER.permissions, ...TEACHER_USER.permissions]),
  ),
}

const ADMIN_USER = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "admin@adaptivelearn.ai",
  full_name: "Quản trị viên Hệ thống",
  roles: ["ADMIN"],
  permissions: ["system:admin", "user:read", "user:manage", "course:read"],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

async function mockCommonApi(page: Page, profile: typeof STUDENT_USER) {
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname === "/api/v1/auth/me") {
      return route.fulfill({ status: 200, json: profile })
    }
    if (url.pathname === "/api/v1/auth/login") {
      return route.fulfill({
        status: 200,
        json: {
          access_token: "mock-access-token",
          refresh_token: "mock-refresh-token",
          token_type: "bearer",
          expires_in: 1800,
          user: profile,
        },
      })
    }
    if (url.pathname === "/api/v1/student/dashboard") {
      return route.fulfill({
        status: 200,
        json: {
          enrolled_courses_count: 0,
          completed_lessons_count: 0,
          completed_assessments_count: 0,
          courses: [],
          recent_lessons: [],
          recent_assessments: [],
          continue_learning: null,
        },
      })
    }
    if (url.pathname === "/api/v1/teacher/classes") {
      return route.fulfill({ status: 200, json: [] })
    }
    if (url.pathname === "/api/v1/admin/dashboard") {
      return route.fulfill({
        status: 200,
        json: {
          total_users: 0,
          active_users: 0,
          total_courses: 0,
          total_classes: 0,
          total_enrollments: 0,
          total_assessments: 0,
          total_monitoring_sessions: 0,
          recent_audit_logs: [],
        },
      })
    }
    return route.fulfill({ status: 200, json: { items: [], total: 0 } })
  })
}

test.describe("Public Landing Page & RBAC Flows", () => {
  test("renders commercial landing page with value sections, zero internal/technical disclosures, CTAs, theme toggle, and responsive widths", async ({
    page,
  }) => {
    const consoleErrors: string[] = []
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text())
    })

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/")

    await expect(
      page.getByRole("heading", {
        name: "AdaptiveLearn AI — Nền tảng học tập trực tuyến thông minh",
      }),
    ).toBeVisible()
    await expect(page.locator("#tong-quan")).toBeVisible()
    await expect(page.locator("#gia-tri")).toBeVisible()
    await expect(page.locator("#giai-phap")).toBeVisible()
    await expect(page.locator("#trai-nghiem")).toBeVisible()
    await expect(page.locator("#attention-monitoring")).toBeVisible()
    await expect(page.locator("footer")).toBeVisible()

    // Commercial Attention Monitoring messaging & non-punitive positioning
    await expect(
      page.getByText(
        "AI hỗ trợ giáo viên nhận biết những gián đoạn trong quá trình học trực tuyến, từ đó chủ động quan sát và hỗ trợ học viên kịp thời.",
      ),
    ).toBeVisible()
    await expect(
      page.getByText(
        "AI không tự xác định gian lận, không tự xử phạt và không tự đánh giá học viên.",
      ),
    ).toBeVisible()

    // Strict negative check: zero internal/technical/RBAC/operational leaks
    const bodyText = await page.evaluate(() => document.body.innerText)
    const forbiddenTerms = [
      "RBAC",
      "Phân quyền rõ ràng",
      "Quy trình vận hành theo 5 bước",
      "ma trận quyền",
      "quyền hạn",
      "quản lý tài khoản",
      "nhật ký hệ thống",
      "tình trạng dịch vụ",
      "trạng thái dịch vụ",
      "ngưỡng",
      "thuật toán",
      "khuôn mặt",
      "hướng nhìn",
      "trạng thái camera",
      "cửa sổ thời gian",
      "mã lớp",
      "UUID",
      "FastAPI",
      "PostgreSQL",
      "Redis",
      "WebSocket",
      "endpoint",
      "database",
      "Adaptive Learning",
    ]
    for (const term of forbiddenTerms) {
      expect(bodyText.toLowerCase()).not.toContain(term.toLowerCase())
    }
    expect(bodyText).not.toMatch(/\b(ADMIN|TEACHER|STUDENT|API)\b/)

    // Prominent commercial CTAs point to real routes
    await expect(page.locator('header a[href="/login"]').first()).toBeVisible()
    await expect(page.locator('header a[href="/signup"]').first()).toBeVisible()
    await expect(
      page.getByRole("link", { name: "Bắt đầu trải nghiệm" }).first(),
    ).toHaveAttribute("href", "/signup")
    await expect(
      page.getByRole("link", { name: "Đăng ký ngay" }).first(),
    ).toHaveAttribute("href", "/signup")

    // Theme toggle switches to dark mode
    await page.getByTestId("theme-button").click()
    await page.getByTestId("dark-mode").click()
    await expect(page.locator("html")).toHaveClass(/dark/)

    // Responsive overflow check
    for (const vp of [
      { width: 375, height: 812 },
      { width: 768, height: 1024 },
      { width: 1440, height: 900 },
    ]) {
      await page.setViewportSize(vp)
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      )
      expect(overflow).toBeLessThanOrEqual(1)
    }

    expect(consoleErrors).toEqual([])
  })

  test("authenticated user visiting / stays on landing page with workspace CTA (no redirect loop)", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-access-token")
    })
    await mockCommonApi(page, STUDENT_USER)

    await page.goto("/")
    await expect(page).toHaveURL(/\/$/)
    await expect(
      page.getByRole("link", { name: "Vào không gian làm việc" }).first(),
    ).toHaveAttribute("href", "/user/dashboard")
  })

  test("post-login redirects route ADMIN, pure TEACHER, STUDENT, and dual-role users correctly", async ({
    page,
  }) => {
    const cases: Array<{
      profile: typeof STUDENT_USER
      expectedPath: string
    }> = [
      { profile: ADMIN_USER, expectedPath: "/admin/dashboard" },
      { profile: TEACHER_USER, expectedPath: "/teacher" },
      { profile: STUDENT_USER, expectedPath: "/user/dashboard" },
      { profile: DUAL_USER, expectedPath: "/user/dashboard" },
    ]

    for (const c of cases) {
      await page.context().clearCookies()
      await page.goto("/")
      await page.evaluate(() => window.localStorage.clear())
      await page.unroute("**/api/v1/**")
      await mockCommonApi(page, c.profile)
      await page.goto("/login")

      await page.getByTestId("email-input").fill(c.profile.email)
      await page.getByTestId("password-input").fill("ValidPass123!")
      await page.getByRole("button", { name: "Đăng nhập" }).click()

      await page.waitForURL((url) => url.pathname === c.expectedPath, {
        timeout: 10000,
      })
    }
  })

  test("dual-role TEACHER+STUDENT sees in-page workspace tab switcher on /teacher", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-access-token")
    })
    await mockCommonApi(page, DUAL_USER)

    await page.goto("/teacher")
    const tabBar = page.getByTestId("teacher-inpage-tabs")
    await expect(tabBar).toBeVisible()
    await tabBar.getByRole("button", { name: "Nội dung & Bài học" }).click()
    await expect(page).toHaveURL(/tab=syllabus/)
  })

  test("protects /user/dashboard from guests and blocks STUDENT from /admin/dashboard", async ({
    page,
  }) => {
    await page.goto("/user/dashboard")
    await expect(page).toHaveURL(/\/login$/)

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-access-token")
    })
    await mockCommonApi(page, STUDENT_USER)
    await page.goto("/admin/dashboard")
    await expect(
      page.getByText(/không có quyền|Truy cập bị từ chối/i).first(),
    ).toBeVisible()
  })

  test("transient 500 on /api/v1/auth/me does NOT clear access_token or force logout", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "still-valid-token")
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        status: 500,
        json: { detail: "Temporary database error" },
      })
    })
    await page.route("**/api/v1/admin/dashboard", async (route) => {
      await route.fulfill({ status: 500, json: { detail: "Unavailable" } })
    })

    await page.goto("/admin/dashboard")
    await page.waitForTimeout(500)
    const tokenAfter = await page.evaluate(() =>
      window.localStorage.getItem("access_token"),
    )
    expect(tokenAfter).toBe("still-valid-token")
    await expect(page).toHaveURL(/\/admin\/dashboard$/)
  })
})
