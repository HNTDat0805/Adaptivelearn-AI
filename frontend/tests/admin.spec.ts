import { expect, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

test.describe("Admin Suite — Overview Dashboard & Class Management", () => {
  const mockClasses = [
    {
      id: "44ec3be9-df85-44a7-8d88-4e5a34ac51a0",
      name: "Class CS-501 Batch A",
      course_id: "abe57a60-d6b3-4779-b35b-ff334ad1086f",
      course_title: "Advanced Algorithmic Thinking",
      status: "PUBLISHED",
      student_count: 18,
    },
  ]

  const mockCourses = {
    items: [
      {
        id: "abe57a60-d6b3-4779-b35b-ff334ad1086f",
        title: "Advanced Algorithmic Thinking",
        description: "Comprehensive course on algorithms",
        status: "PUBLISHED",
        creator_id: "00000000-0000-0000-0000-000000000001",
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ],
    pagination: {
      total: 1,
      page: 1,
      page_size: 100,
      total_pages: 1,
    },
  }

  const mockUsers = {
    items: [
      {
        id: "00000000-0000-0000-0000-000000000001",
        email: "admin@adaptivelearn.ai",
        full_name: "System Administrator",
        roles: ["ADMIN"],
        permissions: ["system:admin"],
        is_active: true,
        is_verified: true,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ],
    total: 1,
    page: 1,
    page_size: 20,
    total_pages: 1,
  }

  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem("access_token", "test-admin-token")
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "00000000-0000-0000-0000-000000000001",
          email: "admin@adaptivelearn.ai",
          full_name: "System Administrator",
          is_active: true,
          is_verified: true,
          roles: ["ADMIN"],
          permissions: ["system:admin"],
          created_at: new Date().toISOString(),
        }),
      })
    })

    await page.route("**/api/v1/admin/users*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(mockUsers),
      })
    })

    await page.route("**/api/v1/courses*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(mockCourses),
      })
    })

    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(mockClasses),
      })
    })

    await page.route("**/api/v1/assessments*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [] }),
      })
    })

    await page.route("**/api/v1/admin/ai/config", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          mutable_at_runtime: false,
          engine_mode: "MediaPipe Observational Attention Monitoring",
          gemini_enabled: false,
          gemini_model: "gemini-2.5-flash",
          gemini_analysis_enabled: false,
          mediapipe_enabled: true,
          mediapipe_processing_fps: 2,
          monitoring_retention_days: 90,
          monitoring_telemetry_throttle_seconds: 2,
          monitoring_face_absence_threshold_seconds: 10,
          monitoring_attention_diverted_threshold_seconds: 15,
          observational_only_invariant: true,
        }),
      })
    })
  })

  test("/admin/dashboard renders Overview KPIs, activity tables, and infrastructure status", async ({
    page,
  }) => {
    await page.goto("/admin/dashboard")

    await expect(
      page.getByRole("heading", { name: "Tổng quan", exact: true }),
    ).toBeVisible()
    await expect(page.getByText("Người dùng đã đăng ký")).toBeVisible()
    await expect(page.getByText("Tổng số Khóa học")).toBeVisible()
    await expect(
      page.getByText("Lớp học đang hoạt động", { exact: true }),
    ).toBeVisible()
    await expect(page.getByText("Bài kiểm tra đã xuất bản")).toBeVisible()
    await expect(page.getByText("Hạ tầng & Độ sẵn sàng Dịch vụ")).toBeVisible()
    await expect(page.getByText("Trạng thái Nền tảng AI")).toBeVisible()
  })

  test("/admin/classes renders Class Management interface and class data table", async ({
    page,
  }) => {
    await page.goto("/admin/classes")

    await expect(
      page.getByRole("heading", { name: "Quản lý Lớp học" }),
    ).toBeVisible()
    await expect(page.getByText("Class CS-501 Batch A")).toBeVisible()
    await expect(page.getByText("18 người học")).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Tạo lớp học" }),
    ).toBeVisible()
  })

  test("/admin/classes displays diagnostic error state when backend fails", async ({
    page,
  }) => {
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Database connection timeout" }),
      })
    })

    await page.goto("/admin/classes")
    await expect(page.getByTestId("admin-classes-error")).toBeVisible()
    await expect(page.getByText("Không thể tải danh sách lớp")).toBeVisible()
    await expect(page.getByRole("button", { name: "Thử lại" })).toBeVisible()
  })

  test("Non-admin USER visiting /admin/classes receives Access Denied state", async ({
    page,
  }) => {
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "00000000-0000-0000-0000-000000000002",
          email: "user@adaptivelearn.ai",
          full_name: "Standard User",
          is_active: true,
          is_verified: true,
          roles: ["USER"],
          permissions: ["profile:read", "course:read"],
          created_at: new Date().toISOString(),
        }),
      })
    })

    await page.goto("/admin/classes")
    await expect(
      page.getByRole("heading", { name: "Truy cập bị từ chối" }),
    ).toBeVisible()
  })

  test("/admin/analytics, /admin/monitoring remove stale /teacher links and /admin/audit-logs confirms purge", async ({
    page,
  }) => {
    let purgeCalled = false
    await page.route("**/api/v1/monitoring/config", async (route) => {
      await route.fulfill({
        json: {
          mediapipe_enabled: true,
          processing_fps: 2,
          head_yaw_threshold_degrees: 25,
          head_pitch_threshold_degrees: 20,
          gemini_analysis_enabled: false,
          gemini_analysis_interval_seconds: 60,
          retention_days: 90,
        },
      })
    })
    await page.route("**/api/v1/admin/audit-logs*", async (route) => {
      await route.fulfill({
        json: { items: [], total: 0, page: 1, page_size: 15 },
      })
    })
    await page.route("**/api/v1/admin/retention/purge", async (route) => {
      purgeCalled = true
      await route.fulfill({
        json: {
          audit_logs_purged: 0,
          expired_attempts_purged: 0,
          dropped_enrollments_purged: 0,
        },
      })
    })

    await page.goto("/admin/analytics")
    await expect(page.getByText("Class CS-501 Batch A")).toBeVisible()
    await expect(page.locator('a[href="/teacher"]')).toHaveCount(0)

    await page.goto("/admin/monitoring")
    await expect(
      page.getByRole("link", { name: /Chính sách & Cấu hình AI/i }),
    ).toBeVisible()
    await expect(page.locator('a[href="/teacher"]')).toHaveCount(0)

    await page.goto("/admin/audit-logs")
    await page
      .getByRole("button", { name: /Thực thi Dọn dẹp Lưu trữ/i })
      .click()
    await expect(
      page.getByRole("heading", { name: /Xác nhận Dọn dẹp Dữ liệu Lưu trữ/i }),
    ).toBeVisible()
    expect(purgeCalled).toBe(false)

    await page.getByRole("button", { name: "Xác nhận dọn dẹp" }).click()
    await expect.poll(() => purgeCalled).toBe(true)
  })

  test("Admin Sidebar navigates across all 13 sections with accurate active state, breadcrumb, and zero overflow", async ({
    page,
  }) => {
    const consoleErrors: string[] = []
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text())
      }
    })
    page.on("pageerror", (err) => {
      consoleErrors.push(err.message)
    })

    await page.route("**/api/v1/admin/roles", async (route) => {
      await route.fulfill({
        json: {
          items: [
            {
              name: "ADMIN",
              description: "System Administrator",
              permissions: ["system:admin"],
            },
            {
              name: "USER",
              description: "Standard User",
              permissions: ["profile:read", "course:read"],
            },
          ],
          available_permissions: [
            "system:admin",
            "profile:read",
            "course:read",
          ],
        },
      })
    })
    await page.route("**/api/v1/monitoring/config", async (route) => {
      await route.fulfill({
        json: {
          mediapipe_enabled: true,
          processing_fps: 2,
          head_yaw_threshold_degrees: 25,
          head_pitch_threshold_degrees: 20,
          gemini_analysis_enabled: false,
          gemini_analysis_interval_seconds: 60,
          retention_days: 90,
        },
      })
    })
    await page.route("**/api/v1/admin/audit-logs*", async (route) => {
      await route.fulfill({
        json: { items: [], total: 0, page: 1, page_size: 15 },
      })
    })
    await page.route("**/api/v1/questions**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/health", async (route) => {
      await route.fulfill({
        json: { status: "healthy", version: "0.1.0", environment: "test" },
      })
    })
    await page.route("**/ready", async (route) => {
      await route.fulfill({ json: { status: "ready", components: {} } })
    })

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/admin/dashboard")

    const sidebar = page.getByTestId("admin-sidebar")
    const topbar = page.getByTestId("admin-topbar")
    await expect(sidebar).toBeVisible()
    await expect(topbar).toBeVisible()
    await expect(sidebar).toHaveAttribute("data-state", "expanded")
    await expect(sidebar.getByText("System Administrator")).toBeVisible()
    await expect(sidebar.getByText("ADMIN", { exact: true })).toBeVisible()

    // Verify all 13 real routes activate cleanly and update breadcrumb
    const expectedSections: Array<{ section: string; crumbText: string }> = [
      { section: "dashboard", crumbText: "Tổng quan" },
      { section: "users", crumbText: "Người dùng" },
      { section: "roles", crumbText: "Vai trò & Phân quyền" },
      { section: "courses", crumbText: "Quản lý Khóa học" },
      { section: "classes", crumbText: "Quản lý Lớp học" },
      { section: "lessons", crumbText: "Quản lý Bài học & Tài liệu" },
      { section: "question-bank", crumbText: "Ngân hàng Câu hỏi" },
      { section: "assessments", crumbText: "Bài kiểm tra & Đánh giá" },
      { section: "analytics", crumbText: "Phân tích Toàn Nền tảng" },
      { section: "monitoring", crumbText: "Giám sát Quan sát AI" },
      { section: "ai-configuration", crumbText: "Cấu hình AI" },
      { section: "system", crumbText: "Giám sát Hệ thống" },
      { section: "audit-logs", crumbText: "Nhật ký Kiểm tra & Lưu trữ" },
    ]

    for (const entry of expectedSections) {
      await sidebar.getByTestId(`admin-nav-${entry.section}`).click()
      await expect(page).toHaveURL(new RegExp(`/admin/${entry.section}$`))
      await expect(
        sidebar.getByTestId(`admin-nav-${entry.section}`),
      ).toHaveAttribute("aria-current", "page")
      await expect(page.getByTestId("admin-breadcrumb")).toContainText(
        entry.crumbText,
      )
      const dims = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }))
      expect(dims.scrollWidth).toBeLessThanOrEqual(dims.innerWidth + 1)
    }

    // Verify zero Adaptive Learning / forbidden role labels anywhere in sidebar
    await expect(sidebar.getByText(/Adaptive Learning/i)).toHaveCount(0)
    await expect(sidebar.getByText(/^(TEACHER|STUDENT)$/)).toHaveCount(0)
    expect(consoleErrors).toEqual([])
  })

  test("Admin Sidebar supports expand/collapse, tooltip, reload persistence, mobile drawer, and logout", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/admin/dashboard")

    const sidebar = page.getByTestId("admin-sidebar")
    await expect(sidebar).toBeVisible()
    await expect(sidebar).toHaveAttribute("data-state", "expanded")

    // Test Desktop Sidebar Collapse + Tooltip + Persistence across reload
    await page.getByTestId("admin-sidebar-toggle").click()
    await expect(sidebar).toHaveAttribute("data-state", "collapsed")
    await expect
      .poll(
        async () =>
          (await sidebar.boundingBox())?.width ?? Number.POSITIVE_INFINITY,
      )
      .toBeLessThan(80)

    await sidebar.getByTestId("admin-nav-users").hover()
    await expect(
      page.getByRole("tooltip", { name: "Người dùng" }),
    ).toBeVisible()

    await page.reload()
    await expect(page.getByTestId("admin-sidebar")).toHaveAttribute(
      "data-state",
      "collapsed",
    )

    await page.getByTestId("admin-sidebar-toggle").click()
    await expect(page.getByTestId("admin-sidebar")).toHaveAttribute(
      "data-state",
      "expanded",
    )

    // Tablet viewport (768x1024): persistent collapsible sidebar + zero overflow
    await page.setViewportSize({ width: 768, height: 1024 })
    await expect(sidebar).toBeVisible()
    const tabletDims = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }))
    expect(tabletDims.scrollWidth).toBeLessThanOrEqual(
      tabletDims.innerWidth + 1,
    )

    // Mobile viewport (375x812): sidebar hidden, opens drawer overlay, auto-closes on click
    await page.setViewportSize({ width: 375, height: 812 })
    await expect(sidebar).toBeHidden()
    await page.getByTestId("admin-sidebar-toggle").click()
    const mobileDrawer = page.getByTestId("admin-mobile-drawer")
    await expect(mobileDrawer).toBeVisible()
    await mobileDrawer.getByTestId("admin-nav-courses").click()
    await expect(page).toHaveURL(/\/admin\/courses$/)
    await expect(mobileDrawer).toBeHidden()
    const mobileDims = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }))
    expect(mobileDims.scrollWidth).toBeLessThanOrEqual(
      mobileDims.innerWidth + 1,
    )

    // Logout from Admin Sidebar Footer (on desktop)
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.route("**/api/v1/auth/logout", async (route) => {
      await route.fulfill({ status: 200, json: { message: "Logged out" } })
    })
    await page.getByTestId("admin-sidebar-logout").click()
    await expect(page).toHaveURL(/\/login$/)
  })
})
