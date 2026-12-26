import { expect, type Page, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const LEARNER_USER = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "learner@adaptivelearn.ai",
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

const EDUCATOR_USER = {
  ...LEARNER_USER,
  id: "22222222-2222-4222-8222-222222222222",
  email: "lecturer@adaptivelearn.ai",
  full_name: "Trần Văn Giảng",
  roles: ["TEACHER"],
  permissions: [
    "profile:read",
    "profile:update",
    "course:read",
    "course:create",
    "course:update",
    "lesson:read",
    "lesson:create",
    "assessment:read",
    "assessment:create",
    "assessment:grade",
    "student:read",
    "analytics:read",
  ],
}

const ADMIN_USER = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "admin@adaptivelearn.ai",
  full_name: "System Administrator",
  roles: ["ADMIN"],
  permissions: ["system:admin"],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

async function setupMockSession(page: Page, userProfile: typeof LEARNER_USER) {
  await page.addInitScript(() => {
    window.localStorage.setItem("access_token", "mock-jwt-token")
  })

  await page.route("**/api/v1/**", async (route) => {
    await route.fulfill({ json: { items: [], total: 0 } })
  })

  await page.route("**/api/v1/auth/me", async (route) => {
    await route.fulfill({ json: userProfile })
  })

  await page.route("**/api/v1/student/dashboard", async (route) => {
    await route.fulfill({
      json: {
        total_courses: 1,
        average_progress_percent: 40,
        courses: [
          {
            course_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            course_title: "Kỹ thuật Phần mềm Hiện đại",
            class_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
            class_name: "SE101 - K22",
            total_lessons: 5,
            completed_lessons: 2,
            progress_percentage: 40,
            last_accessed_lesson_id: "cccccccc-cccc-4ccc-8ccc-ccccccccccc1",
          },
        ],
        recent_lessons: [
          {
            lesson_id: "cccccccc-cccc-4ccc-8ccc-ccccccccccc1",
            lesson_title: "Bài 2: Kiến trúc Mô-đun",
          },
        ],
      },
    })
  })

  await page.route("**/api/v1/teacher/classes", async (route) => {
    await route.fulfill({ json: [] })
  })
}

async function assertNoHorizontalOverflow(page: Page) {
  const dims = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }))
  expect(dims.scrollWidth).toBeLessThanOrEqual(dims.innerWidth + 1)
}

