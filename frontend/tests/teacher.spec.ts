import { expect, test } from "@playwright/test"

test.describe("Teacher Intelligence — Unauthorized Access", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Redirects unauthenticated visitors to login page", async ({ page }) => {
    await page.goto("/teacher")
    await expect(page).toHaveURL(/.*login/)
  })
})

test.describe("Teacher Intelligence Hub — Core Workflow & States", () => {
  const mockClassId = "11111111-1111-1111-1111-111111111111"
  const mockAlertId = "44444444-4444-4444-4444-444444444444"

  test("Displays loading state while classes are being fetched", async ({
    page,
  }) => {
    // Intercept classes query with delay
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 800))
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      })
    })

    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-loading")).toBeVisible()
  })

  test("Displays error state when class intelligence endpoint fails", async ({
    page,
  }) => {
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Internal Server Error" }),
      })
    })

    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-error")).toBeVisible()
    await expect(page.getByText("Không thể tải Dữ liệu Lớp học")).toBeVisible()
    await expect(page.getByRole("button", { name: "Thử lại" })).toBeVisible()
  })

  test("Displays empty state when teacher has no classes assigned", async ({
    page,
  }) => {
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      })
    })

    await page.goto("/teacher")
    await expect(page.getByTestId("teacher-empty-classes")).toBeVisible()
    await expect(page.getByText("Chưa có Lớp học được phân công")).toBeVisible()
  })

  test("Renders teacher dashboard with KPIs and realtime status indicator", async ({
    page,
  }) => {
    // Mock classes
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            id: mockClassId,
            name: "Calculus I - Cohort A",
            course_id: "22222222-2222-2222-2222-222222222222",
            course_title: "Calculus I",
            status: "PUBLISHED",
            student_count: 24,
          },
        ]),
      })
    })

    // Mock dashboard KPIs
    await page.route(
      `**/api/v1/teacher/classes/${mockClassId}/dashboard`,
      async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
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
            active_alerts_count: 2,
            critical_alerts_count: 1,
            mastery_distribution: {
              Beginner: 3,
              Intermediate: 15,
              Advanced: 6,
            },
          }),
        })
      },
    )

    // Mock alerts
    await page.route("**/api/v1/teacher/alerts*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            {
              id: mockAlertId,
              class_id: mockClassId,
              student_id: "33333333-3333-3333-3333-333333333333",
              student_name: "Jane Doe",
              student_email: "jane@test.com",
              alert_type: "POOR_PERFORMANCE",
              severity: "HIGH",
              status: "ACTIVE",
              title: "Learning struggle: Jane Doe",
              message: "Student maintains low assessment accuracy.",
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
        }),
      })
    })

    // Mock live exam monitoring
    await page.route(
      `**/api/v1/teacher/classes/${mockClassId}/live`,
      async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([
            {
              attempt_id: "55555555-5555-5555-5555-555555555555",
              session_id: "66666666-6666-6666-6666-666666666666",
              student_id: "33333333-3333-3333-3333-333333333333",
              student_name: "Jane Doe",
              assessment_id: "77777777-7777-7777-7777-777777777777",
              assessment_title: "Midterm Exam",
              status: "ACTIVE",
              camera_state: "camera_available",
              started_at: new Date().toISOString(),
              recent_anomalies_count: 0,
              latest_signal_type: null,
              attention_status: "NORMAL",
            },
          ]),
        })
      },
    )

    await page.goto("/teacher")

    // Verify main header and KPIs
    await expect(
      page.getByRole("heading", { name: "Trung tâm Quản lý Lớp học" }),
    ).toBeVisible()
    await expect(page.getByText("Người học đã ghi danh")).toBeVisible()
    await expect(page.getByText("24", { exact: true })).toBeVisible()
    await expect(page.getByText("Đang học Hôm nay")).toBeVisible()
    await expect(page.getByText("Cảnh báo Đang mở")).toBeVisible()

    // Realtime connection indicator / Polling Mode fallback
    await expect(
      page.getByText(/Luồng trực tiếp Hoạt động|Chế độ Cập nhật định kỳ/),
    ).toBeVisible()

    // Verify alert item is visible
    await expect(page.getByText("Learning struggle: Jane Doe")).toBeVisible()
    await expect(page.getByRole("button", { name: "Xác nhận" })).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Đánh dấu đã xử lý" }),
    ).toBeVisible()
  })

  test("Allows acknowledging and resolving alerts via modal dialog", async ({
    page,
  }) => {
    await page.route("**/api/v1/teacher/classes", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            id: mockClassId,
            name: "Calculus I - Cohort A",
            course_id: "22222222-2222-2222-2222-222222222222",
            course_title: "Calculus I",
            status: "PUBLISHED",
            student_count: 10,
          },
        ]),
      })
    })

    await page.route(
      `**/api/v1/teacher/classes/${mockClassId}/dashboard`,
      async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            class_id: mockClassId,
            class_name: "Calculus I - Cohort A",
            course_id: "22222222-2222-2222-2222-222222222222",
            course_title: "Calculus I",
            total_students: 10,
            active_students: 8,
            currently_learning_students: 4,
            inactive_students: 2,
            students_requiring_attention: 1,
            average_progress_percent: 75.0,
            average_assessment_score: 85.0,
            average_accuracy_percent: 85.0,
            active_alerts_count: 1,
            critical_alerts_count: 0,
            mastery_distribution: { Beginner: 1, Intermediate: 5, Advanced: 4 },
          }),
        })
      },
    )

    await page.route("**/api/v1/teacher/alerts*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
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
        }),
      })
    })

    await page.route(
      `**/api/v1/teacher/alerts/${mockAlertId}/resolve`,
      async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: mockAlertId,
            class_id: mockClassId,
            student_id: "33333333-3333-3333-3333-333333333333",
            alert_type: "POOR_PERFORMANCE",
            severity: "MEDIUM",
            status: "RESOLVED",
            title: "Alert: Jane Doe",
            message: "Student needs assistance",
            resolution_notes: "Addressed during office hours",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        })
      },
    )

    await page.goto("/teacher")
    await expect(page.getByText("Alert: Jane Doe")).toBeVisible()

    // Open Resolve Dialog
    await page.getByRole("button", { name: "Đánh dấu đã xử lý" }).click()
    await expect(
      page.getByRole("heading", { name: "Xử lý Cảnh báo" }),
    ).toBeVisible()

    // Fill resolution note and confirm
    await page
      .getByPlaceholder("VD: Đã trao đổi trực tiếp chương 3 với người học.")
      .fill("Addressed during office hours")
    await page.getByRole("button", { name: "Xác nhận Xử lý" }).click()
  })
})
