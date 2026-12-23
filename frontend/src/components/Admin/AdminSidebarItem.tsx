import { Link } from "@tanstack/react-router"

import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import type { AdminNavItem } from "./adminNavigation"

interface AdminSidebarItemProps {
  item: AdminNavItem
  active: boolean
  collapsed: boolean
  onNavigate?: () => void
}

/** Single navigation item inside the Admin sidebar with collapsed tooltip support. */
export function AdminSidebarItem({
  item,
  active,
  collapsed,
  onNavigate,
}: AdminSidebarItemProps) {
  const Icon = item.icon

  const linkNode = (
    <Link
      to="/admin/$section"
      params={{ section: item.section }}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      aria-label={collapsed ? item.label : undefined}
      data-testid={`admin-nav-${item.section}`}
      className={cn(
        "group flex items-center rounded-lg text-[13px] transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring",
        collapsed
          ? "h-10 w-10 mx-auto justify-center"
          : "h-9 gap-2.5 px-3 w-full",
        active
          ? "bg-sidebar-accent text-sidebar-accent-foreground font-medium border border-sidebar-border shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
          : "font-normal text-sidebar-foreground/75 hover:bg-sidebar-accent/55 hover:text-sidebar-foreground",
      )}
    >
      <Icon
        className={cn(
          "size-4 shrink-0 transition-colors duration-150",
          active
            ? "text-brand-sky"
            : "text-sidebar-foreground/55 group-hover:text-sidebar-foreground",
        )}
        aria-hidden="true"
      />
      {!collapsed && <span className="truncate">{item.label}</span>}
    </Link>
  )

  if (!collapsed) {
    return linkNode
  }

  return (
    <Tooltip delayDuration={120}>
      <TooltipTrigger asChild>{linkNode}</TooltipTrigger>
      <TooltipContent
        side="right"
        sideOffset={10}
        className="font-medium bg-sidebar text-sidebar-foreground border border-sidebar-border"
      >
        {item.label}
      </TooltipContent>
    </Tooltip>
  )
}