test.describe("Top Navigation Bar & Responsive Shell", () => {
  test("USER learner uses top navbar with zero persistent sidebar and reaches grouped routes", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await setupMockSession(page, LEARNER_USER)
    await page.goto("/user/dashboard")

    const topNav = page.getByTestId("top-navbar")
    await expect(topNav).toBeVisible()
    await expect(page.locator('[data-sidebar="sidebar"]')).toHaveCount(0)

    // Primary links + dropdowns visible; no teacher/admin links exposed
    const desktopNav = topNav.getByRole("navigation", {
      name: "Điều hướng chính",
    })
    await expect(
      desktopNav.getByRole("link", { name: "Tổng quan" }),
    ).toBeVisible()
    await expect(
      desktopNav.getByRole("link", { name: "Lớp học" }),
    ).toBeVisible()
    await expect(
      desktopNav.getByRole("button", { name: "Đánh giá" }),
    ).toBeVisible()
    await expect(
      desktopNav.getByRole("link", { name: "Phân tích" }),
    ).toBeVisible()
    await expect(
      desktopNav.getByRole("link", { name: "Giảng dạy" }),
    ).toHaveCount(0)

    // Verify prescribed color palette on shell
    const colors = await page.evaluate(() => {
      const nav = document.querySelector('[data-testid="top-navbar"]')
      return {
        bodyBg: getComputedStyle(document.body).backgroundColor,
        navBg: nav ? getComputedStyle(nav).backgroundColor : null,
      }
    })
    expect(colors.bodyBg).toBe("rgb(245, 248, 252)")
    expect(colors.navBg).toMatch(
      /^(rgb\(255, 255, 255\)|oklab\(0\.999994 .*\/ 0\.85\)|rgba\(255, 255, 255, 0\.85\))$/,
    )

    // Navigate via Đánh giá dropdown -> Kết quả
    await desktopNav.getByRole("button", { name: "Đánh giá" }).click()
    await page.getByRole("menuitem", { name: "Kết quả" }).click()
    await expect(page).toHaveURL(/\/history$/)

    // Account menu contains explicit Profile, Settings, and Logout actions
    await page.getByTestId("user-menu").click()
    await expect(
      page.getByRole("menuitem", { name: "Hồ sơ cá nhân" }),
    ).toBeVisible()
    await expect(page.getByRole("menuitem", { name: "Cài đặt" })).toBeVisible()
    await expect(
      page.getByRole("menuitem", { name: "Đăng xuất" }),
    ).toBeVisible()
    await page.getByRole("menuitem", { name: "Cài đặt" }).click()
    await expect(page).toHaveURL(/\/settings$/)
    await expect(
      page.getByText(
        /Phiên & Phân quyền|Quyền hệ thống|profile:read|course:read|Mã ID/,
      ),
    ).toHaveCount(0)

    // User menu & theme switcher remain accessible in header
    await expect(page.getByTestId("theme-button")).toBeVisible()
    await expect(page.getByTestId("user-menu")).toBeVisible()
    await assertNoHorizontalOverflow(page)
  })

  test("TEACHER uses dedicated teaching navbar without student learning links and stays in /teacher", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1280, height: 800 })
    await setupMockSession(page, EDUCATOR_USER)
    await page.goto("/teacher")

    const desktopNav = page
      .getByTestId("top-navbar")
      .getByRole("navigation", { name: "Điều hướng chính" })
    await expect(
      desktopNav.getByRole("link", { name: "Lớp học của tôi" }),
    ).toBeVisible()
    await expect(
      desktopNav.getByRole("link", { name: "Giám sát thi" }),
    ).toBeVisible()
    await expect(
      desktopNav.getByRole("link", { name: "Khóa học" }),
    ).toHaveCount(0)
    await expect(
      desktopNav.getByRole("link", { name: "Đánh giá" }),
    ).toBeVisible()
    await expect(
      desktopNav.getByRole("link", { name: "Học viên" }),
    ).toHaveCount(0)
    await expect(page.getByTestId("navbar-create-room")).toBeVisible()
    await expect(page.getByTestId("navbar-create-class")).toBeVisible()
    await expect(
      desktopNav.getByRole("link", { name: "Phân tích" }),
    ).toHaveCount(0)
    // Ensure internal RBAC role codes and raw permissions are not exposed in navbar
    await expect(
      page.getByTestId("top-navbar").getByText(/^(TEACHER|STUDENT|USER)$/),
    ).toHaveCount(0)
    await expect(
      page.getByTestId("top-navbar").getByText(/course:create|system:admin/),
    ).toHaveCount(0)

    await desktopNav.getByRole("link", { name: "Giám sát thi" }).click()
    await expect(page).toHaveURL(/\/teacher\?tab=proctoring$/)
    await assertNoHorizontalOverflow(page)
  })

  test("ADMIN workspace uses persistent Sidebar + Topbar layout and preserves Account switcher", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await setupMockSession(page, ADMIN_USER)
    await page.goto("/admin/dashboard")

    const sidebar = page.getByTestId("admin-sidebar")
    const topbar = page.getByTestId("admin-topbar")
    await expect(sidebar).toBeVisible()
    await expect(topbar).toBeVisible()
    await expect(page.getByTestId("top-navbar")).toHaveCount(0)

    const adminNav = sidebar.getByRole("navigation", {
      name: "Điều hướng Quản trị",
    })
    await expect(
      adminNav.getByRole("link", { name: "Bảng điều khiển" }),
    ).toBeVisible()
    await expect(
      adminNav.getByRole("link", { name: "Người dùng" }),
    ).toBeVisible()
    await expect(adminNav.getByRole("link", { name: "Khóa học" })).toBeVisible()
    await expect(
      adminNav.getByRole("link", { name: "Giám sát AI" }),
    ).toBeVisible()
    await expect(
      adminNav.getByRole("link", { name: "Nhật ký kiểm tra" }),
    ).toBeVisible()

    await expect(page.getByTestId("user-menu")).toBeVisible()
    await adminNav.getByRole("link", { name: "Nhật ký kiểm tra" }).click()
    await expect(page).toHaveURL(/\/admin\/audit-logs$/)
    await assertNoHorizontalOverflow(page)
  })

  test("Mobile & Tablet viewports render accessible mobile top menu without horizontal overflow", async ({
    page,
  }) => {
    await setupMockSession(page, LEARNER_USER)

    for (const vp of [
      { width: 768, height: 1024 },
      { width: 375, height: 812 },
    ]) {
      await page.setViewportSize(vp)
      await page.goto("/user/dashboard")
      await expect(page.locator('[data-sidebar="sidebar"]')).toHaveCount(0)
      await assertNoHorizontalOverflow(page)
    }

    // Exercise mobile menu toggle, keyboard Escape, and route navigation close
    await page.setViewportSize({ width: 375, height: 812 })
    const menuBtn = page.getByRole("button", { name: "Mở menu điều hướng" })
    await expect(menuBtn).toBeVisible()
    await menuBtn.click()

    const mobileNav = page.locator("#mobile-primary-nav")
    await expect(mobileNav).toBeVisible()
    await page.keyboard.press("Escape")
    await expect(mobileNav).toBeHidden()

    await menuBtn.click()
    await expect(mobileNav).toBeVisible()
    await mobileNav.getByRole("link", { name: "Lớp học" }).click()
    await expect(page).toHaveURL(/\/user\/courses$/)
    await expect(mobileNav).toBeHidden()
    await assertNoHorizontalOverflow(page)
  })

  test("Role separation: STUDENT is denied /teacher, TEACHER redirects from / to /teacher, and /signup submits chosen role", async ({
    page,
  }) => {
    // 1. STUDENT visiting /teacher receives Access Denied
    await setupMockSession(page, LEARNER_USER)
    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-access-denied")).toBeVisible()
    await expect(
      page.getByRole("link", { name: "Về không gian Học tập" }),
    ).toBeVisible()

    // 2. TEACHER visiting student dashboard /user/dashboard is redirected to /teacher
    await setupMockSession(page, EDUCATOR_USER)
    await page.goto("/user/dashboard")
    await expect(page).toHaveURL(/\/teacher$/)

    // 3. Unauthenticated visitor on /signup can select TEACHER role and register
    await page.evaluate(() => {
      window.localStorage.removeItem("access_token")
      window.localStorage.removeItem("refresh_token")
    })
    await page.addInitScript(() => {
      window.localStorage.removeItem("access_token")
      window.localStorage.removeItem("refresh_token")
    })
    let registeredRole: string | undefined
    await page.route("**/api/v1/auth/register", async (route) => {
      const body = route.request().postDataJSON() as { role?: string }
      registeredRole = body.role
      await route.fulfill({
        status: 201,
        json: {
          id: "33333333-3333-4333-8333-333333333333",
          email: "newteacher@adaptivelearn.ai",
          full_name: "GV Mới",
          roles: [body.role ?? "STUDENT"],
          permissions: [],
          is_active: true,
          is_verified: false,
          created_at: "2026-10-01T00:00:00Z",
        },
      })
    })
    await page.goto("/signup")
    await expect(page.getByTestId("role-option-student")).toHaveAttribute(
      "aria-pressed",
      "true",
    )
    await page.getByTestId("role-option-teacher").click()
    await expect(page.getByTestId("role-option-teacher")).toHaveAttribute(
      "aria-pressed",
      "true",
    )
    await page.getByTestId("full-name-input").fill("GV Mới")
    await page.getByTestId("email-input").fill("newteacher@adaptivelearn.ai")
    await page.getByTestId("password-input").fill("StrongPass123!")
    await page.getByTestId("confirm-password-input").fill("StrongPass123!")
    await page.getByRole("button", { name: "Đăng ký" }).click()
    await expect.poll(() => registeredRole).toBe("TEACHER")
  })
})
