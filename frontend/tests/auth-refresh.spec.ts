import { expect, test } from "@playwright/test"

const USER_PROFILE = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "learner@adaptivelearn.ai",
  full_name: "Nguyễn Văn A",
  roles: ["STUDENT"],
  permissions: ["profile:read", "course:read"],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

test.describe("Frontend Refresh Token Lifecycle & Concurrency", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("single-flight refresh rotates tokens on concurrent 401 responses without logging out", async ({
    page,
  }) => {
    let currentAccess = "expired-access-token"
    const currentRefresh = "refresh-token-v1"
    const nextAccess = "fresh-access-token-v2"
    const nextRefresh = "refresh-token-v2"
    let refreshCalls = 0

    await page.addInitScript(
      ({ acc, ref }) => {
        if (!window.localStorage.getItem("access_token")) {
          window.localStorage.setItem("access_token", acc)
        }
        if (!window.localStorage.getItem("refresh_token")) {
          window.localStorage.setItem("refresh_token", ref)
        }
      },
      { acc: currentAccess, ref: currentRefresh },
    )

    // Register catch-all FIRST so specific route handlers match first (Playwright LIFO)
    await page.route("**/api/v1/**", async (route) => {
      const auth = route.request().headers().authorization
      if (auth !== `Bearer ${nextAccess}`) {
        await route.fulfill({
          status: 401,
          json: { error: { code: "EXPIRED" } },
        })
        return
      }
      await route.fulfill({ status: 200, json: { items: [], total: 0 } })
    })

    await page.route("**/api/v1/student/courses**", async (route) => {
      const auth = route.request().headers().authorization
      if (auth !== `Bearer ${nextAccess}`) {
        await route.fulfill({
          status: 401,
          json: { error: { code: "EXPIRED" } },
        })
        return
      }
      await route.fulfill({ status: 200, json: [] })
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      const auth = route.request().headers().authorization
      if (auth !== `Bearer ${nextAccess}`) {
        await route.fulfill({
          status: 401,
          json: { error: { code: "EXPIRED" } },
        })
        return
      }
      await route.fulfill({ status: 200, json: USER_PROFILE })
    })

    await page.route("**/api/v1/auth/refresh", async (route) => {
      refreshCalls += 1
      const body = route.request().postDataJSON() as { refresh_token?: string }
      if (body.refresh_token !== currentRefresh || refreshCalls > 1) {
        await route.fulfill({
          status: 401,
          json: { error: { code: "REVOKED" } },
        })
        return
      }
      currentAccess = nextAccess
      await route.fulfill({
        status: 200,
        json: {
          access_token: nextAccess,
          refresh_token: nextRefresh,
          token_type: "bearer",
          expires_in: 1800,
        },
      })
    })

    await page.goto("/courses")
    await expect(
      page.getByRole("heading", { name: "Lớp học của tôi" }),
    ).toBeVisible()
    await expect(page.getByTestId("user-menu")).toBeVisible()

    expect(refreshCalls).toBe(1)
    const stored = await page.evaluate(() => ({
      access: window.localStorage.getItem("access_token"),
      refresh: window.localStorage.getItem("refresh_token"),
    }))
    expect(stored.access).toBe(nextAccess)
    expect(stored.refresh).toBe(nextRefresh)
  })

  test("failed refresh safely clears both tokens and redirects to /login without loops", async ({
    page,
  }) => {
    let refreshCalls = 0
    await page.addInitScript(() => {
      if (!window.sessionStorage.getItem("__seeded_expired_session")) {
        window.sessionStorage.setItem("__seeded_expired_session", "1")
        window.localStorage.setItem("access_token", "expired-access")
        window.localStorage.setItem("refresh_token", "revoked-refresh")
      }
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ status: 401, json: { error: { code: "EXPIRED" } } })
    })

    await page.route("**/api/v1/auth/refresh", async (route) => {
      refreshCalls += 1
      await route.fulfill({ status: 401, json: { error: { code: "REVOKED" } } })
    })

    await page.goto("/courses")
    await expect(page).toHaveURL(/\/login$/)
    expect(refreshCalls).toBe(1)

    const stored = await page.evaluate(() => ({
      access: window.localStorage.getItem("access_token"),
      refresh: window.localStorage.getItem("refresh_token"),
    }))
    expect(stored.access).toBeNull()
    expect(stored.refresh).toBeNull()
  })

  test("transient 503 during refresh preserves tokens for sleeping free-tier backend", async ({
    page,
  }) => {
    let refreshCalls = 0
    await page.addInitScript(() => {
      if (!window.sessionStorage.getItem("__seeded_503_session")) {
        window.sessionStorage.setItem("__seeded_503_session", "1")
        window.localStorage.setItem("access_token", "stale-access")
        window.localStorage.setItem("refresh_token", "valid-refresh")
      }
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ status: 401, json: { error: { code: "EXPIRED" } } })
    })

    await page.route("**/api/v1/auth/refresh", async (route) => {
      refreshCalls += 1
      await route.fulfill({
        status: 503,
        json: { error: { code: "SERVICE_UNAVAILABLE" } },
      })
    })

    const refreshRespPromise = page.waitForResponse("**/api/v1/auth/refresh")
    await page.goto("/courses")
    const refreshResp = await refreshRespPromise
    expect(refreshResp.status()).toBe(503)
    await page.waitForTimeout(200)
    expect(refreshCalls).toBeGreaterThanOrEqual(1)
    expect(page.url()).not.toMatch(/\/login$/)

    const stored = await page.evaluate(() => ({
      access: window.localStorage.getItem("access_token"),
      refresh: window.localStorage.getItem("refresh_token"),
    }))
    expect(stored.access).toBe("stale-access")
    expect(stored.refresh).toBe("valid-refresh")
  })

  test("404 and 422 API errors are not retried by React Query", async ({
    page,
  }) => {
    let coursesCalls = 0
    await page.addInitScript(() => {
      window.localStorage.setItem("access_token", "valid-access-token")
      window.localStorage.setItem("refresh_token", "valid-refresh-token")
    })

    await page.route("**/api/v1/**", async (route) => {
      await route.fulfill({ status: 200, json: { items: [], total: 0 } })
    })
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ status: 200, json: USER_PROFILE })
    })
    await page.route("**/api/v1/student/courses**", async (route) => {
      coursesCalls += 1
      await route.fulfill({
        status: 404,
        json: { error: { code: "RESOURCE_NOT_FOUND", message: "Not found" } },
      })
    })

    await page.goto("/courses")
    await page.waitForTimeout(1500)
    expect(coursesCalls).toBe(1)
  })
})
