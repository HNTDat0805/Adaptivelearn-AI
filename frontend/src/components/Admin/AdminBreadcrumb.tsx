import { Link } from "@tanstack/react-router"
import { ChevronRight } from "lucide-react"

import { resolveAdminRouteMeta } from "./adminNavigation"

interface AdminBreadcrumbProps {
  pathname: string
}

/** Route-aware breadcrumb bar displayed in the Admin Topbar. */
export function AdminBreadcrumb({ pathname }: AdminBreadcrumbProps) {
  const { groupLabel, item } = resolveAdminRouteMeta(pathname)
  const isOverview = item.section === "dashboard"

  return (
    <nav
      aria-label="Breadcrumb"
      data-testid="admin-breadcrumb"
      className="flex items-center gap-1.5 text-xs text-muted-foreground min-w-0"
    >
      <Link
        to="/admin/$section"
        params={{ section: "dashboard" }}
        className="hover:text-foreground transition-colors whitespace-nowrap font-medium shrink-0"
      >
        Quản trị
      </Link>

      {!isOverview && (
        <>
          <ChevronRight
            className="hidden sm:inline size-3.5 text-muted-foreground/70 shrink-0"
            aria-hidden="true"
          />
          <span className="hidden sm:inline whitespace-nowrap shrink-0">
            {groupLabel}
          </span>
        </>
      )}

      <ChevronRight
        className="size-3.5 text-muted-foreground/70 shrink-0"
        aria-hidden="true"
      />
      <span
        aria-current="page"
        className="font-semibold text-foreground truncate"
      >
        {item.pageTitle}
      </span>
    </nav>
  )
}
