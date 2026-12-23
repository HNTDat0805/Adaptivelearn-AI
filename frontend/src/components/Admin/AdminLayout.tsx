import { useRouterState } from "@tanstack/react-router"
import type React from "react"
import { useEffect, useRef, useState } from "react"

import { Footer } from "@/components/Common/Footer"
import { useIsMobile, useMediaBelow } from "@/hooks/useMobile"
import { cn } from "@/lib/utils"
import { AdminMobileDrawer } from "./AdminMobileDrawer"
import { AdminSidebar } from "./AdminSidebar"
import { AdminTopbar } from "./AdminTopbar"

const ADMIN_SIDEBAR_STORAGE_KEY = "adaptivelearn_admin_sidebar_collapsed"

function readStoredCollapsePreference(): boolean | null {
  if (typeof window === "undefined") return null
  try {
    const raw = window.localStorage.getItem(ADMIN_SIDEBAR_STORAGE_KEY)
    if (raw === "true") return true
    if (raw === "false") return false
  } catch {
    // Ignore storage read failures in restricted environments
  }
  return null
}

function writeStoredCollapsePreference(collapsed: boolean) {
  if (typeof window === "undefined") return
  try {
    window.localStorage.setItem(
      ADMIN_SIDEBAR_STORAGE_KEY,
      collapsed ? "true" : "false",
    )
  } catch {
    // Ignore storage write failures
  }
}

interface AdminLayoutProps {
  children: React.ReactNode
  chromeReady?: boolean
}

/** Shared SaaS Sidebar Layout shell for all ADMIN routes (`/admin/*`). */
export function AdminLayout({
  children,
  chromeReady = true,
}: AdminLayoutProps) {
  const pathname = useRouterState({
    select: (s) => s.location.pathname,
  })
  const isMobileViewport = useIsMobile()
  const isBelowDesktop = useMediaBelow(1024)

  const [collapsed, setCollapsed] = useState<boolean>(() => {
    const stored = readStoredCollapsePreference()
    if (stored !== null) return stored
    return typeof window !== "undefined" ? window.innerWidth < 1024 : false
  })
  const [hasExplicitPreference, setHasExplicitPreference] = useState<boolean>(
    () => readStoredCollapsePreference() !== null,
  )
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false)
  const prevPathnameRef = useRef(pathname)

  // Default to collapsed on tablet (768px-1023px) when user hasn't manually overridden
  useEffect(() => {
    if (!hasExplicitPreference) {
      setCollapsed(isBelowDesktop)
    }
  }, [isBelowDesktop, hasExplicitPreference])

  // Ensure mobile drawer automatically closes on route change
  useEffect(() => {
    if (prevPathnameRef.current !== pathname) {
      prevPathnameRef.current = pathname
      setMobileDrawerOpen(false)
    }
  }, [pathname])

  const handleToggleSidebar = () => {
    setCollapsed((prev) => {
      const next = !prev
      setHasExplicitPreference(true)
      writeStoredCollapsePreference(next)
      return next
    })
  }

  return (
    <div
      data-testid={chromeReady ? "admin-layout" : "admin-layout-pending"}
      className="min-h-screen flex bg-background text-foreground"
    >
      {/* Desktop & Tablet Collapsible Left Sidebar (only after ADMIN RBAC confirms) */}
      {chromeReady && (
        <aside
          data-testid="admin-sidebar"
          data-state={collapsed ? "collapsed" : "expanded"}
          aria-label="Thanh điều hướng Quản trị"
          className={cn(
            "hidden md:flex flex-col shrink-0 sticky top-0 h-screen border-r border-sidebar-border bg-sidebar transition-[width] duration-200 ease-out z-30",
            collapsed ? "w-[68px]" : "w-64",
          )}
        >
          <AdminSidebar pathname={pathname} collapsed={collapsed} />
        </aside>
      )}

      {/* Mobile Overlay Navigation Drawer */}
      {chromeReady && (
        <AdminMobileDrawer
          open={mobileDrawerOpen}
          onOpenChange={setMobileDrawerOpen}
          pathname={pathname}
        />
      )}

      {/* Right Main Area: Sticky Topbar + Workspace Main + Footer */}
      <div className="flex-1 min-w-0 flex flex-col min-h-screen">
        {chromeReady && (
          <AdminTopbar
            pathname={pathname}
            collapsed={collapsed}
            isMobileViewport={isMobileViewport}
            onToggleSidebar={handleToggleSidebar}
            onOpenMobileDrawer={() => setMobileDrawerOpen(true)}
          />
        )}

        <main className="flex-1 min-w-0 px-4 py-5 md:px-6 md:py-6 lg:px-8">
          <div className="mx-auto w-full max-w-7xl min-w-0">{children}</div>
        </main>

        {chromeReady && <Footer />}
      </div>
    </div>
  )
}
