import { expect, test } from "@playwright/test"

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
    "lesson:update",
    "lesson:delete",
    "assessment:read",
    "assessment:create",
    "assessment:update",
    "question:create",
  ],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

const COURSE_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
const CLASS_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
const LESSON_1_ID = "cccccccc-cccc-4ccc-8ccc-ccccccccccc1"
const LESSON_2_ID = "cccccccc-cccc-4ccc-8ccc-ccccccccccc2"
const ASSESSMENT_ID = "dddddddd-dddd-4ddd-8ddd-ddddddddddd1"
const ATTEMPT_ID = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeee1"
const QUESTION_1_ID = "ffffffff-ffff-4fff-8fff-fffffffffff1"
const OPT_1_ID = "11111111-2222-4333-8444-555555555551"
const OPT_2_ID = "11111111-2222-4333-8444-555555555552"

test.describe("Teacher Authoring UI & Student Assessment Timer Sync", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("teacher creates/reorders lessons, uploads doc, creates multi-correct MCQ, and attaches to assessment", async ({
    page,
  }) => {
    const lessons: Array<Record<string, unknown>> = [
      {
        id: LESSON_1_ID,
        course_id: COURSE_ID,
        title: "Bài 1: Nhập môn",
        description: "Giới thiệu",
        position: 1,
        status: "PUBLISHED",
        created_at: "2026-10-01T00:00:00Z",
        updated_at: "2026-10-01T00:00:00Z",
      },
    ]
    const questions: Array<Record<string, unknown>> = []
    const attachedQuestions: Array<Record<string, unknown>> = []
    const assessmentsStore: Array<Record<string, unknown>> = [
      {
        id: ASSESSMENT_ID,
        course_id: COURSE_ID,
        lesson_id: null,
        class_id: CLASS_ID,
        creator_id: TEACHER_USER.id,
        title: "Kiểm tra Giữa kỳ",
        description: null,
        assessment_type: "QUIZ",
        status: "PUBLISHED",
        time_limit_minutes: 30,
        max_attempts: 1,
        passing_score_percentage: 60,
        require_camera: false,
        prevent_tab_switch: false,
        max_violations: 3,
      },
    ]
    let lastCreatedAssessmentBody: Record<string, unknown> | null = null
    let lastPatchedAssessmentStatus: string | null = null
    let lastBulkCreatedQuestions: Array<Record<string, unknown>> | null = null
    let lastReorderPayload: Record<string, unknown> | null = null
    let docUploaded = false

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-teacher-jwt")
    })

    // LIFO catch-all FIRST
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
            id: CLASS_ID,
            course_id: COURSE_ID,
            course_title: "Giải tích Ứng dụng",
            name: "Lớp GT1",
            status: "PUBLISHED",
            student_count: 10,
          },
        ],
      })
    })

    await page.route("**/api/v1/teacher/classes/**", async (route) => {
      const url = route.request().url()
      if (url.includes("/dashboard")) {
        await route.fulfill({
          json: {
            class_id: CLASS_ID,
            total_students: 10,
            active_students: 8,
            average_progress_percent: 70,
            average_score_percent: 80,
            open_alerts_count: 0,
          },
        })
        return
      }
      await route.fulfill({ json: { items: [], total: 0 } })
    })

    await page.route("**/api/v1/courses?*", async (route) => {
      const url = new URL(route.request().url())
      if (url.searchParams.get("status") === "DRAFT") {
        await route.fulfill({ json: { items: [], total: 0 } })
        return
      }
      await route.fulfill({
        json: {
          items: [
            {
              id: COURSE_ID,
              creator_id: TEACHER_USER.id,
              title: "Giải tích Ứng dụng",
              slug: "giai-tich-ung-dung",
              description: "Khóa học giải tích",
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
            },
          ],
          total: 1,
        },
      })
    })

    await page.route(
      `**/api/v1/courses/${COURSE_ID}/lessons`,
      async (route) => {
        if (route.request().method() === "POST") {
          const body = route.request().postDataJSON() as {
            title: string
            description?: string | null
          }
          const created = {
            id: LESSON_2_ID,
            course_id: COURSE_ID,
            title: body.title,
            description: body.description ?? null,
            position: lessons.length + 1,
            status: "DRAFT",
            created_at: "2026-10-02T00:00:00Z",
            updated_at: "2026-10-02T00:00:00Z",
          }
          lessons.push(created)
          await route.fulfill({ status: 201, json: created })
          return
        }
        await route.fulfill({
          json: {
            items: lessons,
            pagination: { page: 1, page_size: 100, total: lessons.length },
          },
        })
      },
    )

    await page.route(
      `**/api/v1/courses/${COURSE_ID}/lessons/reorder`,
      async (route) => {
        lastReorderPayload = route.request().postDataJSON() as Record<
          string,
          unknown
        >
        const orders = (
          lastReorderPayload as {
            orders: Array<{ lesson_id: string; position: number }>
          }
        ).orders
        for (const o of orders) {
          const item = lessons.find((l) => l.id === o.lesson_id)
          if (item) item.position = o.position
        }
        await route.fulfill({ status: 200, json: lessons })
      },
    )

    await page.route("**/api/v1/lessons/**", async (route) => {
      const url = route.request().url()
      if (url.endsWith("/documents/upload")) {
        docUploaded = true
        await route.fulfill({
          status: 201,
          json: {
            id: "doc-uploaded-1",
            lesson_id: LESSON_2_ID,
            title: "Tài liệu Đạo hàm",
            file_name: "notes.pdf",
            mime_type: "application/pdf",
            file_size: 12,
          },
        })
        return
      }
      const lesson =
        lessons.find((l) => url.includes(String(l.id))) || lessons[0]
      await route.fulfill({
        json: {
          ...lesson,
          videos: [],
          documents: docUploaded
            ? [
                {
                  id: "doc-uploaded-1",
                  title: "Tài liệu Đạo hàm",
                  file_name: "notes.pdf",
                  mime_type: "application/pdf",
                  file_size: 12,
                },
              ]
            : [],
        },
      })
    })

    await page.route(
      `**/api/v1/questions/course/${COURSE_ID}**`,
      async (route) => {
        const url = route.request().url()
        if (url.includes("/bulk") && route.request().method() === "POST") {
          const body = route.request().postDataJSON() as {
            questions: Array<Record<string, unknown>>
          }
          lastBulkCreatedQuestions = body.questions
          const created = body.questions.map((q, idx) => ({
            id: `q-created-${idx + 1}`,
            course_id: COURSE_ID,
            creator_id: TEACHER_USER.id,
            question_text: String(q.question_text),
            question_type: String(q.question_type),
            difficulty: String(q.difficulty ?? "MEDIUM"),
            points: Number(q.points ?? 1.0),
            options: (q.options as Array<Record<string, unknown>>).map(
              (o, i) => ({ ...o, id: `opt-created-${idx}-${i}` }),
            ),
          }))
          questions.push(...created)
          await route.fulfill({
            status: 201,
            json: { created_count: created.length, items: created },
          })
          return
        }
        await route.fulfill({
          json: {
            items: questions,
            pagination: { page: 1, page_size: 50, total: questions.length },
          },
        })
      },
    )

    await page.route("**/api/v1/assessments**", async (route) => {
      const url = route.request().url()
      const method = route.request().method()
      if (url.endsWith("/questions/bulk") && method === "POST") {
        const body = route.request().postDataJSON() as {
          items: Array<{
            question_id: string
            position?: number
            points?: number | null
          }>
        }
        const added = (body.items ?? []).map((item, idx) => {
          const attached = {
            id: `aq-${attachedQuestions.length + idx + 1}`,
            assessment_id: ASSESSMENT_ID,
            question_id: item.question_id,
            position: item.position ?? attachedQuestions.length + idx + 1,
            points: item.points ?? 1.0,
          }
          attachedQuestions.push(attached)
          return attached
        })
        await route.fulfill({
          status: 201,
          json: {
            assessment_id: ASSESSMENT_ID,
            added_count: added.length,
            items: added,
          },
        })
        return
      }
      if (url.endsWith("/questions") && method === "POST") {
        const body = route.request().postDataJSON() as {
          question_id: string
          position: number
        }
        const attached = {
          id: `aq-${attachedQuestions.length + 1}`,
          assessment_id: ASSESSMENT_ID,
          question_id: body.question_id,
          position: body.position,
          points: 1.0,
        }
        attachedQuestions.push(attached)
        await route.fulfill({ status: 201, json: attached })
        return
      }
      if (method === "POST" && url.endsWith("/assessments")) {
        lastCreatedAssessmentBody = route.request().postDataJSON() as Record<
          string,
          unknown
        >
        const createdId = "dddddddd-dddd-4ddd-8ddd-ddddddddddd2"
        const createdAssessment = {
          id: createdId,
          course_id: COURSE_ID,
          lesson_id: null,
          class_id: CLASS_ID,
          creator_id: TEACHER_USER.id,
          title: String(lastCreatedAssessmentBody.title),
          description: null,
          assessment_type: String(
            lastCreatedAssessmentBody.assessment_type ?? "QUIZ",
          ),
          status: "DRAFT",
          time_limit_minutes:
            lastCreatedAssessmentBody.time_limit_minutes ?? 30,
          max_attempts: 1,
          passing_score_percentage:
            lastCreatedAssessmentBody.passing_score_percentage ?? 60,
          require_camera: Boolean(lastCreatedAssessmentBody.require_camera),
          prevent_tab_switch: Boolean(
            lastCreatedAssessmentBody.prevent_tab_switch,
          ),
          max_violations: Number(lastCreatedAssessmentBody.max_violations ?? 3),
        }
        assessmentsStore.unshift(createdAssessment)
        await route.fulfill({ status: 201, json: createdAssessment })
        return
      }
      if (method === "PATCH" && url.includes("/assessments/dddddddd-")) {
        const body = route.request().postDataJSON() as { status?: string }
        lastPatchedAssessmentStatus = body.status ?? null
        const target = assessmentsStore[0]
        if (target && body.status) {
          target.status = body.status
        }
        await route.fulfill({ status: 200, json: target })
        return
      }
      if (method === "GET" && url.endsWith(`/assessments/${ASSESSMENT_ID}`)) {
        await route.fulfill({
          json: {
            ...assessmentsStore[0],
            assessment_questions: attachedQuestions,
          },
        })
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

    // Open class syllabus directly from class card
    await page
      .getByTestId(`teacher-class-card-${CLASS_ID}`)
      .getByRole("button", { name: "Đề cương" })
      .click()

    await page
      .getByPlaceholder("Tiêu đề bài học (VD: Chương 1 - Hàm số)")
      .fill("Bài 2: Đạo hàm")
    await page.getByRole("button", { name: /Tạo Bài học/i }).click()
    await expect(page.getByText("#2. Bài 2: Đạo hàm")).toBeVisible()

    // Reorder lesson #2 up
    await page.getByRole("button", { name: "Lên trên" }).nth(1).click()
    expect(lastReorderPayload).not.toBeNull()

    // Upload document to selected lesson (strictly 1 upload button; file selection auto-uploads)
    await expect(
      page.getByRole("button", { name: "Tải tài liệu lên" }),
    ).toHaveCount(1)
    await page
      .getByPlaceholder("Tên hiển thị tài liệu (tùy chọn)")
      .fill("Tài liệu Đạo hàm")
    await page.getByLabel("Chọn tệp tài liệu để tải lên").setInputFiles({
      name: "notes.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("%PDF-1.4 sample"),
    })
    await expect(page.getByText(/Tài liệu Đạo hàm/i)).toBeVisible()

    // Switch to Simplified Assessment Creator via TopNavbar, verify NO draft/publish buttons, and create assessment with 2-correct-answer MCQ
    await page
      .getByTestId("top-navbar")
      .getByRole("link", { name: "Đánh giá" })
      .click()

    await expect(page.getByRole("button", { name: /Xuất bản/i })).toHaveCount(0)
    await expect(
      page.getByRole("button", { name: /Chuyển nháp/i }),
    ).toHaveCount(0)
    await expect(page.getByText(/Bản nháp/i)).toHaveCount(0)

    await page.locator("#assessment-title-input").fill("Kiểm tra Đạo hàm")
    await page
      .locator("#manual-question-text")
      .fill("Những hàm số nào có đạo hàm bằng 0 tại x=0?")

    await page.getByPlaceholder("Đáp án A (bắt buộc)").fill("x^2")
    await page.getByPlaceholder("Đáp án B (bắt buộc)").fill("cos(x)")
    await page.getByPlaceholder("Đáp án C (tùy chọn)").fill("sin(x)")

    // Option A is pre-marked correct; also mark Option B correct
    await page.getByLabel("Đánh dấu đáp án B là đúng").click()

    await page.getByTestId("create-assessment-submit-btn").click()

    await expect.poll(() => lastBulkCreatedQuestions).not.toBeNull()
    expect(lastCreatedAssessmentBody?.title).toBe("Kiểm tra Đạo hàm")
    const submittedOpts = lastBulkCreatedQuestions![0] as {
      question_type: string
      options: Array<{ is_correct: boolean }>
    }
    expect(submittedOpts.question_type).toBe("MULTIPLE_CHOICE")
    expect(submittedOpts.options.filter((o) => o.is_correct)).toHaveLength(2)
    await expect.poll(() => lastPatchedAssessmentStatus).toBe("PUBLISHED")
    await expect(attachedQuestions).toHaveLength(1)
    await expect(
      page.getByTestId(
        "class-assessment-card-dddddddd-dddd-4ddd-8ddd-ddddddddddd2",
      ),
    ).toContainText("Kiểm tra Đạo hàm")
  })

  test("student runner renders server-anchored countdown timer and navigates to LMS results without adaptive calls", async ({
    page,
  }) => {
    let adaptiveRequests = 0

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-student-jwt")
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        json: {
          ...TEACHER_USER,
          roles: ["STUDENT"],
          permissions: ["profile:read", "assessment:read", "assessment:submit"],
        },
      })
    })

    const serverNowMs = Date.now()
    const expiresAtIso = new Date(serverNowMs + 95_000).toISOString()
    const serverNowIso = new Date(serverNowMs).toISOString()

    await page.route(`**/api/v1/attempts/${ATTEMPT_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: ATTEMPT_ID,
          assessment_id: ASSESSMENT_ID,
          student_id: TEACHER_USER.id,
          attempt_number: 1,
          status: "IN_PROGRESS",
          started_at: new Date(serverNowMs - 5_000).toISOString(),
          expires_at: expiresAtIso,
          server_now: serverNowIso,
          questions: [
            {
              id: QUESTION_1_ID,
              question_text: "2 + 2 bằng bao nhiêu?",
              question_type: "SINGLE_CHOICE",
              points: 10,
              options: [
                { id: OPT_1_ID, option_text: "4", position: 1 },
                { id: OPT_2_ID, option_text: "5", position: 2 },
              ],
            },
          ],
        },
      })
    })

    await page.route(
      `**/api/v1/attempts/${ATTEMPT_ID}/submit`,
      async (route) => {
        await route.fulfill({
          json: {
            attempt_id: ATTEMPT_ID,
            assessment_id: ASSESSMENT_ID,
            student_id: TEACHER_USER.id,
            attempt_number: 1,
            status: "GRADED",
            total_score: 10,
            max_score: 10,
            percentage: 100,
            passed: true,
            correct_count: 1,
            incorrect_count: 0,
            graded_at: new Date().toISOString(),
            feedback_items: [],
          },
        })
      },
    )

    await page.route(
      `**/api/v1/attempts/${ATTEMPT_ID}/result`,
      async (route) => {
        await route.fulfill({
          json: {
            attempt_id: ATTEMPT_ID,
            assessment_id: ASSESSMENT_ID,
            student_id: TEACHER_USER.id,
            attempt_number: 1,
            status: "GRADED",
            total_score: 10,
            max_score: 10,
            percentage: 100,
            passed: true,
            correct_count: 1,
            incorrect_count: 0,
            graded_at: new Date().toISOString(),
            feedback_items: [],
          },
        })
      },
    )

    await page.route(
      `**/api/v1/assessments/${ASSESSMENT_ID}`,
      async (route) => {
        await route.fulfill({
          json: {
            id: ASSESSMENT_ID,
            course_id: COURSE_ID,
            title: "Kiểm tra Nhanh",
            assessment_type: "QUIZ",
            passing_score_percentage: 60,
          },
        })
      },
    )

    await page.route("**/api/v1/adaptive/**", async (route) => {
      adaptiveRequests += 1
      await route.fulfill({ status: 404, json: { detail: "Not Found" } })
    })

    await page.goto(`/assessments/${ASSESSMENT_ID}/attempt/${ATTEMPT_ID}`)

    const countdown = page.getByTestId("attempt-countdown")
    await expect(countdown).toBeVisible()
    await expect(countdown).toHaveText(/^01:3\d$/)

    await page.getByLabel("4").click()
    await page.getByRole("button", { name: /Nộp bài kiểm tra/i }).click()
    await page.getByRole("button", { name: "Xác nhận Nộp" }).click()

    await page.waitForURL(
      `**/assessments/${ASSESSMENT_ID}/result/${ATTEMPT_ID}`,
    )
    await expect(
      page.getByRole("link", { name: /Xem Thống kê Kết quả/i }),
    ).toBeVisible()
    expect(adaptiveRequests).toBe(0)
  })

  test("deleting the only lesson clears its attached resource panel even when lesson refetch is delayed", async ({
    page,
  }) => {
    const lessons: Array<Record<string, unknown>> = [
      {
        id: LESSON_1_ID,
        course_id: COURSE_ID,
        title: "Báo cáo tuần 7",
        description: null,
        position: 1,
        status: "DRAFT",
        created_at: "2026-10-01T00:00:00Z",
        updated_at: "2026-10-01T00:00:00Z",
      },
    ]
    let lessonDeleted = false
    let getDeletedLessonAfterDeleteCount = 0

    await page.addInitScript(() => {
      localStorage.setItem("access_token", "fake-teacher-token")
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
            id: CLASS_ID,
            course_id: COURSE_ID,
            course_title: "Giải tích",
            name: "Lớp GT1",
            status: "PUBLISHED",
            student_count: 10,
          },
        ],
      })
    })
    await page.route("**/api/v1/teacher/courses", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/teacher/students**", async (route) => {
      await route.fulfill({
        json: { items: [], pagination: { page: 1, page_size: 20, total: 0 } },
      })
    })
    await page.route("**/api/v1/courses?*", async (route) => {
      await route.fulfill({
        json: {
          items: [
            {
              id: COURSE_ID,
              creator_id: TEACHER_USER.id,
              title: "Giải tích",
              description: "Môn Giải tích",
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 100, total: 1, pages: 1 },
        },
      })
    })

    await page.route(
      `**/api/v1/courses/${COURSE_ID}/lessons`,
      async (route) => {
        if (lessonDeleted) {
          // Simulate slow backend refetch after DELETE to verify zero race condition
          await new Promise((r) => setTimeout(r, 250))
        }
        await route.fulfill({
          json: {
            items: [...lessons],
            pagination: {
              page: 1,
              page_size: 20,
              total: lessons.length,
              pages: 1,
            },
          },
        })
      },
    )

    await page.route(`**/api/v1/lessons/${LESSON_1_ID}`, async (route) => {
      if (route.request().method() === "DELETE") {
        lessonDeleted = true
        lessons.length = 0
        await route.fulfill({ status: 204 })
        return
      }
      if (lessonDeleted) {
        getDeletedLessonAfterDeleteCount += 1
        await route.fulfill({ status: 404, json: { detail: "Not found" } })
        return
      }
      await route.fulfill({
        json: {
          ...lessons[0],
          videos: [],
          documents: [
            {
              id: "doc-week-7",
              title: "Báo cáo tuần 7.docx",
              file_name: "B_o_c_o_tu_n_7.docx",
              mime_type:
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              file_size: 1024,
            },
          ],
        },
      })
    })

    await page.goto("/teacher?tab=syllabus")

    await expect(page.getByText("Danh sách Bài học (1)")).toBeVisible()
    await expect(page.getByText("Tài nguyên cho: Báo cáo tuần 7")).toBeVisible()
    await expect(page.getByText(/Báo cáo tuần 7\.docx/)).toBeVisible()

    await page.getByRole("button", { name: "Xóa bài học" }).click()

    await expect(page.getByText("Danh sách Bài học (0)")).toBeVisible()
    await expect(
      page.getByText("Lớp học này chưa có bài học nào."),
    ).toBeVisible()
    await expect(page.getByText(/Tài nguyên cho:/)).toHaveCount(0)
    await expect(page.getByText(/Báo cáo tuần 7\.docx/)).toHaveCount(0)
    expect(getDeletedLessonAfterDeleteCount).toBe(0)
  })

  test("selecting a document file before creating a lesson attaches it to that single lesson instead of creating two lessons", async ({
    page,
  }) => {
    const lessons: Array<Record<string, unknown>> = []
    const docsByLesson: Record<string, Array<Record<string, unknown>>> = {}

    await page.addInitScript(() => {
      localStorage.setItem("access_token", "fake-teacher-token")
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
            id: CLASS_ID,
            course_id: COURSE_ID,
            course_title: "Giải tích",
            name: "Lớp GT1",
            status: "PUBLISHED",
            student_count: 10,
          },
        ],
      })
    })
    await page.route("**/api/v1/teacher/courses", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/teacher/students**", async (route) => {
      await route.fulfill({
        json: { items: [], pagination: { page: 1, page_size: 20, total: 0 } },
      })
    })
    await page.route("**/api/v1/courses?*", async (route) => {
      await route.fulfill({
        json: {
          items: [
            {
              id: COURSE_ID,
              creator_id: TEACHER_USER.id,
              title: "Giải tích",
              description: "Môn Giải tích",
              status: "PUBLISHED",
              created_at: "2026-10-01T00:00:00Z",
              updated_at: "2026-10-01T00:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 100, total: 1, pages: 1 },
        },
      })
    })

    await page.route(
      `**/api/v1/courses/${COURSE_ID}/lessons`,
      async (route) => {
        if (route.request().method() === "POST") {
          const body = route.request().postDataJSON() as Record<string, unknown>
          const created = {
            id: LESSON_1_ID,
            course_id: COURSE_ID,
            title: String(body.title),
            description: body.description ?? null,
            position: lessons.length + 1,
            status: "DRAFT",
            created_at: "2026-10-01T00:00:00Z",
            updated_at: "2026-10-01T00:00:00Z",
          }
          lessons.push(created)
          docsByLesson[created.id] = []
          await route.fulfill({ status: 201, json: created })
          return
        }
        await route.fulfill({
          json: {
            items: [...lessons],
            pagination: {
              page: 1,
              page_size: 20,
              total: lessons.length,
              pages: 1,
            },
          },
        })
      },
    )

    await page.route("**/api/v1/lessons/**", async (route) => {
      const url = route.request().url()
      if (url.endsWith("/documents/upload")) {
        const doc = {
          id: "doc-attached-1",
          lesson_id: LESSON_1_ID,
          title: "Báo cáo tuần 7",
          file_name: "Bao_cao_tuan_7.docx",
          mime_type:
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
          file_size: 2048,
        }
        docsByLesson[LESSON_1_ID] = [doc]
        await route.fulfill({ status: 201, json: doc })
        return
      }
      const lesson = lessons.find((l) => url.includes(String(l.id)))
      if (!lesson) {
        await route.fulfill({ status: 404, json: { detail: "Not found" } })
        return
      }
      await route.fulfill({
        json: {
          ...lesson,
          videos: [],
          documents: docsByLesson[String(lesson.id)] || [],
        },
      })
    })

    await page.goto("/teacher?tab=syllabus")
    await expect(page.getByText("Danh sách Bài học (0)")).toBeVisible()

    // Teacher selects document file FIRST on empty course, then types lesson title & creates lesson
    await page.getByLabel("Chọn tệp tài liệu để tải lên").setInputFiles({
      name: "Bao_cao_tuan_7.docx",
      mimeType:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      buffer: Buffer.from("PK\x03\x04"),
    })
    await expect(
      page.getByText("Tệp đã chọn: Bao_cao_tuan_7.docx"),
    ).toBeVisible()
    // Should still have 0 lessons until lesson creation is triggered
    await expect(page.getByText("Danh sách Bài học (0)")).toBeVisible()

    await page
      .getByPlaceholder("Tiêu đề bài học (VD: Chương 1 - Hàm số)")
      .fill("Đạo hàm")
    await page
      .getByPlaceholder("Tên hiển thị tài liệu (tùy chọn)")
      .fill("Báo cáo tuần 7")
    await page.getByRole("button", { name: /Tạo Bài học/i }).click()

    await expect(page.getByText("Danh sách Bài học (1)")).toBeVisible()
    await expect(page.getByText("#1. Đạo hàm")).toBeVisible()
    await expect(page.getByText("Tài nguyên cho: Đạo hàm")).toBeVisible()
    await expect(
      page.getByText("Báo cáo tuần 7 (Bao_cao_tuan_7.docx)"),
    ).toBeVisible()
  })
})
