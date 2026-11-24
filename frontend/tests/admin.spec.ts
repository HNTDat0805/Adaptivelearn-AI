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
})
