import { expect, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

const MOCK_USER_PROFILE = {
  id: "11111111-1111-4111-8111-111111111111",
  email: "learner@adaptivelearn.ai",
  full_name: "Nguyễn Văn An",
  roles: ["STUDENT"],
  permissions: ["profile:read", "course:read"],
  is_active: true,
  is_verified: true,
  created_at: "2026-10-01T00:00:00Z",
}

test.describe("Centered LMS Login Page Redesign", () => {
  test("renders centered login card, brand above card, outside footer, and zero split-screen or out-of-scope copy", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/login")

    const brand = page.getByTestId("auth-brand")
    const card = page.getByTestId("auth-card")
    const footer = page.locator("footer")

    await expect(brand).toBeVisible()
    await expect(card).toBeVisible()
    await expect(footer).toBeVisible()

    // Brand content & tagline above card
    await expect(brand.getByText("Adaptive")).toBeVisible()
    await expect(brand.getByText("Learn")).toBeVisible()
    await expect(
      brand.getByText("Nền tảng học tập trực tuyến thông minh"),
    ).toBeVisible()

    // Card header & form content
    await expect(
      card.getByRole("heading", { name: "Chào mừng trở lại!" }),
    ).toBeVisible()
    await expect(
      card.getByText("Đăng nhập để tiếp tục hành trình học tập của bạn."),
    ).toBeVisible()
    await expect(page.getByTestId("email-input")).toBeVisible()
    await expect(page.getByTestId("password-input")).toBeVisible()
    await expect(card.getByRole("button", { name: "Đăng nhập" })).toBeVisible()
    await expect(
      card.getByRole("link", { name: "Quên mật khẩu?" }),
    ).toBeVisible()
    await expect(card.getByRole("link", { name: "Đăng ký ngay" })).toBeVisible()

    // Footer outside login card
    const currentYear = String(new Date().getFullYear())
    await expect(footer.getByText("AdaptiveLearn AI")).toBeVisible()
    await expect(footer.getByText(`© ${currentYear}`)).toBeVisible()
    await expect(
      footer.getByText(
        "Học tập trực tuyến an toàn và tôn trọng quyền riêng tư",
      ),
    ).toHaveCount(0)
    expect(await card.locator("footer").count()).toBe(0)

    // No split-screen or out-of-scope terminology
    await expect(
      page.getByText("Dạy học tập trung, kết nối liền mạch."),
    ).toHaveCount(0)
    await expect(
      page.getByText(/^(TEACHER|STUDENT|Adaptive Learning)$/i),
    ).toHaveCount(0)

    // Geometry: centered horizontally & vertically on 1440x900 desktop, 420-460px card width
    const brandBox = await brand.boundingBox()
    const cardBox = await card.boundingBox()
    const footerBox = await footer.boundingBox()
    expect(brandBox).not.toBeNull()
    expect(cardBox).not.toBeNull()
    expect(footerBox).not.toBeNull()

    if (brandBox && cardBox && footerBox) {
      expect(cardBox.width).toBeGreaterThanOrEqual(420)
      expect(cardBox.width).toBeLessThanOrEqual(460)

      const cardCenterX = cardBox.x + cardBox.width / 2
      expect(Math.abs(cardCenterX - 1440 / 2)).toBeLessThanOrEqual(2)

      const brandCenterX = brandBox.x + brandBox.width / 2
      expect(Math.abs(brandCenterX - 1440 / 2)).toBeLessThanOrEqual(2)

      // Brand above card, footer below card
      expect(brandBox.y + brandBox.height).toBeLessThan(cardBox.y)
      expect(footerBox.y).toBeGreaterThanOrEqual(cardBox.y + cardBox.height)

      // Card sits comfortably centered vertically in viewport
      const cardCenterY = cardBox.y + cardBox.height / 2
      expect(cardCenterY).toBeGreaterThan(360)
      expect(cardCenterY).toBeLessThan(540)
    }

    // Input height >= 48px
    const emailBox = await page.getByTestId("email-input").boundingBox()
    const passwordBox = await page.getByTestId("password-input").boundingBox()
    expect(emailBox?.height).toBeGreaterThanOrEqual(48)
    expect(passwordBox?.height).toBeGreaterThanOrEqual(48)
  })

  test("responsive layout fits desktop, tablet, and mobile without horizontal overflow", async ({
    page,
  }) => {
    for (const vp of [
      { width: 1440, height: 900 },
      { width: 768, height: 1024 },
      { width: 375, height: 812 },
    ]) {
      await page.setViewportSize(vp)
      await page.goto("/login")

      const card = page.getByTestId("auth-card")
      await expect(card).toBeVisible()

      const metrics = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }))
      expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.innerWidth + 1)

      const cardBox = await card.boundingBox()
      expect(cardBox).not.toBeNull()
      if (cardBox) {
        const cardCenterX = cardBox.x + cardBox.width / 2
        expect(Math.abs(cardCenterX - vp.width / 2)).toBeLessThanOrEqual(2)
        if (vp.width <= 375) {
          expect(cardBox.width).toBeGreaterThan(320)
          expect(cardBox.width).toBeLessThanOrEqual(vp.width)
        }
      }
    }
  })

  test("toggles password visibility and validates email and password fields", async ({
    page,
  }) => {
    await page.goto("/login")

    const emailInput = page.getByTestId("email-input")
    const passwordInput = page.getByTestId("password-input")

    await passwordInput.fill("secret123")
    await expect(passwordInput).toHaveAttribute("type", "password")

    await page.getByRole("button", { name: "Hiện mật khẩu" }).click()
    await expect(passwordInput).toHaveAttribute("type", "text")

    await page.getByRole("button", { name: "Ẩn mật khẩu" }).click()
    await expect(passwordInput).toHaveAttribute("type", "password")

    // Invalid email + short password validation
    await emailInput.fill("not-an-email")
    await passwordInput.fill("123")
    await page.getByRole("button", { name: "Đăng nhập" }).click()

    await expect(page.getByText("Địa chỉ email không hợp lệ")).toBeVisible()
    await expect(
      page.getByText("Mật khẩu phải có ít nhất 6 ký tự"),
    ).toBeVisible()

    // Empty password validation
    await emailInput.fill("learner@adaptivelearn.ai")
    await passwordInput.fill("")
    await page.getByRole("button", { name: "Đăng nhập" }).click()
    await expect(page.getByText("Vui lòng nhập mật khẩu")).toBeVisible()
  })

  test("handles login failure and login success flows", async ({ page }) => {
    await page.route("**/api/v1/auth/login", async (route) => {
      const body = route.request().postDataJSON() as {
        email?: string
        password?: string
      }
      if (body.password === "ValidPass123!") {
        await route.fulfill({
          status: 200,
          json: {
            access_token: "mock-access-token",
            refresh_token: "mock-refresh-token",
            token_type: "bearer",
            expires_in: 1800,
            user: MOCK_USER_PROFILE,
          },
        })
        return
      }
      await route.fulfill({
        status: 401,
        json: { detail: "Invalid email or password" },
      })
    })

    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ status: 200, json: MOCK_USER_PROFILE })
    })

    await page.route("**/api/v1/student/dashboard", async (route) => {
      await route.fulfill({
        status: 200,
        json: {
          enrolled_courses: [],
          upcoming_sessions: [],
          recent_assessments: [],
          stats: {
            enrolled_courses_count: 0,
            completed_lessons_count: 0,
            completed_assessments_count: 0,
            average_score_percent: null,
          },
        },
      })
    })

    await page.goto("/login")

    // Login failure
    await page.getByTestId("email-input").fill("learner@adaptivelearn.ai")
    await page.getByTestId("password-input").fill("WrongPass123!")
    await page.getByRole("button", { name: "Đăng nhập" }).click()

    await expect(page.getByText("Invalid email or password")).toBeVisible()
    await expect(page).toHaveURL(/\/login$/)

    // Login success
    await page.getByTestId("password-input").fill("ValidPass123!")
    await page.getByRole("button", { name: "Đăng nhập" }).click()

    await page.waitForURL((url) => url.pathname === "/", { timeout: 10000 })
    await expect(page.getByText(/Chào mừng trở lại,/)).toBeVisible()
  })

  test("navigates to signup and forgot password routes cleanly", async ({
    page,
  }) => {
    await page.goto("/login")

    await page.getByRole("link", { name: "Quên mật khẩu?" }).click()
    await expect(page).toHaveURL(/\/recover-password$/)
    await expect(
      page.getByRole("heading", { name: "Khôi phục mật khẩu" }),
    ).toBeVisible()

    await page.getByRole("link", { name: "Đăng nhập" }).click()
    await expect(page).toHaveURL(/\/login$/)

    await page.getByRole("link", { name: "Đăng ký ngay" }).click()
    await expect(page).toHaveURL(/\/signup$/)
    await expect(
      page.getByRole("heading", { name: "Tạo tài khoản mới" }),
    ).toBeVisible()
  })
})
