import path from "node:path"
import { fileURLToPath } from "node:url"
import { expect, type Page, test } from "@playwright/test"
import dotenv from "dotenv"

import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
dotenv.config({ path: path.join(__dirname, "../../.env") })

const firstUser = process.env.FIRST_USER_1 || process.env.FIRST_USER || ""
const firstUserPassword =
  process.env.FIRST_USER_1_PASSWORD || process.env.FIRST_USER_PASSWORD || ""

// Fresh browser context with no prior localStorage theme overrides
test.use({ storageState: { cookies: [], origins: [] } })

async function loginWithCredentials(
  page: Page,
  email: string,
  password: string,
) {
  await page.goto("/login")
  await page.getByTestId("email-input").fill(email)
  await page.getByTestId("password-input").fill(password)
  await page.getByRole("button", { name: "Đăng nhập" }).click()
  await page.waitForURL(
    (url) =>
      ["/user/dashboard", "/teacher", "/admin/dashboard"].includes(
        url.pathname,
      ),
    { timeout: 15000 },
  )
}

async function assertNoTanStackDevtools(page: Page) {
  const devtoolsTriggers = page.locator(
    [
      '[aria-label*="TanStack" i]',
      '[title*="TanStack" i]',
      '[aria-label*="React Query" i]',
      '[data-testid*="tanstack" i]',
      ".tsqd-open-btn",
      ".tsqd-parent-container",
      ".TanStackRouterDevtools",
    ].join(", "),
  )
  await expect(devtoolsTriggers).toHaveCount(0)

  const floatingTanstackText = await page.evaluate(() => {
    const buttons = Array.from(document.querySelectorAll("button"))
    return buttons
      .map((btn) =>
        `${btn.getAttribute("aria-label") || ""} ${btn.getAttribute("title") || ""} ${btn.textContent || ""}`.trim(),
      )
      .filter((label) => /tanstack|query devtools|router devtools/i.test(label))
  })
  expect(floatingTanstackText).toEqual([])
}

async function assertNoHorizontalOverflow(page: Page) {
  const dimensions = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }))
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.innerWidth + 1)
}

test.describe("eduFocus Visual Identity & Devtools Removal", () => {
  test("login screen enforces default light identity colors and zero TanStack devtools", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/login")
    await expect(
      page.getByRole("heading", { name: "Chào mừng trở lại!" }),
    ).toBeVisible()

    // Light theme default
    const themeInfo = await page.evaluate(() => ({
      htmlClass: document.documentElement.className,
      bodyBg: getComputedStyle(document.body).backgroundColor,
    }))
    expect(themeInfo.htmlClass).toContain("light")
    expect(themeInfo.bodyBg).toBe("rgb(248, 249, 251)") // #F8F9FB Application background

    await assertNoTanStackDevtools(page)
    await assertNoHorizontalOverflow(page)
  })

  test("USER workspace renders top navbar, prescribed tokens, zero sidebar, zero devtools, and two-role boundaries", async ({
    page,
  }) => {
    test.skip(!firstUser || !firstUserPassword, "FIRST_USER not configured")

    await page.setViewportSize({ width: 1440, height: 900 })
    await loginWithCredentials(page, firstUser, firstUserPassword)

    await expect(
      page.getByRole("heading", { name: /Chào mừng trở lại,/i }),
    ).toBeVisible()
    await expect(page.getByTestId("top-navbar")).toBeVisible()
    await expect(page.locator('[data-sidebar="sidebar"]')).toHaveCount(0)
    await assertNoTanStackDevtools(page)

    // Verify #F8FAFC canvas + #FFFFFF top navbar & surface cards
    const paletteStyles = await page.evaluate(() => {
      const topNav = document.querySelector('[data-testid="top-navbar"]')
      const card = document.querySelector('[data-slot="card"]')
      const h1 = document.querySelector("h1")
      return {
        bodyBg: getComputedStyle(document.body).backgroundColor,
        topNavBg: topNav ? getComputedStyle(topNav).backgroundColor : null,
        cardBg: card ? getComputedStyle(card).backgroundColor : null,
        h1Font: h1 ? getComputedStyle(h1).fontFamily : "",
      }
    })
    expect(paletteStyles.bodyBg).toBe("rgb(248, 249, 251)") // #F8F9FB
    expect(paletteStyles.topNavBg).toBe("rgb(255, 255, 255)") // #FFFFFF
    expect(paletteStyles.cardBg).toBe("rgb(255, 255, 255)") // #FFFFFF
    expect(paletteStyles.h1Font.toLowerCase()).toContain("afacad flux")

    // Verify no internal RBAC/legacy role codes leak in UI
    await expect(page.getByText(/^(STUDENT|TEACHER|INSTRUCTOR)$/)).toHaveCount(
      0,
    )

    // Responsive check across desktop, tablet, mobile
    for (const vp of [
      { width: 1440, height: 900 },
      { width: 768, height: 1024 },
      { width: 375, height: 812 },
    ]) {
      await page.setViewportSize(vp)
      await assertNoHorizontalOverflow(page)
      await assertNoTanStackDevtools(page)
    }

    // Non-admin visiting /admin/dashboard and /admin/classes gets Access Denied (not logged out)
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/admin/classes")
    await expect(
      page.getByRole("heading", { name: "Truy cập bị từ chối" }),
    ).toBeVisible()
    expect(page.url()).toContain("/admin/classes")
  })

  test("ADMIN workspace renders AI Platform Status, Class Management, zero devtools, and responsive layout", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await loginWithCredentials(page, firstSuperuser, firstSuperuserPassword)

    await page.goto("/admin/dashboard")
    await expect(page.getByRole("heading", { name: "Tổng quan" })).toBeVisible()
    await expect(
      page.getByText("Trạng thái Nền tảng AI", { exact: true }),
    ).toBeVisible()
    await expect(
      page.getByText("Quản trị", { exact: true }).first(),
    ).toBeVisible()
    await assertNoTanStackDevtools(page)

    await page.goto("/admin/classes")
    await expect(
      page.getByRole("heading", { name: "Quản lý Lớp học" }),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Tạo lớp học" }),
    ).toBeVisible()
    await assertNoTanStackDevtools(page)

    for (const vp of [
      { width: 1440, height: 900 },
      { width: 768, height: 1024 },
      { width: 375, height: 812 },
    ]) {
      await page.setViewportSize(vp)
      await assertNoHorizontalOverflow(page)
      await assertNoTanStackDevtools(page)
    }
  })
})
