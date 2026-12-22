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
        "group flex items-center rounded-lg text-[13px] transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#90D0E5]",
        collapsed
          ? "h-10 w-10 mx-auto justify-center"
          : "h-9 gap-2.5 px-3 w-full",
        active
          ? "bg-[#0F5C6E] text-white font-semibold shadow-xs"
          : "font-medium text-[#C3D8DE] hover:bg-white/8 hover:text-white",
      )}
    >
      <Icon
        className={cn(
          "size-4 shrink-0 transition-colors",
          active ? "text-[#90D0E5]" : "text-[#8BB0BC] group-hover:text-white",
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
        className="font-medium bg-[#0B1F26] text-[#E6F1F4] border border-[#183540]"
      >
        {item.label}
      </TooltipContent>
    </Tooltip>
  )
}
