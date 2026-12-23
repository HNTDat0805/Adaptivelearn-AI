import { expect, type Page, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const STUDENT_ID = "11111111-1111-4111-8111-111111111111"
const COURSE_1_ID = "22222222-2222-4222-8222-222222222222"
const CLASS_1_ID = "33333333-3333-4333-8333-333333333333"
const OTHER_CLASS_ID = "44444444-4444-4444-8444-444444444444"
const LESSON_1_ID = "55555555-5555-4555-8555-555555555555"

const EXAM_ID = "66666666-6666-4666-8666-666666666666"
const QUIZ_ID = "77777777-7777-4777-8777-777777777777"
const ASSIGN_ID = "88888888-8888-4888-8888-888888888888"
const OTHER_CLASS_QUIZ_ID = "99999999-9999-4999-8999-999999999999"
const ATTEMPT_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"

async function setupStudentMocks(page: Page) {
  await page.addInitScript(() => {
    window.localStorage.setItem("access_token", "mock-student-jwt")
    window.localStorage.setItem("refresh_token", "mock-student-refresh")
  })

  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname

    if (path === "/api/v1/auth/me") {
      return route.fulfill({
        json: {
          id: STUDENT_ID,
          email: "user2@adaptivelearn.ai",
          full_name: "First User 2",
          roles: ["STUDENT"],
          permissions: ["profile:read", "course:read", "assessment:read"],
          is_active: true,
          is_verified: true,
          created_at: "2026-10-01T00:00:00Z",
        },
      })
    }

    if (path === "/api/v1/student/dashboard") {
      return route.fulfill({
        json: {
          enrolled_courses_count: 1,
          completed_lessons_count: 1,
          completed_assessments_count: 1,
          courses: [
            {
              course_id: COURSE_1_ID,
              class_id: CLASS_1_ID,
              course_title: "Giải tích",
              course_slug: "giai-tich",
              class_name: "23DTHD1",
              total_lessons: 4,
              completed_lessons: 1,
              progress_percentage: 25,
              last_accessed_lesson_id: LESSON_1_ID,
              next_lesson_id: LESSON_1_ID,
            },
          ],
          recent_lessons: [],
          recent_assessments: [
            {
              attempt_id: ATTEMPT_ID,
              assessment_id: QUIZ_ID,
              assessment_title: "Kiểm tra Trắc nghiệm Chương 1",
              assessment_type: "QUIZ",
              course_id: COURSE_1_ID,
              course_title: "Giải tích",
              attempt_number: 1,
              status: "GRADED",
              started_at: "2026-12-12T08:00:00Z",
              submitted_at: "2026-12-12T08:20:00Z",
              total_score: 8,
              max_score: 10,
              percentage: 80,
              passed: true,
            },
          ],
          continue_learning: null,
        },
      })
    }

    if (path === "/api/v1/student/courses") {
      return route.fulfill({
        json: [
          {
            course_id: COURSE_1_ID,
            class_id: CLASS_1_ID,
            course_title: "Giải tích",
            course_slug: "giai-tich",
            class_name: "23DTHD1",
            teacher_name: "First User 1",
            enrolled_at: "2026-12-01T00:00:00Z",
            total_lessons: 4,
            completed_lessons: 1,
            progress_percentage: 25,
          },
        ],
      })
    }

    if (path === "/api/v1/student/history") {
      return route.fulfill({
        json: {
          lessons: [],
          assessments: [
            {
              attempt_id: ATTEMPT_ID,
              assessment_id: QUIZ_ID,
              assessment_title: "Kiểm tra Trắc nghiệm Chương 1",
              assessment_type: "QUIZ",
              course_id: COURSE_1_ID,
              course_title: "Giải tích",
              attempt_number: 1,
              status: "GRADED",
              started_at: "2026-12-12T08:00:00Z",
              submitted_at: "2026-12-12T08:20:00Z",
              total_score: 8,
              max_score: 10,
              percentage: 80,
              passed: true,
            },
          ],
        },
      })
    }

    if (path === "/api/v1/assessments") {
      return route.fulfill({
        json: {
          items: [
            {
              id: EXAM_ID,
              course_id: COURSE_1_ID,
              lesson_id: null,
              class_id: CLASS_1_ID,
              title: "Thi Giữa kỳ Giải tích",
              description:
                "Kỳ thi tập trung bắt buộc camera và chống chuyển tab.",
              assessment_type: "EXAM",
              status: "PUBLISHED",
              time_limit_minutes: 45,
              max_attempts: 1,
              passing_score_percentage: 60,
              start_time: null,
              end_time: null,
              require_camera: true,
              prevent_tab_switch: true,
              max_violations: 3,
            },
            {
              id: QUIZ_ID,
              course_id: COURSE_1_ID,
              lesson_id: LESSON_1_ID,
              class_id: null,
              title: "Kiểm tra Trắc nghiệm Chương 1",
              description: "Ôn tập giới hạn và hàm số.",
              assessment_type: "QUIZ",
              status: "PUBLISHED",
              time_limit_minutes: 15,
              max_attempts: 3,
              passing_score_percentage: 50,
              start_time: null,
              end_time: null,
              require_camera: false,
              prevent_tab_switch: false,
              max_violations: 3,
            },
            {
              id: ASSIGN_ID,
              course_id: COURSE_1_ID,
              lesson_id: null,
              class_id: CLASS_1_ID,
              title: "Bài tập Tuần 2 - Đạo hàm",
              description: "Hoàn thành các bài tập trắc nghiệm cơ bản.",
              assessment_type: "ASSIGNMENT",
              status: "PUBLISHED",
              time_limit_minutes: null,
              max_attempts: 2,
              passing_score_percentage: 50,
              start_time: null,
              end_time: null,
              require_camera: false,
              prevent_tab_switch: false,
              max_violations: 3,
            },
            {
              id: OTHER_CLASS_QUIZ_ID,
              course_id: COURSE_1_ID,
              lesson_id: null,
              class_id: OTHER_CLASS_ID,
              title: "Đề riêng lớp khác (ẩn)",
              description: null,
              assessment_type: "QUIZ",
              status: "PUBLISHED",
              time_limit_minutes: 20,
              max_attempts: 1,
              passing_score_percentage: 60,
              start_time: null,
              end_time: null,
            },
          ],
          pagination: { page: 1, page_size: 100, total: 4, pages: 1 },
        },
      })
    }

    if (path === `/api/v1/courses/${COURSE_1_ID}`) {
      return route.fulfill({
        json: {
          id: COURSE_1_ID,
          title: "Giải tích",
          slug: "giai-tich",
          description: "Khóa học Toán Giải tích",
          status: "PUBLISHED",
          creator_id: "99999999-0000-0000-0000-000000000001",
          created_at: "2026-10-01T00:00:00Z",
          updated_at: "2026-10-01T00:00:00Z",
        },
      })
    }

    if (path === `/api/v1/courses/${COURSE_1_ID}/classes`) {
      return route.fulfill({
        json: {
          items: [
            {
              id: CLASS_1_ID,
              course_id: COURSE_1_ID,
              teacher_id: "99999999-0000-0000-0000-000000000001",
              name: "23DTHD1",
              code: "GT23D1",
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 20, total: 1, pages: 1 },
        },
      })
    }

    if (path === "/api/v1/classes/enrollments/me") {
      return route.fulfill({
        json: {
          items: [
            {
              id: "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
              class_id: CLASS_1_ID,
              student_id: STUDENT_ID,
              status: "ACTIVE",
              enrolled_at: "2026-12-01T00:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 20, total: 1, pages: 1 },
        },
      })
    }

    if (path === `/api/v1/courses/${COURSE_1_ID}/lessons`) {
      return route.fulfill({
        json: {
          items: [
            {
              id: LESSON_1_ID,
              course_id: COURSE_1_ID,
              title: "Chương 1: Giới hạn",
              description: "Khái niệm giới hạn hàm số",
              order_index: 1,
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 50, total: 1, pages: 1 },
        },
      })
    }

    if (path === `/api/v1/courses/${COURSE_1_ID}/progress`) {
      return route.fulfill({
        json: {
          course_id: COURSE_1_ID,
          total_lessons: 4,
          completed_lessons: 1,
          progress_percentage: 25,
          completed_lesson_ids: [LESSON_1_ID],
        },
      })
    }

    return route.fulfill({ json: { items: [], total: 0 } })
  })
}

test.describe("Student Assessments Visibility & Unified Hub", () => {
  test("Student Dashboard displays available assessments with direct Bắt đầu làm bài CTA", async ({
    page,
  }) => {
    await setupStudentMocks(page)
    await page.goto("/user/dashboard")

    const section = page.getByTestId("student-available-assessments")
    await expect(section).toBeVisible()
    await expect(section.getByText("Thi Giữa kỳ Giải tích")).toBeVisible()
    await expect(
      section.getByText("Kiểm tra Trắc nghiệm Chương 1"),
    ).toBeVisible()
    await expect(section.getByText("Đề riêng lớp khác (ẩn)")).toHaveCount(0)

    const examCard = page.getByTestId(`student-assessment-card-${EXAM_ID}`)
    await expect(examCard.getByText("Kỳ thi")).toBeVisible()
    await expect(examCard.getByText("Bắt buộc Camera")).toBeVisible()
    await expect(
      examCard.getByText("Chống chuyển tab (tối đa 3 lần)"),
    ).toBeVisible()

    const startLink = examCard.getByRole("link", {
      name: /Bắt đầu làm bài/i,
    })
    await expect(startLink).toHaveAttribute("href", `/assessments/${EXAM_ID}`)
  })

  test("Assessments Hub supports type filtering and separates history cleanly", async ({
    page,
  }) => {
    await setupStudentMocks(page)
    await page.goto("/user/assessments")

    await expect(
      page.getByRole("heading", { name: "Trung tâm Kiểm tra & Đánh giá" }),
    ).toBeVisible()

    // Published assessments for enrolled course visible immediately
    await expect(
      page.getByTestId(`student-assessment-card-${EXAM_ID}`),
    ).toBeVisible()
    await expect(
      page.getByTestId(`student-assessment-card-${QUIZ_ID}`),
    ).toBeVisible()
    await expect(
      page.getByTestId(`student-assessment-card-${ASSIGN_ID}`),
    ).toBeVisible()
    await expect(
      page.getByTestId(`student-assessment-card-${OTHER_CLASS_QUIZ_ID}`),
    ).toHaveCount(0)

    // Filter by Kỳ thi
    const filterGroup = page.getByRole("group", {
      name: "Loại bài kiểm tra",
    })
    await filterGroup.getByRole("button", { name: "Kỳ thi" }).click()
    await expect(
      page.getByTestId(`student-assessment-card-${EXAM_ID}`),
    ).toBeVisible()
    await expect(
      page.getByTestId(`student-assessment-card-${QUIZ_ID}`),
    ).toHaveCount(0)

    // Reset filter and open History tab
    await filterGroup.getByRole("button", { name: "Tất cả" }).click()
    await page.getByRole("tab", { name: /Lịch sử & Bảng điểm/i }).click()
    await expect(page.getByRole("link", { name: /Vào thi lại/i })).toBeVisible()
    await expect(page.getByRole("link", { name: /Bảng điểm/i })).toBeVisible()
  })

  test("Course Detail shows prominent Bắt đầu làm bài buttons in course assessments panel", async ({
    page,
  }) => {
    await setupStudentMocks(page)
    await page.goto(`/courses/${COURSE_1_ID}`)

    const panel = page.getByTestId("course-assessments-panel")
    await expect(panel).toBeVisible()
    await expect(panel.getByText("Thi Giữa kỳ Giải tích")).toBeVisible()
    await expect(panel.getByText("Kỳ thi").first()).toBeVisible()
    await expect(
      panel.getByRole("link", { name: /Bắt đầu làm bài/i }).first(),
    ).toHaveAttribute("href", `/assessments/${EXAM_ID}`)
  })
})
