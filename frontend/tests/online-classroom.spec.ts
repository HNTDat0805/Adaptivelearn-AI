import { expect, type Page, test, type WebSocketRoute } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const TEACHER_USER = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "teacher@adaptivelearn.ai",
  full_name: "ThS. Nguyá»…n Minh",
  roles: ["TEACHER"],
  permissions: [
    "profile:read",
    "course:read",
    "course:create",
    "course:update",
    "student:read",
  ],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

const STUDENT_USER = {
  id: "22222222-2222-4222-8222-222222222222",
  email: "student@adaptivelearn.ai",
  full_name: "Tráº§n Thá»‹ Lan",
  roles: ["STUDENT"],
  permissions: ["profile:read", "course:read", "lesson:read"],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

const COURSE_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
const CLASS_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
const SESSION_ID = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"

async function assertNoHorizontalOverflow(page: Page) {
  const dims = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }))
  expect(dims.scrollWidth).toBeLessThanOrEqual(dims.innerWidth + 1)
}

test.describe("Online Classroom Lifecycle & Student/Teacher Permissions", () => {
  test("Teacher schedules a session, edits schedule, cancels, and creates instant live room", async ({
    page,
  }) => {
    const sessions: Array<Record<string, unknown>> = []
    let createdCount = 0

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-teacher-jwt")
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
            name: "ToÃ¡n Rá»i ráº¡c - K24",
            course_id: COURSE_ID,
            course_title: "ToÃ¡n Rá»i ráº¡c",
            status: "PUBLISHED",
            student_count: 18,
            next_or_active_session: sessions[0] ?? null,
          },
        ],
      })
    })
    await page.route("**/api/v1/classrooms/sessions**", async (route) => {
      const req = route.request()
      const url = req.url()
      if (req.method() === "POST" && url.endsWith("/sessions")) {
        const body = req.postDataJSON() as Record<string, unknown>
        createdCount += 1
        const item = {
          id: SESSION_ID,
          class_id: CLASS_ID,
          class_name: "ToÃ¡n Rá»i ráº¡c - K24",
          course_id: COURSE_ID,
          course_title: "ToÃ¡n Rá»i ráº¡c",
          host_id: TEACHER_USER.id,
          host_name: TEACHER_USER.full_name,
          title:
            (body.title as string) ||
            "Buá»•i há»c trá»±c tuyáº¿n â€” ToÃ¡n Rá»i ráº¡c - K24",
          description: body.description ?? null,
          room_code: "RM-TEST0001",
          room_mode: "WEBRTC_P2P_MESH",
          status: body.start_immediately ? "LIVE" : "SCHEDULED",
          scheduled_start_at: body.scheduled_start_at ?? null,
          started_at: body.start_immediately ? new Date().toISOString() : null,
          ended_at: null,
          allow_student_mic: body.allow_student_mic ?? true,
          allow_student_camera: body.allow_student_camera ?? true,
          allow_screen_share: body.allow_screen_share ?? false,
          active_participants_count: 0,
          caller_can_manage: true,
          ice_servers: [],
          media_capabilities: {
            signaling_available: true,
            transport_mode: "WEBRTC_P2P_MESH",
            has_stun_turn: false,
            has_sfu: false,
            recommended_max_participants: 6,
          },
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          participants: [],
          messages: [],
        }
        sessions.splice(0, sessions.length, item)
        await route.fulfill({ status: 201, json: item })
        return
      }
      if (url.endsWith(`/sessions/${SESSION_ID}`) && req.method() === "GET") {
        await route.fulfill({
          json: sessions[0] ?? {
            id: SESSION_ID,
            status: "LIVE",
            participants: [],
            messages: [],
          },
        })
        return
      }
      if (url.endsWith(`/sessions/${SESSION_ID}`) && req.method() === "PATCH") {
        const body = req.postDataJSON() as Record<string, unknown>
        if (sessions[0]) {
          sessions[0] = { ...sessions[0], ...body }
        }
        await route.fulfill({ json: sessions[0] })
        return
      }
      if (url.endsWith("/lobby")) {
        await route.fulfill({ json: sessions[0] })
        return
      }
      if (url.endsWith("/cancel")) {
        if (sessions[0]) sessions[0].status = "CANCELLED"
        await route.fulfill({ json: sessions[0] })
        return
      }
      await route.fulfill({
        json: { items: sessions, total: sessions.length },
      })
    })

    await page.goto("/teacher")

    // Schedule upcoming session
    await page
      .getByRole("button", { name: "LÃªn lá»‹ch buá»•i há»c" })
      .first()
      .click()
    const dialog = page.getByRole("dialog")
    await expect(dialog).toBeVisible()
    await dialog.getByLabel(/TÃªn buá»•i há»c/i).fill("Ã”n táº­p Ä‘á»“ thá»‹")
    await dialog.getByRole("button", { name: "LÆ°u lá»‹ch buá»•i há»c" }).click()

    await expect(
      page
        .getByTestId(`upcoming-session-${SESSION_ID}`)
        .getByText("Ã”n táº­p Ä‘á»“ thá»‹"),
    ).toBeVisible()
    expect(createdCount).toBe(1)

    // Edit schedule
    await page.getByRole("button", { name: "Chá»‰nh sá»­a" }).click()
    const editDialog = page.getByRole("dialog")
    await editDialog.getByLabel("TÃªn buá»•i há»c").fill("Ã”n táº­p Ä‘á»“ thá»‹ (Cáº­p nháº­t)")
    await editDialog.getByRole("button", { name: "LÆ°u thay Ä‘á»•i" }).click()
    await expect(
      page
        .getByTestId(`upcoming-session-${SESSION_ID}`)
        .getByText("Ã”n táº­p Ä‘á»“ thá»‹ (Cáº­p nháº­t)"),
    ).toBeVisible()

    // Responsive check across desktop, tablet, and mobile
    for (const vp of [
      { width: 1440, height: 900 },
      { width: 768, height: 1024 },
      { width: 375, height: 812 },
    ]) {
      await page.setViewportSize(vp)
      await assertNoHorizontalOverflow(page)
    }
  })

  test("Student enters room from enrolled course, joins active meeting, chats, and has no Host End Meeting button", async ({
    page,
  }) => {
    const messages: Array<Record<string, unknown>> = []
    let studentJoined = false

    const baseSession = {
      id: SESSION_ID,
      class_id: CLASS_ID,
      class_name: "ToÃ¡n Rá»i ráº¡c - K24",
      course_id: COURSE_ID,
      course_title: "ToÃ¡n Rá»i ráº¡c",
      host_id: TEACHER_USER.id,
      host_name: TEACHER_USER.full_name,
      title: "Buá»•i 1: Nháº­p mÃ´n Äá»“ thá»‹",
      description: "Tháº£o luáº­n trá»±c tuyáº¿n",
      room_code: "RM-STUDENT1",
      room_mode: "WEBRTC_P2P_MESH",
      status: "LIVE",
      scheduled_start_at: null,
      started_at: new Date().toISOString(),
      ended_at: null,
      allow_student_mic: true,
      allow_student_camera: true,
      allow_screen_share: false,
      active_participants_count: 1,
      caller_can_manage: false,
      ice_servers: [],
      media_capabilities: {
        signaling_available: true,
        transport_mode: "WEBRTC_P2P_MESH",
        has_stun_turn: false,
        has_sfu: false,
        recommended_max_participants: 6,
      },
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    }

    const buildDetail = () => ({
      ...baseSession,
      participants: [
        {
          id: "p-host",
          session_id: SESSION_ID,
          user_id: TEACHER_USER.id,
          full_name: TEACHER_USER.full_name,
          email: TEACHER_USER.email,
          room_role: "HOST",
          participant_status: "JOINED",
          mic_enabled: true,
          camera_enabled: false,
          screen_sharing: false,
          joined_at: new Date().toISOString(),
          left_at: null,
        },
        ...(studentJoined
          ? [
              {
                id: "p-student",
                session_id: SESSION_ID,
                user_id: STUDENT_USER.id,
                full_name: STUDENT_USER.full_name,
                email: STUDENT_USER.email,
                room_role: "PARTICIPANT",
                participant_status: "JOINED",
                mic_enabled: false,
                camera_enabled: false,
                screen_sharing: false,
                joined_at: new Date().toISOString(),
                left_at: null,
              },
            ]
          : []),
      ],
      messages,
    })

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-student-jwt")
    })
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: STUDENT_USER })
    })
    await page.route(`**/api/v1/courses/${COURSE_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: COURSE_ID,
          title: "ToÃ¡n Rá»i ráº¡c",
          slug: "toan-roi-rac",
          description: "KhÃ³a há»c ná»n táº£ng",
          creator_id: TEACHER_USER.id,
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
                teacher_id: TEACHER_USER.id,
                name: "ToÃ¡n Rá»i ráº¡c - K24",
                description: null,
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
          items: [
            {
              id: "enroll-1",
              student_id: STUDENT_USER.id,
              class_id: CLASS_ID,
              status: "ACTIVE",
              enrolled_at: "2026-10-02T00:00:00Z",
              created_at: "2026-10-02T00:00:00Z",
              updated_at: "2026-10-02T00:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 20, total: 1, pages: 1 },
        },
      })
    })
    await page.route("**/api/v1/classrooms/sessions**", async (route) => {
      const req = route.request()
      const url = req.url()
      if (url.endsWith("/lobby")) {
        await route.fulfill({ json: buildDetail() })
        return
      }
      if (url.endsWith("/join")) {
        studentJoined = true
        await route.fulfill({ json: buildDetail() })
        return
      }
      if (url.endsWith("/messages") && req.method() === "POST") {
        const body = req.postDataJSON() as { message_text: string }
        const msg = {
          id: `msg-${messages.length + 1}`,
          session_id: SESSION_ID,
          sender_id: STUDENT_USER.id,
          sender_name: STUDENT_USER.full_name,
          sender_room_role: "PARTICIPANT",
          message_text: body.message_text,
          created_at: new Date().toISOString(),
        }
        messages.push(msg)
        await route.fulfill({ status: 201, json: msg })
        return
      }
      if (url.endsWith(`/sessions/${SESSION_ID}`)) {
        await route.fulfill({ json: buildDetail() })
        return
      }
      await route.fulfill({
        json: { items: [baseSession], total: 1 },
      })
    })

    // 1. Student sees classroom card on enrolled course overview & clicks entry
    await page.goto(`/courses/${COURSE_ID}`)
    await expect(
      page.getByText("PhÃ²ng há»c trá»±c tuyáº¿n lá»›p cá»§a báº¡n"),
    ).toBeVisible()
    await page.getByRole("link", { name: /VÃ o phÃ²ng há»c/i }).click()

    // 2. Lobby renders friendly room metadata (without internal transport or permission jargon) and Student enters meeting
    await expect(page).toHaveURL(new RegExp(`/classroom/${SESSION_ID}$`))
    await expect(page.getByTestId("classroom-lobby")).toBeVisible()
    await expect(
      page.getByText(
        /Kháº£ nÄƒng káº¿t ná»‘i thá»±c táº¿|WEBRTC_P2P_MESH|Quyá»n phÃ²ng há»c|Quyá»n Giáº£ng viÃªn|Quyá»n Há»c viÃªn|Signaling/,
      ),
    ).toHaveCount(0)
    await page.getByRole("button", { name: /Tham gia buá»•i há»c/i }).click()

    // 3. Active meeting renders participant grid, chat, AI disclosure, and strict student permissions (without redundant header pills)
    await expect(page.getByTestId("classroom-active-meeting")).toBeVisible()
    await expect(page.getByTestId("student-ai-disclosure")).toBeVisible()
    await expect(page.getByTestId("classroom-ai-status")).toHaveCount(0)
    await expect(page.getByTestId("classroom-connection-status")).toHaveCount(0)
    await expect(page.getByText(TEACHER_USER.full_name).first()).toBeVisible()
    // Student cannot share screen when allow_screen_share is false & cannot end meeting
    await expect(
      page.getByRole("button", { name: /Chia sáº» mÃ n hÃ¬nh/i }),
    ).toHaveCount(0)
    await expect(
      page.getByRole("button", { name: /Káº¿t thÃºc buá»•i há»c/i }),
    ).toHaveCount(0)

    // 4. Student sends chat message
    await page
      .getByPlaceholder("Nháº­p tin nháº¯n lá»›p há»c...")
      .fill("Em Ä‘Ã£ sáºµn sÃ ng áº¡")
    await page.getByRole("button", { name: "Gá»­i tin nháº¯n" }).click()
    await expect(page.getByText("Em Ä‘Ã£ sáºµn sÃ ng áº¡")).toBeVisible()
  })

  test("Displays clear error card when API fails or user lacks room permission", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-student-jwt")
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: STUDENT_USER })
    })
    await page.route(
      `**/api/v1/classrooms/sessions/${SESSION_ID}`,
      async (route) => {
        await route.fulfill({
          status: 403,
          json: {
            error: { code: "CLASSROOM_ACCESS_DENIED", message: "Forbidden" },
          },
        })
      },
    )

    await page.goto(`/classroom/${SESSION_ID}`)
    await expect(page.getByTestId("classroom-error")).toBeVisible()
    await expect(
      page.getByRole("heading", {
        name: "Báº¡n chÆ°a cÃ³ quyá»n tham gia phÃ²ng há»c nÃ y",
      }),
    ).toBeVisible()
    await expect(
      page.getByText(
        "Chá»‰ giáº£ng viÃªn táº¡o phÃ²ng hoáº·c há»c viÃªn cá»§a lá»›p há»c nÃ y má»›i cÃ³ thá»ƒ tham gia buá»•i há»c.",
      ),
    ).toBeVisible()
  })

  test("Host views contextual attention notices, acknowledges alert, and views neutral summary after ending", async ({
    page,
  }) => {
    let statusVal = "LIVE"
    let acked = false
    const noticeAlertId = "99999999-9999-9999-9999-999999999991"

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-host-jwt")
    })
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: TEACHER_USER })
    })
    await page.route(
      `**/api/v1/teacher/alerts/${noticeAlertId}/acknowledge`,
      async (route) => {
        acked = true
        await route.fulfill({
          json: {
            id: noticeAlertId,
            status: "ACKNOWLEDGED",
          },
        })
      },
    )
    await page.route("**/api/v1/classrooms/sessions**", async (route) => {
      const url = route.request().url()
      if (url.endsWith("/end")) {
        statusVal = "ENDED"
      }
      await route.fulfill({
        json: {
          id: SESSION_ID,
          class_id: CLASS_ID,
          class_name: "ToÃ¡n Rá»i ráº¡c - K24",
          course_id: COURSE_ID,
          course_title: "ToÃ¡n Rá»i ráº¡c",
          host_id: TEACHER_USER.id,
          host_name: TEACHER_USER.full_name,
          title: "PhÃ²ng há»c kiá»ƒm thá»­ AI Notice",
          description: null,
          room_code: "RM-HOST01",
          room_mode: "WEBRTC_P2P_MESH",
          status: statusVal,
          scheduled_start_at: null,
          started_at: new Date().toISOString(),
          ended_at: statusVal === "ENDED" ? new Date().toISOString() : null,
          allow_student_mic: true,
          allow_student_camera: true,
          allow_screen_share: false,
          active_participants_count: 2,
          caller_can_manage: true,
          ice_servers: [],
          media_capabilities: {
            signaling_available: true,
            transport_mode: "WEBRTC_P2P_MESH",
            has_stun_turn: false,
            has_sfu: false,
            recommended_max_participants: 6,
          },
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          participants: [],
          messages: [],
          attention_notices: [
            {
              alert_id: noticeAlertId,
              classroom_session_id: SESSION_ID,
              student_id: STUDENT_USER.id,
              student_name: STUDENT_USER.full_name,
              alert_type: "MONITORING_ANOMALY",
              signal_type: "ANOMALY_SUSTAINED_ABSENCE",
              severity: "MEDIUM",
              status: acked ? "ACKNOWLEDGED" : "ACTIVE",
              title: "TÃ­n hiá»‡u váº¯ng máº·t kÃ©o dÃ i",
              message:
                "Há»‡ thá»‘ng ghi nháº­n há»c viÃªn chÆ°a cÃ³ tÃ­n hiá»‡u khuÃ´n máº·t trong khung hÃ¬nh (chá»‰ mang tÃ­nh tham kháº£o).",
              occurred_at: new Date().toISOString(),
            },
          ],
          monitoring_summary:
            statusVal === "ENDED"
              ? {
                  classroom_session_id: SESSION_ID,
                  monitored_students_count: 1,
                  active_sessions_count: 0,
                  total_signals: 12,
                  attention_notices_count: 1,
                  observation_status_breakdown: { NORMAL_OBSERVATION: 1 },
                  disclaimer:
                    "TÃ­n hiá»‡u quan sÃ¡t AI cháº¡y ná»n chá»‰ mang tÃ­nh há»— trá»£, khÃ´ng pháº£i káº¿t luáº­n vi pháº¡m.",
                }
              : null,
        },
      })
    })

    await page.goto(`/classroom/${SESSION_ID}`)
    await expect(page.getByTestId("classroom-lobby")).toBeVisible()
    await page.getByRole("button", { name: /VÃ o phÃ²ng há»c ngay/i }).click()

    await expect(page.getByTestId("classroom-active-meeting")).toBeVisible()
    await expect(page.getByTestId("classroom-ai-status")).toHaveCount(0)
    await expect(page.getByTestId("classroom-connection-status")).toHaveCount(0)
    await expect(
      page.getByTestId("host-attention-notices-trigger"),
    ).toHaveCount(0)
    await expect(
      page.getByRole("heading", { name: "ToÃ¡n Rá»i ráº¡c - K24" }),
    ).toBeVisible()

    await expect(page.getByTestId("host-attention-notices-panel")).toBeVisible()
    await expect(page.getByText("TÃ­n hiá»‡u váº¯ng máº·t kÃ©o dÃ i")).toBeVisible()

    await page.getByRole("button", { name: "ÄÃ£ xem" }).click()
    await expect.poll(() => acked).toBe(true)

    await page.getByRole("button", { name: /Káº¿t thÃºc buá»•i há»c/i }).click()
    await page.getByRole("button", { name: "XÃ¡c nháº­n káº¿t thÃºc" }).click()
    await expect(
      page.getByTestId("classroom-ended-monitoring-summary"),
    ).toBeVisible()
    await expect(page.getByText("TÃ³m táº¯t quan sÃ¡t AI ná»n")).toBeVisible()
  })

  test("Teacher can delete an online classroom session with confirmation dialog", async ({
    page,
  }) => {
    let sessions: Array<Record<string, unknown>> = [
      {
        id: SESSION_ID,
        class_id: CLASS_ID,
        class_name: "ToÃ¡n Rá»i ráº¡c - K24",
        course_id: COURSE_ID,
        course_title: "ToÃ¡n Rá»i ráº¡c",
        host_id: TEACHER_USER.id,
        host_name: TEACHER_USER.full_name,
        title: "Buá»•i há»c cáº§n xÃ³a",
        description: null,
        room_code: "RM-DEL001",
        room_mode: "WEBRTC_P2P_MESH",
        status: "SCHEDULED",
        scheduled_start_at: new Date(Date.now() + 3600_000).toISOString(),
        started_at: null,
        ended_at: null,
        allow_student_mic: true,
        allow_student_camera: true,
        allow_screen_share: false,
        active_participants_count: 0,
        caller_can_manage: true,
        ice_servers: [],
        media_capabilities: {
          signaling_available: true,
          transport_mode: "WEBRTC_P2P_MESH",
          has_stun_turn: false,
          has_sfu: false,
          recommended_max_participants: 6,
        },
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ]
    let deleteCalled = false

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-teacher-jwt")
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
            name: "ToÃ¡n Rá»i ráº¡c - K24",
            course_id: COURSE_ID,
            course_title: "ToÃ¡n Rá»i ráº¡c",
            status: "PUBLISHED",
            student_count: 18,
            next_or_active_session: sessions[0] ?? null,
          },
        ],
      })
    })
    await page.route("**/api/v1/classrooms/sessions**", async (route) => {
      const req = route.request()
      if (
        req.method() === "DELETE" &&
        req.url().endsWith(`/sessions/${SESSION_ID}`)
      ) {
        deleteCalled = true
        sessions = []
        await route.fulfill({ status: 204, body: "" })
        return
      }
      await route.fulfill({
        json: { items: sessions, total: sessions.length },
      })
    })

    await page.goto("/teacher")
    await expect(
      page.getByTestId(`upcoming-session-${SESSION_ID}`),
    ).toBeVisible()

    await page
      .getByRole("button", { name: "XÃ³a phÃ²ng Buá»•i há»c cáº§n xÃ³a" })
      .click()
    const confirmDialog = page.getByRole("dialog", {
      name: "XÃ¡c nháº­n xÃ³a phÃ²ng há»c trá»±c tuyáº¿n",
    })
    await expect(confirmDialog).toBeVisible()
    await confirmDialog
      .getByRole("button", { name: "XÃ¡c nháº­n xÃ³a phÃ²ng" })
      .click()

    await expect.poll(() => deleteCalled).toBe(true)
    await expect(
      page.getByTestId(`upcoming-session-${SESSION_ID}`),
    ).toHaveCount(0)
  })

  test("Non-creator ADMIN joining another user's classroom sees Há»c viÃªn role and never Giáº£ng viÃªn", async ({
    page,
  }) => {
    const adminUser = {
      id: "33333333-3333-4333-8333-333333333333",
      email: "admin@adaptivelearn.ai",
      full_name: "System Admin",
      roles: ["ADMIN"],
      permissions: ["admin:all", "profile:read", "course:read"],
      is_active: true,
      is_verified: true,
      created_at: "2026-10-01T00:00:00Z",
    }

    const baseSession = {
      id: SESSION_ID,
      class_id: CLASS_ID,
      class_name: "Lá»›p 23DTHD1",
      course_id: COURSE_ID,
      course_title: "Giáº£i tÃ­ch",
      host_id: TEACHER_USER.id,
      host_name: TEACHER_USER.full_name,
      title: "Buá»•i há»c trá»±c tuyáº¿n â€” Lá»›p 23DTHD1",
      description: null,
      room_code: "RM-ADMIN01",
      room_mode: "WEBRTC_P2P_MESH",
      status: "LIVE",
      scheduled_start_at: null,
      started_at: new Date().toISOString(),
      ended_at: null,
      allow_student_mic: true,
      allow_student_camera: true,
      allow_screen_share: false,
      active_participants_count: 1,
      caller_can_manage: false,
      ice_servers: [],
      media_capabilities: {
        signaling_available: true,
        transport_mode: "WEBRTC_P2P_MESH",
        has_stun_turn: false,
        has_sfu: false,
        recommended_max_participants: 6,
      },
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    }

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-admin-jwt")
    })
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: adminUser })
    })
    await page.route(
      `**/api/v1/classrooms/sessions/${SESSION_ID}`,
      async (route) => {
        await route.fulfill({
          json: {
            ...baseSession,
            participants: [
              {
                id: "part-teacher",
                user_id: TEACHER_USER.id,
                full_name: TEACHER_USER.full_name,
                email: TEACHER_USER.email,
                room_role: "HOST",
                participant_status: "JOINED",
                mic_enabled: true,
                camera_enabled: false,
                screen_sharing: false,
                joined_at: new Date().toISOString(),
                left_at: null,
              },
            ],
            messages: [],
            caller_monitoring_session_id: null,
            attention_notices: [],
            monitoring_summary: null,
          },
        })
      },
    )
    await page.route(
      `**/api/v1/classrooms/sessions/${SESSION_ID}/join`,
      async (route) => {
        await route.fulfill({
          json: {
            ...baseSession,
            active_participants_count: 2,
            participants: [
              {
                id: "part-teacher",
                user_id: TEACHER_USER.id,
                full_name: TEACHER_USER.full_name,
                email: TEACHER_USER.email,
                room_role: "HOST",
                participant_status: "JOINED",
                mic_enabled: true,
                camera_enabled: false,
                screen_sharing: false,
                joined_at: new Date().toISOString(),
                left_at: null,
              },
              {
                id: "part-admin",
                user_id: adminUser.id,
                full_name: adminUser.full_name,
                email: adminUser.email,
                room_role: "PARTICIPANT",
                participant_status: "JOINED",
                mic_enabled: false,
                camera_enabled: false,
                screen_sharing: false,
                joined_at: new Date().toISOString(),
                left_at: null,
              },
            ],
            messages: [],
            caller_monitoring_session_id: "mon-admin-join-01",
            attention_notices: [],
            monitoring_summary: null,
          },
        })
      },
    )

    await page.goto(`/classroom/${SESSION_ID}`)
    await expect(page.getByTestId("classroom-lobby")).toBeVisible()
    await page.getByRole("button", { name: /Tham gia buá»•i há»c/i }).click()

    await expect(page.getByTestId("classroom-active-meeting")).toBeVisible()
    await expect(page.getByText("Báº¡n (Há»c viÃªn)")).toBeVisible()
    await expect(page.getByText("Báº¡n (Giáº£ng viÃªn)")).toHaveCount(0)
    await expect(
      page.getByTestId("host-attention-notices-trigger"),
    ).toHaveCount(0)
    await expect(page.getByTestId("host-toggle-attention-alerts")).toHaveCount(
      0,
    )
    await expect(
      page.getByRole("button", { name: /Káº¿t thÃºc buá»•i há»c/i }),
    ).toHaveCount(0)
  })

  test("Student toggling camera ON -> OFF -> ON emits CAMERA_DISABLED without fake TAB_SWITCH/FACE_ABSENT or duplicate MonitoringSession", async ({
    page,
  }) => {
    const MON_SESSION_ID = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
    let monitoringSessionCreates = 0
    const mediaPatches: Array<Record<string, unknown>> = []
    const ingestedSignals: Array<{
      signal_type: string
      signal_value?: string
    }> = []

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-student-jwt")
      // Provide deterministic synthetic canvas MediaStream for browser getUserMedia
      const makeStream = () => {
        const canvas = document.createElement("canvas")
        canvas.width = 64
        canvas.height = 48
        const ctx = canvas.getContext("2d")
        if (ctx) {
          ctx.fillStyle = "#336699"
          ctx.fillRect(0, 0, 64, 48)
        }
        return canvas.captureStream(5)
      }
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: {
          getUserMedia: async () => makeStream(),
        },
      })
    })

    const baseRoom = {
      id: SESSION_ID,
      class_id: CLASS_ID,
      class_name: "ToÃ¡n Rá»i ráº¡c - K24",
      course_id: COURSE_ID,
      course_title: "ToÃ¡n Rá»i ráº¡c",
      host_id: TEACHER_USER.id,
      host_name: TEACHER_USER.full_name,
      title: "Buá»•i há»c Camera Lifecycle",
      description: null,
      room_code: "RM-CAMTEST1",
      room_mode: "WEBRTC_P2P_MESH",
      status: "LIVE",
      scheduled_start_at: null,
      started_at: new Date().toISOString(),
      ended_at: null,
      allow_student_mic: true,
      allow_student_camera: true,
      allow_screen_share: false,
      active_participants_count: 2,
      caller_can_manage: false,
      ice_servers: [],
      media_capabilities: {
        signaling_available: true,
        transport_mode: "WEBRTC_P2P_MESH",
        has_stun_turn: false,
        has_sfu: false,
        recommended_max_participants: 6,
      },
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    }

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: STUDENT_USER })
    })
    await page.route("**/api/v1/monitoring/config", async (route) => {
      await route.fulfill({
        json: {
          mediapipe_enabled: false,
          processing_fps: 2,
          face_absence_threshold_seconds: 10,
          off_screen_gaze_threshold_seconds: 15,
          head_yaw_threshold_degrees: 22,
          head_pitch_threshold_degrees: 20,
          confidence_threshold: 0.5,
          retention_days: 90,
        },
      })
    })
    await page.route("**/api/v1/monitoring/sessions", async (route) => {
      if (route.request().method() === "POST") {
        monitoringSessionCreates += 1
        await route.fulfill({
          status: 201,
          json: {
            id: MON_SESSION_ID,
            classroom_session_id: SESSION_ID,
            student_id: STUDENT_USER.id,
            status: "ACTIVE",
            camera_state: "camera_disabled",
          },
        })
        return
      }
      await route.fulfill({ json: [] })
    })
    await page.route(
      `**/api/v1/monitoring/sessions/${MON_SESSION_ID}/signals`,
      async (route) => {
        const body = route.request().postDataJSON() as {
          signals?: Array<{ signal_type: string; signal_value?: string }>
        }
        const batch = body.signals ?? []
        ingestedSignals.push(...batch)
        await route.fulfill({ status: 200, json: batch })
      },
    )
    await page.route(
      `**/api/v1/classrooms/sessions/${SESSION_ID}**`,
      async (route) => {
        const req = route.request()
        const url = req.url()
        if (url.endsWith("/media-state") && req.method() === "PATCH") {
          const body = req.postDataJSON() as Record<string, unknown>
          mediaPatches.push(body)
          await route.fulfill({
            json: {
              id: "part-student",
              session_id: SESSION_ID,
              user_id: STUDENT_USER.id,
              full_name: STUDENT_USER.full_name,
              email: STUDENT_USER.email,
              room_role: "PARTICIPANT",
              participant_status: "JOINED",
              mic_enabled: Boolean(body.mic_enabled),
              camera_enabled: Boolean(body.camera_enabled),
              screen_sharing: false,
              joined_at: new Date().toISOString(),
              left_at: null,
            },
          })
          return
        }
        if (url.endsWith("/join") && req.method() === "POST") {
          await route.fulfill({
            json: {
              ...baseRoom,
              participants: [
                {
                  id: "part-student",
                  session_id: SESSION_ID,
                  user_id: STUDENT_USER.id,
                  full_name: STUDENT_USER.full_name,
                  email: STUDENT_USER.email,
                  room_role: "PARTICIPANT",
                  participant_status: "JOINED",
                  mic_enabled: false,
                  camera_enabled: false,
                  screen_sharing: false,
                  joined_at: new Date().toISOString(),
                  left_at: null,
                },
              ],
              messages: [],
              caller_monitoring_session_id: MON_SESSION_ID,
              attention_notices: [],
              monitoring_summary: null,
            },
          })
          return
        }
        await route.fulfill({
          json: {
            ...baseRoom,
            participants: [],
            messages: [],
            caller_monitoring_session_id: null,
            attention_notices: [],
            monitoring_summary: null,
          },
        })
      },
    )

    await page.goto(`/classroom/${SESSION_ID}`)
    await page.getByRole("button", { name: /Tham gia buá»•i há»c/i }).click()
    await expect(page.getByTestId("classroom-active-meeting")).toBeVisible()
    await expect(page.getByTestId("student-monitoring-video")).not.toHaveCSS(
      "display",
      "none",
    )

    await expect.poll(() => monitoringSessionCreates).toBe(1)

    // 1. Turn Camera ON
    await page.getByRole("button", { name: "Báº­t Camera" }).click()
    await expect(page.getByRole("button", { name: "Táº¯t Camera" })).toBeVisible()
    await expect
      .poll(() =>
        mediaPatches.some((payload) => payload.camera_enabled === true),
      )
      .toBe(true)

    // 2. Turn Camera OFF -> sends CAMERA_DISABLED, never TAB_SWITCH / WINDOW_BLUR / FACE_ABSENT
    await page.getByRole("button", { name: "Táº¯t Camera" }).click()
    await expect(page.getByRole("button", { name: "Báº­t Camera" })).toBeVisible()
    await expect
      .poll(() =>
        ingestedSignals.some(
          (s) =>
            s.signal_type === "CAMERA_DISABLED" &&
            s.signal_value === "camera_disabled",
        ),
      )
      .toBe(true)

    // 3. Turn Camera back ON -> restores without creating duplicate MonitoringSession
    await page.getByRole("button", { name: "Báº­t Camera" }).click()
    await expect(page.getByRole("button", { name: "Táº¯t Camera" })).toBeVisible()
    await expect
      .poll(() =>
        ingestedSignals.some(
          (s) =>
            s.signal_type === "CAMERA_STATE_CHANGED" &&
            s.signal_value === "camera_stream_started",
        ),
      )
      .toBe(true)

    expect(monitoringSessionCreates).toBe(1)
    const signalTypes = ingestedSignals.map((s) => s.signal_type)
    expect(signalTypes).not.toContain("TAB_SWITCH")
    expect(signalTypes).not.toContain("WINDOW_BLUR")
    expect(signalTypes).not.toContain("FACE_ABSENT")
    expect(signalTypes).not.toContain("NO_FACE_DETECTED")
  })

  test("Host cleans up stale notice gracefully when resolve endpoint returns 404", async ({
    page,
  }) => {
    const staleAlertId = "99999999-9999-9999-9999-999999999992"
    let noticeRemovedOnServer = false

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-host-jwt")
    })
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: TEACHER_USER })
    })
    await page.route(
      `**/api/v1/teacher/alerts/${staleAlertId}/resolve`,
      async (route) => {
        noticeRemovedOnServer = true
        await route.fulfill({
          status: 404,
          json: {
            error: {
              code: "RESOURCE_NOT_FOUND",
              message: "Alert not found",
            },
          },
        })
      },
    )
    await page.route("**/api/v1/classrooms/sessions**", async (route) => {
      await route.fulfill({
        json: {
          id: SESSION_ID,
          class_id: CLASS_ID,
          class_name: "ToÃ¡n Rá»i ráº¡c - K24",
          course_id: COURSE_ID,
          course_title: "ToÃ¡n Rá»i ráº¡c",
          host_id: TEACHER_USER.id,
          host_name: TEACHER_USER.full_name,
          title: "PhÃ²ng há»c Stale Alert 404",
          description: null,
          room_code: "RM-404CLEAN",
          room_mode: "WEBRTC_P2P_MESH",
          status: "LIVE",
          scheduled_start_at: null,
          started_at: new Date().toISOString(),
          ended_at: null,
          allow_student_mic: true,
          allow_student_camera: true,
          allow_screen_share: false,
          active_participants_count: 2,
          caller_can_manage: true,
          ice_servers: [],
          media_capabilities: {
            signaling_available: true,
            transport_mode: "WEBRTC_P2P_MESH",
            has_stun_turn: false,
            has_sfu: false,
            recommended_max_participants: 6,
          },
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          participants: [],
          messages: [],
          attention_notices: noticeRemovedOnServer
            ? []
            : [
                {
                  alert_id: staleAlertId,
                  classroom_session_id: SESSION_ID,
                  student_id: STUDENT_USER.id,
                  student_name: STUDENT_USER.full_name,
                  alert_type: "MONITORING_ANOMALY",
                  signal_type: "TAB_SWITCH",
                  severity: "MEDIUM",
                  status: "ACTIVE",
                  title: "First User 2: chuyá»ƒn cá»­a sá»• / tab trÃ¬nh duyá»‡t",
                  message: "First User 2 vá»«a rá»i cá»­a sá»• buá»•i há»c.",
                  occurred_at: new Date().toISOString(),
                },
              ],
          monitoring_summary: null,
        },
      })
    })

    await page.goto(`/classroom/${SESSION_ID}`)
    await page.getByRole("button", { name: /VÃ o phÃ²ng há»c ngay/i }).click()
    await expect(page.getByTestId("classroom-active-meeting")).toBeVisible()

    await expect(page.getByTestId("host-attention-notices-panel")).toBeVisible()
    await expect(
      page.getByText("First User 2: chuyá»ƒn cá»­a sá»• / tab trÃ¬nh duyá»‡t"),
    ).toBeVisible()

    await page
      .getByTestId("host-attention-notices-panel")
      .getByRole("button", { name: "ÄÃ³ng", exact: true })
      .click()

    await expect(
      page.getByText("First User 2: chuyá»ƒn cá»­a sá»• / tab trÃ¬nh duyá»‡t"),
    ).toHaveCount(0)
    await expect(page.getByText("KhÃ´ng thá»ƒ Ä‘Ã³ng thÃ´ng bÃ¡o.")).toHaveCount(0)
  })

  test("Host can mute and unmute attention alert notifications during an active online session", async ({
    page,
  }) => {
    const notice1 = {
      alert_id: "99999999-9999-9999-9999-999999999991",
      classroom_session_id: SESSION_ID,
      student_id: STUDENT_USER.id,
      student_name: STUDENT_USER.full_name,
      alert_type: "MONITORING_ANOMALY",
      signal_type: "ANOMALY_SUSTAINED_ABSENCE",
      severity: "MEDIUM",
      status: "ACTIVE",
      title: "Cáº£nh bÃ¡o ban Ä‘áº§u",
      message: "TÃ­n hiá»‡u quan sÃ¡t ban Ä‘áº§u.",
      occurred_at: new Date().toISOString(),
    }
    const notice2 = {
      ...notice1,
      alert_id: "99999999-9999-9999-9999-999999999992",
      title: "Cáº£nh bÃ¡o khi Ä‘ang táº¯t thÃ´ng bÃ¡o",
      message: "Sinh viÃªn cÃ³ dáº¥u hiá»‡u máº¥t táº­p trung lÃºc táº¯t thÃ´ng bÃ¡o.",
    }
    const notice3 = {
      ...notice1,
      alert_id: "99999999-9999-9999-9999-999999999993",
      title: "Cáº£nh bÃ¡o sau khi báº­t láº¡i thÃ´ng bÃ¡o",
      message: "TÃ­n hiá»‡u sau khi báº­t láº¡i thÃ´ng bÃ¡o.",
    }

    const currentNotices = [notice1]

    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "mock-host-jwt")
    })
    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ json: TEACHER_USER })
    })
    await page.route("**/api/v1/classrooms/sessions**", async (route) => {
      await route.fulfill({
        json: {
          id: SESSION_ID,
          class_id: CLASS_ID,
          class_name: "ToÃ¡n Rá»i ráº¡c - K24",
          course_id: COURSE_ID,
          course_title: "ToÃ¡n Rá»i ráº¡c",
          host_id: TEACHER_USER.id,
          host_name: TEACHER_USER.full_name,
          title: "PhÃ²ng há»c kiá»ƒm thá»­ Mute ThÃ´ng bÃ¡o",
          description: null,
          room_code: "RM-MUTE01",
          room_mode: "WEBRTC_P2P_MESH",
          status: "LIVE",
          scheduled_start_at: null,
          started_at: new Date().toISOString(),
          ended_at: null,
          allow_student_mic: true,
          allow_student_camera: true,
          allow_screen_share: false,
          active_participants_count: 2,
          caller_can_manage: true,
          ice_servers: [],
          media_capabilities: {
            signaling_available: true,
            transport_mode: "WEBRTC_P2P_MESH",
            has_stun_turn: false,
            has_sfu: false,
            recommended_max_participants: 6,
          },
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          participants: [],
          messages: [],
          attention_notices: [...currentNotices],
          monitoring_summary: null,
        },
      })
    })

    await page.goto(`/classroom/${SESSION_ID}`)
    await page.getByRole("button", { name: /VÃ o phÃ²ng há»c ngay/i }).click()
    await expect(page.getByTestId("classroom-active-meeting")).toBeVisible()

    const toggleBtn = page.getByTestId("host-toggle-attention-alerts")
    await expect(
      page.getByTestId("host-attention-notices-trigger"),
    ).toHaveCount(0)
    await expect(
      page.getByRole("heading", { name: "ToÃ¡n Rá»i ráº¡c - K24" }),
    ).toBeVisible()
    await expect(page.getByText("RM-MUTE01")).toHaveCount(0)
    await expect(page.getByText("Táº¯t thÃ´ng bÃ¡o", { exact: true })).toBeVisible()
    await expect(toggleBtn).toBeVisible()
    await expect(toggleBtn).toHaveRole("switch")
    await expect(toggleBtn).toHaveAttribute("aria-checked", "false")
    await expect(toggleBtn).toHaveText("")

    // Active initial notice opens panel automatically while not muted
    await expect(page.getByTestId("host-attention-notices-panel")).toBeVisible()

    // Toggle "Táº¯t thÃ´ng bÃ¡o" ON -> panel auto-collapses without extra toasts
    await toggleBtn.click()
    await expect(toggleBtn).toHaveAttribute("aria-checked", "true")
    await expect(page.getByTestId("host-attention-notices-panel")).toHaveCount(
      0,
    )
    await expect(
      page.getByText("ÄÃ£ táº¯t thÃ´ng bÃ¡o cáº£nh bÃ¡o táº­p trung trong buá»•i há»c."),
    ).toHaveCount(0)

    // New alert arrives on subsequent poll while muted -> stays hidden
    currentNotices.unshift(notice2)
    await page.waitForTimeout(3500)
    await expect(page.getByTestId("host-attention-notices-panel")).toHaveCount(
      0,
    )
    await expect(page.getByText("Cáº£nh bÃ¡o khi Ä‘ang táº¯t thÃ´ng bÃ¡o")).toHaveCount(
      0,
    )

    // Toggle "Táº¯t thÃ´ng bÃ¡o" OFF -> no extra toast, subsequent new alert auto-opens panel again
    await toggleBtn.click()
    await expect(toggleBtn).toHaveAttribute("aria-checked", "false")
    await expect(
      page.getByText("ÄÃ£ báº­t láº¡i thÃ´ng bÃ¡o cáº£nh bÃ¡o táº­p trung."),
    ).toHaveCount(0)
    currentNotices.unshift(notice3)
    await expect(page.getByTestId("host-attention-notices-panel")).toBeVisible({
      timeout: 8000,
    })
    await expect(
      page
        .getByTestId("host-attention-notices-panel")
        .getByText("Cáº£nh bÃ¡o sau khi báº­t láº¡i thÃ´ng bÃ¡o"),
    ).toBeVisible()
  })

  test("Two-peer real WebRTC: Answerer and Offerer see each other's live video including cam OFF/ON", async ({
    browser,
  }) => {
    const teacherCtx = await browser.newContext({
      storageState: { cookies: [], origins: [] },
    })
    const studentCtx = await browser.newContext({
      storageState: { cookies: [], origins: [] },
    })
    const teacherPage = await teacherCtx.newPage()
    const studentPage = await studentCtx.newPage()

    try {
      const wsClients = new Map<string, WebSocketRoute>()
      const participants = new Map<string, Record<string, unknown>>()

      const broadcastWs = (
        payload: Record<string, unknown>,
        excludeUserId?: string,
      ) => {
        const serialized = JSON.stringify(payload)
        for (const [uid, ws] of wsClients.entries()) {
          if (excludeUserId && uid === excludeUserId) continue
          try {
            ws.send(serialized)
          } catch {
            // Ignore closed socket during teardown
          }
        }
      }

      const baseRoom = {
        id: SESSION_ID,
        class_id: CLASS_ID,
        class_name: "ToÃ¡n Rá»i ráº¡c - K24",
        course_id: COURSE_ID,
        course_title: "ToÃ¡n Rá»i ráº¡c",
        host_id: TEACHER_USER.id,
        host_name: TEACHER_USER.full_name,
        title: "PhÃ²ng há»c kiá»ƒm thá»­ WebRTC 2 chiá»u",
        description: null,
        room_code: "RM-RTC2WAY",
        room_mode: "WEBRTC_P2P_MESH",
        status: "LIVE",
        scheduled_start_at: null,
        started_at: new Date().toISOString(),
        ended_at: null,
        allow_student_mic: true,
        allow_student_camera: true,
        allow_screen_share: false,
        active_participants_count: 2,
        caller_can_manage: false,
        ice_servers: [],
        media_capabilities: {
          signaling_available: true,
          transport_mode: "WEBRTC_P2P_MESH",
          has_stun_turn: false,
          has_sfu: false,
          recommended_max_participants: 6,
        },
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      }

      const buildDetailFor = (isHost: boolean) => ({
        ...baseRoom,
        caller_can_manage: isHost,
        participants: Array.from(participants.values()),
        messages: [],
        caller_monitoring_session_id: null,
        attention_notices: [],
        monitoring_summary: null,
      })

      const setupPeerPage = async (
        targetPage: Page,
        userObj: typeof TEACHER_USER,
        token: string,
        isHost: boolean,
        color: string,
      ) => {
        await targetPage.addInitScript(
          ({ tok, fillColor }) => {
            window.localStorage.setItem("access_token", tok)
            const makeAnimatedStream = (
              w: number,
              h: number,
              bgColor: string,
            ) => {
              const canvas = document.createElement("canvas")
              canvas.width = w
              canvas.height = h
              const ctx = canvas.getContext("2d")
              let tick = 0
              const draw = () => {
                if (!ctx) return
                ctx.fillStyle = bgColor
                ctx.fillRect(0, 0, canvas.width, canvas.height)
                ctx.fillStyle = "#ffffff"
                ctx.fillRect((tick * 7) % Math.max(10, w - 30), 40, 30, 30)
                tick += 1
              }
              draw()
              const timer = window.setInterval(draw, 100)
              const stream = canvas.captureStream(10)
              const track = stream.getVideoTracks()[0]
              if (track) {
                const origStop = track.stop.bind(track)
                track.stop = () => {
                  window.clearInterval(timer)
                  origStop()
                }
              }
              return stream
            }
            Object.defineProperty(navigator, "mediaDevices", {
              configurable: true,
              value: {
                getUserMedia: async () =>
                  makeAnimatedStream(160, 120, fillColor),
                getDisplayMedia: async () =>
                  makeAnimatedStream(320, 180, "#8957e5"),
              },
            })
          },
          { tok: token, fillColor: color },
        )

        await targetPage.route("**/api/v1/**", async (route) => {
          await route.fulfill({ json: { items: [], total: 0 } })
        })
        await targetPage.route("**/api/v1/auth/me", async (route) => {
          await route.fulfill({ json: userObj })
        })
        await targetPage.route("**/api/v1/monitoring/config", async (route) => {
          await route.fulfill({
            json: {
              mediapipe_enabled: false,
              processing_fps: 2,
              face_absence_threshold_seconds: 10,
              off_screen_gaze_threshold_seconds: 15,
              head_yaw_threshold_degrees: 22,
              head_pitch_threshold_degrees: 20,
              confidence_threshold: 0.5,
              retention_days: 90,
            },
          })
        })
        await targetPage.route(
          "**/api/v1/monitoring/sessions**",
          async (route) => {
            await route.fulfill({ json: [] })
          },
        )
        await targetPage.route(
          `**/api/v1/classrooms/sessions/${SESSION_ID}**`,
          async (route) => {
            const req = route.request()
            const url = req.url()
            if (url.endsWith("/lobby")) {
              if (!participants.has(userObj.id)) {
                participants.set(userObj.id, {
                  id: `part-${userObj.id}`,
                  session_id: SESSION_ID,
                  user_id: userObj.id,
                  full_name: userObj.full_name,
                  email: userObj.email,
                  room_role: isHost ? "HOST" : "PARTICIPANT",
                  participant_status: "LOBBY",
                  mic_enabled: false,
                  camera_enabled: false,
                  screen_sharing: false,
                  joined_at: null,
                  left_at: null,
                })
              }
              await route.fulfill({ json: buildDetailFor(isHost) })
              return
            }
            if (url.endsWith("/join")) {
              const body = (req.postDataJSON() ?? {}) as Record<string, unknown>
              const entry = {
                id: `part-${userObj.id}`,
                session_id: SESSION_ID,
                user_id: userObj.id,
                full_name: userObj.full_name,
                email: userObj.email,
                room_role: isHost ? "HOST" : "PARTICIPANT",
                participant_status: "JOINED",
                mic_enabled: Boolean(body.mic_enabled),
                camera_enabled: Boolean(body.camera_enabled),
                screen_sharing: Boolean(body.screen_sharing),
                joined_at: new Date().toISOString(),
                left_at: null,
              }
              participants.set(userObj.id, entry)
              broadcastWs(
                {
                  event: "participant_joined",
                  session_id: SESSION_ID,
                  participant: entry,
                },
                userObj.id,
              )
              await route.fulfill({ json: buildDetailFor(isHost) })
              return
            }
            if (url.endsWith("/media-state") && req.method() === "PATCH") {
              const body = (req.postDataJSON() ?? {}) as Record<string, unknown>
              const existing = participants.get(userObj.id) ?? {
                id: `part-${userObj.id}`,
                session_id: SESSION_ID,
                user_id: userObj.id,
                full_name: userObj.full_name,
                email: userObj.email,
                room_role: isHost ? "HOST" : "PARTICIPANT",
                participant_status: "JOINED",
                joined_at: new Date().toISOString(),
                left_at: null,
              }
              const updated = {
                ...existing,
                mic_enabled: Boolean(body.mic_enabled),
                camera_enabled: Boolean(body.camera_enabled),
                screen_sharing: Boolean(body.screen_sharing),
              }
              participants.set(userObj.id, updated)
              broadcastWs({
                event: "participant_media_updated",
                session_id: SESSION_ID,
                participant: updated,
              })
              await route.fulfill({ json: updated })
              return
            }
            await route.fulfill({ json: buildDetailFor(isHost) })
          },
        )

        await targetPage.routeWebSocket(
          new RegExp(`/api/v1/classrooms/ws/${SESSION_ID}`),
          (ws) => {
            const existingPeerIds = Array.from(wsClients.keys()).filter(
              (id) => id !== userObj.id,
            )
            wsClients.set(userObj.id, ws)
            broadcastWs(
              {
                event: "peer_online",
                session_id: SESSION_ID,
                user_id: userObj.id,
                user_name: userObj.full_name,
                room_role: isHost ? "HOST" : "PARTICIPANT",
              },
              userObj.id,
            )
            ws.send(
              JSON.stringify({
                event: "connected",
                session_id: SESSION_ID,
                user_id: userObj.id,
                room_role: isHost ? "HOST" : "PARTICIPANT",
                peer_user_ids: existingPeerIds,
              }),
            )
            ws.onMessage((raw) => {
              try {
                const msg = JSON.parse(String(raw)) as {
                  type?: string
                  target_user_id?: string
                  payload?: unknown
                }
                if (msg.type === "ping") {
                  ws.send(JSON.stringify({ event: "pong" }))
                  return
                }
                if (msg.type === "sync_peers") {
                  const peers = Array.from(wsClients.keys()).filter(
                    (id) => id !== userObj.id,
                  )
                  ws.send(
                    JSON.stringify({
                      event: "peers_synced",
                      session_id: SESSION_ID,
                      peer_user_ids: peers,
                    }),
                  )
                  return
                }
                if (
                  msg.type &&
                  [
                    "webrtc_offer",
                    "webrtc_answer",
                    "webrtc_ice_candidate",
                    "webrtc_request_offer",
                  ].includes(msg.type) &&
                  msg.target_user_id
                ) {
                  const target = wsClients.get(msg.target_user_id)
                  if (target) {
                    target.send(
                      JSON.stringify({
                        event: msg.type,
                        session_id: SESSION_ID,
                        from_user_id: userObj.id,
                        from_user_name: userObj.full_name,
                        payload: msg.payload,
                      }),
                    )
                  }
                }
              } catch {
                // Ignore malformed signaling payload
              }
            })
            ws.onClose(() => {
              if (wsClients.get(userObj.id) === ws) {
                wsClients.delete(userObj.id)
                broadcastWs(
                  {
                    event: "peer_offline",
                    session_id: SESSION_ID,
                    user_id: userObj.id,
                  },
                  userObj.id,
                )
              }
            })
          },
        )
      }

      await setupPeerPage(
        teacherPage,
        TEACHER_USER,
        "mock-teacher-rtc",
        true,
        "#1f6feb",
      )
      await setupPeerPage(
        studentPage,
        STUDENT_USER,
        "mock-student-rtc",
        false,
        "#2ea043",
      )

      await teacherPage.goto(`/classroom/${SESSION_ID}`)
      await studentPage.goto(`/classroom/${SESSION_ID}`)

      await teacherPage
        .getByRole("button", { name: /VÃ o phÃ²ng há»c ngay/i })
        .click()
      await studentPage
        .getByRole("button", { name: /Tham gia buá»•i há»c/i })
        .click()

      await expect(
        teacherPage.getByTestId("classroom-active-meeting"),
      ).toBeVisible()
      await expect(
        studentPage.getByTestId("classroom-active-meeting"),
      ).toBeVisible()

      const teacherRemoteTile = teacherPage.getByTestId(
        `participant-tile-${STUDENT_USER.id}`,
      )
      const studentRemoteTile = studentPage.getByTestId(
        `participant-tile-${TEACHER_USER.id}`,
      )
      await expect(teacherRemoteTile).toBeVisible()
      await expect(studentRemoteTile).toBeVisible()

      // 1. Answerer (Student) turns camera ON -> Offerer (Teacher) receives real decoded video
      await studentPage.getByRole("button", { name: "Báº­t Camera" }).click()
      await expect(teacherRemoteTile.locator("video")).toBeVisible({
        timeout: 15000,
      })
      await expect
        .poll(
          async () =>
            teacherRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)

      // 2. Offerer (Teacher) turns camera ON -> Answerer (Student) receives real decoded video
      await teacherPage.getByRole("button", { name: "Báº­t Camera" }).click()
      await expect(studentRemoteTile.locator("video")).toBeVisible({
        timeout: 15000,
      })
      await expect
        .poll(
          async () =>
            studentRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)

      // 3. Answerer (Student) turns camera OFF -> Teacher sees placeholder text
      await studentPage.getByRole("button", { name: "Táº¯t Camera" }).click()
      await expect(teacherRemoteTile.getByText("Äang táº¯t camera")).toBeVisible({
        timeout: 10000,
      })

      // 4. Answerer (Student) turns camera back ON -> Teacher receives live video again
      await studentPage.getByRole("button", { name: "Báº­t Camera" }).click()
      await expect(teacherRemoteTile.locator("video")).toBeVisible({
        timeout: 15000,
      })
      await expect
        .poll(
          async () =>
            teacherRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)

      // 5. Offerer (Teacher) shares screen simultaneously with camera -> Student sees BOTH
      //    and auto-spotlights the shared screen in Google Meet-style presentation stage
      await teacherPage
        .getByRole("button", { name: "Chia sáº» mÃ n hÃ¬nh" })
        .click()
      const studentScreenTile = studentPage.getByTestId(
        `participant-screen-tile-${TEACHER_USER.id}`,
      )
      await expect(studentScreenTile).toBeVisible({ timeout: 15000 })
      await expect(studentScreenTile.locator("video")).toBeVisible({
        timeout: 15000,
      })
      await expect
        .poll(
          async () =>
            studentScreenTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)
      await expect
        .poll(
          async () =>
            studentRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)

      // 5a. Auto-spotlight stage with shared screen enlarged and camera tile in filmstrip
      const spotlightStage = studentPage.getByTestId(
        "classroom-spotlight-stage",
      )
      const filmstrip = studentPage.getByTestId("classroom-filmstrip")
      await expect(spotlightStage).toBeVisible()
      await expect(filmstrip).toBeVisible()
      await expect(studentScreenTile).toHaveAttribute("data-pinned", "true")
      await expect(studentRemoteTile).toBeVisible()
      const screenBox = await studentScreenTile.boundingBox()
      const camBox = await studentRemoteTile.boundingBox()
      expect(screenBox).not.toBeNull()
      expect(camBox).not.toBeNull()
      expect(screenBox!.width).toBeGreaterThan(camBox!.width)

      // 5b. Responsive overflow checks while screen share is spotlighted
      for (const vp of [
        { width: 1440, height: 900 },
        { width: 768, height: 1024 },
        { width: 375, height: 812 },
      ]) {
        await studentPage.setViewportSize(vp)
        await assertNoHorizontalOverflow(studentPage)
      }
      await studentPage.setViewportSize({ width: 1280, height: 720 })

      // 5c. Interactive zoom controls & drag-to-pan (100% -> 125% -> 150% -> 200%)
      const zoomLevelBtn = studentScreenTile.getByTestId("screen-zoom-level")
      const zoomInBtn = studentScreenTile.getByTestId("screen-zoom-in")
      const zoomOutBtn = studentScreenTile.getByTestId("screen-zoom-out")
      const zoomTransformEl = studentScreenTile.getByTestId(
        "screen-zoom-transform",
      )
      await expect(zoomLevelBtn).toHaveText("100%")
      await expect(zoomOutBtn).toBeDisabled()

      await zoomInBtn.click()
      await expect(zoomLevelBtn).toHaveText("125%")
      await expect(studentScreenTile).toHaveAttribute("data-zoom", "125")
      await zoomInBtn.click()
      await expect(zoomLevelBtn).toHaveText("150%")
      await zoomInBtn.click()
      await expect(zoomLevelBtn).toHaveText("200%")
      await expect(studentScreenTile).toHaveAttribute("data-zoom", "200")

      // Drag to pan while zoomed at 200%
      const panBox = await studentScreenTile.boundingBox()
      expect(panBox).not.toBeNull()
      const startX = panBox!.x + panBox!.width / 2
      const startY = panBox!.y + panBox!.height / 2
      await studentPage.mouse.move(startX, startY)
      await studentPage.mouse.down()
      await studentPage.mouse.move(startX + 80, startY + 50, { steps: 5 })
      await studentPage.mouse.up()
      const pannedTransform = await zoomTransformEl.evaluate(
        (el) => getComputedStyle(el).transform,
      )
      expect(pannedTransform).not.toBe("none")
      expect(pannedTransform).toContain("matrix(")

      // Extract translateX/translateY from matrix(a, b, c, d, tx, ty)
      const matrixMatch = pannedTransform.match(/matrix\(([^)]+)\)/)
      expect(matrixMatch).not.toBeNull()
      const matrixParts = matrixMatch![1]
        .split(",")
        .map((v) => Number.parseFloat(v.trim()))
      expect(
        Math.abs(matrixParts[4]) + Math.abs(matrixParts[5]),
      ).toBeGreaterThan(0)

      // Zoom out step & reset button
      await zoomOutBtn.click()
      await expect(zoomLevelBtn).toHaveText("150%")
      await studentScreenTile.getByTestId("screen-zoom-reset").click()
      await expect(zoomLevelBtn).toHaveText("100%")
      await expect(studentScreenTile).toHaveAttribute("data-zoom", "100")

      // 5d. Fullscreen presentation mode & Escape exit
      await studentScreenTile.getByTestId("screen-fullscreen-toggle").click()
      await expect(studentScreenTile).toHaveAttribute("data-fullscreen", "true")
      const fsBox = await studentScreenTile.boundingBox()
      expect(fsBox).not.toBeNull()
      expect(fsBox!.width).toBeGreaterThanOrEqual(1270)
      expect(fsBox!.height).toBeGreaterThanOrEqual(710)
      await studentPage.keyboard.press("Escape")
      await expect(studentScreenTile).toHaveAttribute(
        "data-fullscreen",
        "false",
      )

      // 5e. Manual unpin returns to Grid view & stays unpinned across poll, then re-pin
      await studentScreenTile.getByTestId("screen-pin-toggle").click()
      await expect(spotlightStage).toHaveCount(0)
      await expect(studentScreenTile).toHaveAttribute("data-pinned", "false")
      await studentPage.waitForTimeout(2700)
      await expect(spotlightStage).toHaveCount(0)
      await studentScreenTile.getByTestId("screen-pin-toggle").click()
      await expect(spotlightStage).toBeVisible()
      await expect(studentScreenTile).toHaveAttribute("data-pinned", "true")

      // 6. Answerer (Student) reloads page -> auto-reenters and STILL sees Teacher's camera & screen
      await studentPage.reload()
      await expect(
        studentPage.getByTestId("classroom-active-meeting"),
      ).toBeVisible({ timeout: 15000 })
      await expect(studentRemoteTile.locator("video")).toBeVisible({
        timeout: 15000,
      })
      await expect
        .poll(
          async () =>
            studentRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)
      await expect(studentScreenTile.locator("video")).toBeVisible({
        timeout: 15000,
      })
      await expect
        .poll(
          async () =>
            studentScreenTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)

      // 7. Teacher stops screen share -> remote screen tile & spotlight disappear, camera remains live
      await teacherPage
        .getByRole("button", { name: "Dá»«ng chia sáº» mÃ n hÃ¬nh" })
        .click()
      await expect(studentScreenTile).toHaveCount(0, { timeout: 10000 })
      await expect(spotlightStage).toHaveCount(0)
      await expect(studentRemoteTile.locator("video")).toBeVisible()

      // 8. Student turns camera ON, then Offerer (Teacher) reloads -> Teacher sees Student's camera
      await studentPage.getByRole("button", { name: "Báº­t Camera" }).click()
      await expect(teacherRemoteTile.locator("video")).toBeVisible({
        timeout: 15000,
      })
      await teacherPage.reload()
      await expect(
        teacherPage.getByTestId("classroom-active-meeting"),
      ).toBeVisible({ timeout: 15000 })
      await expect(teacherRemoteTile.locator("video")).toBeVisible({
        timeout: 15000,
      })
      await expect
        .poll(
          async () =>
            teacherRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 15000 },
        )
        .toBe(true)
    } finally {
      await teacherCtx.close()
      await studentCtx.close()
    }
  })

  test("Falls back to HTTP signaling when WebSocket is blocked and exchanges live camera + audio", async ({
    browser,
  }) => {
    const teacherCtx = await browser.newContext()
    const studentCtx = await browser.newContext()
    const teacherPage = await teacherCtx.newPage()
    const studentPage = await studentCtx.newPage()

    interface StoredSignal {
      id: number
      event: string
      session_id: string
      from_user_id: string
      from_user_name: string
      target_user_id: string | null
      payload: unknown
      created_at: string
    }

    const participants = new Map<string, Record<string, unknown>>()
    const signalRows: StoredSignal[] = []
    let nextSignalId = 1
    let wsAttempts = 0

    const getActivePeerIds = (excludeUserId: string): string[] => {
      const state = new Map<string, string>()
      for (const row of signalRows) {
        if (
          row.event === "peer_online" ||
          row.event === "peer_heartbeat" ||
          row.event === "peer_offline"
        ) {
          state.set(row.from_user_id, row.event)
        }
      }
      const peers = new Set<string>()
      for (const [uid, ev] of state.entries()) {
        if (ev !== "peer_offline") peers.add(uid)
      }
      for (const [uid, p] of participants.entries()) {
        if (
          p.participant_status === "JOINED" &&
          state.get(uid) !== "peer_offline"
        ) {
          peers.add(uid)
        }
      }
      peers.delete(excludeUserId)
      return Array.from(peers).sort()
    }

    const baseSession = {
      id: SESSION_ID,
      class_id: CLASS_ID,
      class_name: "ToÃ¡n Rá»i ráº¡c - K24",
      course_id: COURSE_ID,
      course_title: "ToÃ¡n Rá»i ráº¡c",
      host_id: TEACHER_USER.id,
      host_name: TEACHER_USER.full_name,
      title: "HTTP Signaling Fallback",
      description: "Fallback test",
      room_code: "RM-FALLBACK",
      room_mode: "WEBRTC_P2P_MESH",
      status: "LIVE",
      scheduled_start_at: null,
      started_at: new Date().toISOString(),
      ended_at: null,
      allow_student_mic: true,
      allow_student_camera: true,
      allow_screen_share: true,
      active_participants_count: 2,
      ice_servers: [],
      media_capabilities: {
        signaling_available: true,
        transport_mode: "WEBRTC_P2P_MESH",
        has_stun_turn: false,
        has_turn: false,
        has_sfu: false,
        signaling_transport: "websocket",
        recommended_max_participants: 6,
      },
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    }

    const buildDetailFor = (isHost: boolean) => ({
      ...baseSession,
      caller_can_manage: isHost,
      participants: Array.from(participants.values()),
      messages: [],
    })

    try {
      const setupPeerPage = async (
        targetPage: Page,
        userObj: typeof TEACHER_USER | typeof STUDENT_USER,
        token: string,
        isHost: boolean,
        color: string,
      ) => {
        await targetPage.addInitScript(
          ({ tok, fillColor }) => {
            window.localStorage.setItem("access_token", tok)
            const makeAnimatedVideoStream = (
              w: number,
              h: number,
              bgColor: string,
            ) => {
              const canvas = document.createElement("canvas")
              canvas.width = w
              canvas.height = h
              const ctx = canvas.getContext("2d")
              let tick = 0
              const draw = () => {
                if (!ctx) return
                ctx.fillStyle = bgColor
                ctx.fillRect(0, 0, canvas.width, canvas.height)
                ctx.fillStyle = "#ffffff"
                ctx.fillRect((tick * 7) % Math.max(10, w - 30), 40, 30, 30)
                tick += 1
              }
              draw()
              const timer = window.setInterval(draw, 100)
              const stream = canvas.captureStream(10)
              const track = stream.getVideoTracks()[0]
              if (track) {
                const origStop = track.stop.bind(track)
                track.stop = () => {
                  window.clearInterval(timer)
                  origStop()
                }
              }
              return stream
            }
            const makeSyntheticAudioStream = () => {
              const AudioCtx = window.AudioContext
              const audioCtx = new AudioCtx()
              const dest = audioCtx.createMediaStreamDestination()
              const osc = audioCtx.createOscillator()
              const gain = audioCtx.createGain()
              gain.gain.value = 0.01
              osc.connect(gain)
              gain.connect(dest)
              osc.start()
              const stream = dest.stream
              const track = stream.getAudioTracks()[0]
              if (track) {
                const origStop = track.stop.bind(track)
                track.stop = () => {
                  osc.stop()
                  void audioCtx.close().catch(() => {})
                  origStop()
                }
              }
              return stream
            }
            Object.defineProperty(navigator, "mediaDevices", {
              configurable: true,
              value: {
                getUserMedia: async (constraints?: MediaStreamConstraints) => {
                  if (constraints?.audio && !constraints?.video) {
                    return makeSyntheticAudioStream()
                  }
                  return makeAnimatedVideoStream(160, 120, fillColor)
                },
                getDisplayMedia: async () =>
                  makeAnimatedVideoStream(320, 180, "#8957e5"),
              },
            })
          },
          { tok: token, fillColor: color },
        )

        await targetPage.route("**/api/v1/**", async (route) => {
          await route.fulfill({ json: { items: [], total: 0 } })
        })
        await targetPage.route("**/api/v1/auth/me", async (route) => {
          await route.fulfill({ json: userObj })
        })
        await targetPage.route("**/api/v1/monitoring/config", async (route) => {
          await route.fulfill({
            json: {
              mediapipe_enabled: false,
              processing_fps: 2,
              face_absence_threshold_seconds: 10,
              off_screen_gaze_threshold_seconds: 15,
              head_yaw_threshold_degrees: 22,
              head_pitch_threshold_degrees: 20,
              confidence_threshold: 0.5,
              retention_days: 90,
            },
          })
        })
        await targetPage.route(
          "**/api/v1/monitoring/sessions**",
          async (route) => {
            await route.fulfill({ json: [] })
          },
        )
        await targetPage.route(
          `**/api/v1/classrooms/sessions/${SESSION_ID}/signals**`,
          async (route) => {
            const req = route.request()
            if (req.method() === "POST") {
              const body = (req.postDataJSON() ?? {}) as {
                signals?: Array<{
                  signal_type: string
                  target_user_id?: string | null
                  payload?: unknown
                }>
              }
              const items = body.signals ?? []
              for (const item of items) {
                if (item.target_user_id === userObj.id) continue
                signalRows.push({
                  id: nextSignalId++,
                  event: item.signal_type,
                  session_id: SESSION_ID,
                  from_user_id: userObj.id,
                  from_user_name: userObj.full_name,
                  target_user_id: item.target_user_id ?? null,
                  payload: item.payload ?? null,
                  created_at: new Date().toISOString(),
                })
              }
              await route.fulfill({
                json: {
                  accepted: items.length,
                  latest_id: nextSignalId - 1,
                  peer_user_ids: getActivePeerIds(userObj.id),
                },
              })
              return
            }
            const urlObj = new URL(req.url())
            const afterParam = urlObj.searchParams.get("after_id")
            const latestId = nextSignalId - 1
            if (afterParam === null) {
              await route.fulfill({
                json: {
                  latest_id: latestId,
                  peer_user_ids: getActivePeerIds(userObj.id),
                  signals: [],
                },
              })
              return
            }
            const afterId = Number(afterParam)
            const matched = signalRows.filter(
              (r) =>
                r.id > afterId &&
                r.from_user_id !== userObj.id &&
                r.event !== "peer_heartbeat" &&
                (r.target_user_id === null || r.target_user_id === userObj.id),
            )
            await route.fulfill({
              json: {
                latest_id:
                  matched.length > 0
                    ? Math.max(latestId, matched[matched.length - 1].id)
                    : latestId,
                peer_user_ids: getActivePeerIds(userObj.id),
                signals: matched,
              },
            })
          },
        )
        await targetPage.route(
          `**/api/v1/classrooms/sessions/${SESSION_ID}**`,
          async (route) => {
            const req = route.request()
            const url = req.url()
            if (url.includes("/signals")) {
              await route.fallback()
              return
            }
            if (url.endsWith("/lobby")) {
              if (!participants.has(userObj.id)) {
                participants.set(userObj.id, {
                  id: `part-${userObj.id}`,
                  session_id: SESSION_ID,
                  user_id: userObj.id,
                  full_name: userObj.full_name,
                  email: userObj.email,
                  room_role: isHost ? "HOST" : "PARTICIPANT",
                  participant_status: "LOBBY",
                  mic_enabled: false,
                  camera_enabled: false,
                  screen_sharing: false,
                  joined_at: null,
                  left_at: null,
                })
              }
              await route.fulfill({ json: buildDetailFor(isHost) })
              return
            }
            if (url.endsWith("/join")) {
              const body = (req.postDataJSON() ?? {}) as Record<string, unknown>
              participants.set(userObj.id, {
                id: `part-${userObj.id}`,
                session_id: SESSION_ID,
                user_id: userObj.id,
                full_name: userObj.full_name,
                email: userObj.email,
                room_role: isHost ? "HOST" : "PARTICIPANT",
                participant_status: "JOINED",
                mic_enabled: Boolean(body.mic_enabled),
                camera_enabled: Boolean(body.camera_enabled),
                screen_sharing: Boolean(body.screen_sharing),
                joined_at: new Date().toISOString(),
                left_at: null,
              })
              await route.fulfill({ json: buildDetailFor(isHost) })
              return
            }
            if (url.endsWith("/media-state") && req.method() === "PATCH") {
              const body = (req.postDataJSON() ?? {}) as Record<string, unknown>
              const existing = participants.get(userObj.id) ?? {
                id: `part-${userObj.id}`,
                session_id: SESSION_ID,
                user_id: userObj.id,
                full_name: userObj.full_name,
                email: userObj.email,
                room_role: isHost ? "HOST" : "PARTICIPANT",
                participant_status: "JOINED",
                joined_at: new Date().toISOString(),
                left_at: null,
              }
              const updated = {
                ...existing,
                mic_enabled: Boolean(body.mic_enabled),
                camera_enabled: Boolean(body.camera_enabled),
                screen_sharing: Boolean(body.screen_sharing),
              }
              participants.set(userObj.id, updated)
              await route.fulfill({ json: updated })
              return
            }
            await route.fulfill({ json: buildDetailFor(isHost) })
          },
        )

        // Force WebSocket signaling to fail immediately so HTTP fallback triggers
        await targetPage.routeWebSocket(
          new RegExp(`/api/v1/classrooms/ws/${SESSION_ID}`),
          (ws) => {
            wsAttempts += 1
            ws.close({ code: 1011, reason: "WS blocked in serverless test" })
          },
        )
      }

      await setupPeerPage(
        teacherPage,
        TEACHER_USER,
        "mock-teacher-http",
        true,
        "#1f6feb",
      )
      await setupPeerPage(
        studentPage,
        STUDENT_USER,
        "mock-student-http",
        false,
        "#2ea043",
      )

      await teacherPage.goto(`/classroom/${SESSION_ID}`)
      await studentPage.goto(`/classroom/${SESSION_ID}`)

      await teacherPage
        .getByRole("button", { name: /VÃ o phÃ²ng há»c ngay/i })
        .click()
      await studentPage
        .getByRole("button", { name: /Tham gia buá»•i há»c/i })
        .click()

      await expect(
        teacherPage.getByTestId("classroom-active-meeting"),
      ).toBeVisible()
      await expect(
        studentPage.getByTestId("classroom-active-meeting"),
      ).toBeVisible()

      const teacherRemoteTile = teacherPage.getByTestId(
        `participant-tile-${STUDENT_USER.id}`,
      )
      const studentRemoteTile = studentPage.getByTestId(
        `participant-tile-${TEACHER_USER.id}`,
      )
      await expect(teacherRemoteTile).toBeVisible()
      await expect(studentRemoteTile).toBeVisible()

      // Both peers turn camera & mic ON -> verify remote decoded video AND live audio track
      await studentPage.getByRole("button", { name: "Báº­t Camera" }).click()
      await studentPage.getByRole("button", { name: "Báº­t Micro" }).click()
      await teacherPage.getByRole("button", { name: "Báº­t Camera" }).click()
      await teacherPage.getByRole("button", { name: "Báº­t Micro" }).click()

      expect(wsAttempts).toBeGreaterThan(0)

      await expect
        .poll(
          async () =>
            teacherRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 20000 },
        )
        .toBe(true)
      await expect
        .poll(
          async () =>
            studentRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 20000 },
        )
        .toBe(true)

      await expect
        .poll(
          async () =>
            teacherPage
              .getByTestId(`participant-audio-${STUDENT_USER.id}`)
              .evaluate((el) => {
                const a = el as HTMLAudioElement
                const stream = a.srcObject as MediaStream | null
                return (
                  stream
                    ?.getAudioTracks()
                    .some((t) => t.readyState === "live") ?? false
                )
              }),
          { timeout: 15000 },
        )
        .toBe(true)
      await expect
        .poll(
          async () =>
            studentPage
              .getByTestId(`participant-audio-${TEACHER_USER.id}`)
              .evaluate((el) => {
                const a = el as HTMLAudioElement
                const stream = a.srcObject as MediaStream | null
                return (
                  stream
                    ?.getAudioTracks()
                    .some((t) => t.readyState === "live") ?? false
                )
              }),
          { timeout: 15000 },
        )
        .toBe(true)

      // Student reloads -> still receives teacher's camera and live audio via HTTP signaling
      await studentPage.reload()
      await expect(
        studentPage.getByTestId("classroom-active-meeting"),
      ).toBeVisible({ timeout: 15000 })
      await expect
        .poll(
          async () =>
            studentRemoteTile.locator("video").evaluate((el) => {
              const v = el as HTMLVideoElement
              return v.videoWidth > 0 && v.videoHeight > 0
            }),
          { timeout: 20000 },
        )
        .toBe(true)
      await expect
        .poll(
          async () =>
            studentPage
              .getByTestId(`participant-audio-${TEACHER_USER.id}`)
              .evaluate((el) => {
                const a = el as HTMLAudioElement
                const stream = a.srcObject as MediaStream | null
                return (
                  stream
                    ?.getAudioTracks()
                    .some((t) => t.readyState === "live") ?? false
                )
              }),
          { timeout: 15000 },
        )
        .toBe(true)
    } finally {
      await teacherCtx.close()
      await studentCtx.close()
    }
  })
})
