import { LogOut } from "lucide-react"

import { Logo } from "@/components/Common/Logo"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import useAuth from "@/hooks/useAuth"
import { cn } from "@/lib/utils"
import { getInitials, SystemRole } from "@/utils"
import { AdminSidebarGroup } from "./AdminSidebarGroup"
import { ADMIN_NAV_GROUPS } from "./adminNavigation"

interface AdminSidebarProps {
  pathname: string
  collapsed: boolean
  onNavigate?: () => void
  className?: string
}

/** Persistent Admin navigation sidebar with brand, grouped links, and account footer. */
export function AdminSidebar({
  pathname,
  collapsed,
  onNavigate,
  className,
}: AdminSidebarProps) {
  const { user, logout } = useAuth()
  const displayName =
    user?.full_name || user?.email?.split("@")[0] || "Administrator"
  const initials = getInitials(user?.full_name || user?.email || "A")

  return (
    <div
      className={cn(
        "flex h-full flex-col bg-[#0B1F26] text-[#E6F1F4] select-none",
        className,
      )}
    >
      {/* Brand Section */}
      <div
        className={cn(
          "flex shrink-0 border-b border-[#183540]",
          collapsed
            ? "h-15 items-center justify-center px-2"
            : "min-h-15 flex-col justify-center gap-0.5 px-4 py-2.5 pr-10 md:pr-4",
        )}
      >
        {collapsed ? (
          <Logo
            variant="icon"
            tone="inverted"
            to="/admin/dashboard"
            onClick={onNavigate}
            asLink
          />
        ) : (
          <>
            <Logo
              variant="full"
              tone="inverted"
              to="/admin/dashboard"
              onClick={onNavigate}
              asLink
            />
            <span className="pl-[42px] text-[10px] font-semibold uppercase tracking-[0.14em] text-[#8BB0BC]">
              Administration
            </span>
          </>
        )}
      </div>

      {/* Scrollable Navigation Groups */}
      <nav
        aria-label="Điều hướng Quản trị"
        className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4"
      >
        {ADMIN_NAV_GROUPS.map((group, idx) => (
          <AdminSidebarGroup
            key={group.id}
            group={group}
            pathname={pathname}
            collapsed={collapsed}
            isFirst={idx === 0}
            onNavigate={onNavigate}
          />
        ))}
      </nav>

      {/* Sidebar Footer: Admin Profile & Logout */}
      <div className="shrink-0 border-t border-[#183540] p-2.5">
        {collapsed ? (
          <div className="flex flex-col items-center gap-2">
            <Tooltip delayDuration={120}>
              <TooltipTrigger asChild>
                <button
                  type="button"
                  className="flex items-center justify-center rounded-lg p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#90D0E5]"
                  aria-label={`${displayName} (${SystemRole.ADMIN})`}
                >
                  <Avatar className="size-8 border border-[#183540]">
                    <AvatarFallback className="bg-[#0F5C6E] text-white text-[11px] font-semibold">
                      {initials}
                    </AvatarFallback>
                  </Avatar>
                </button>
              </TooltipTrigger>
              <TooltipContent
                side="right"
                sideOffset={10}
                className="bg-[#0B1F26] text-[#E6F1F4] border border-[#183540]"
              >
                <div className="text-xs font-semibold">{displayName}</div>
                <div className="text-[10px] text-[#8BB0BC] font-mono">
                  {SystemRole.ADMIN}
                </div>
              </TooltipContent>
            </Tooltip>

            <Tooltip delayDuration={120}>
              <TooltipTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  data-testid="admin-sidebar-logout"
                  aria-label="Đăng xuất"
                  onClick={logout}
                  className="size-9 text-[#C3D8DE] hover:bg-red-500/15 hover:text-red-300"
                >
                  <LogOut className="size-4" aria-hidden="true" />
                </Button>
              </TooltipTrigger>
              <TooltipContent
                side="right"
                sideOffset={10}
                className="bg-[#0B1F26] text-[#E6F1F4] border border-[#183540]"
              >
                Đăng xuất
              </TooltipContent>
            </Tooltip>
          </div>
        ) : (
          <div className="space-y-2">
            <div className="flex items-center gap-2.5 rounded-lg bg-[#08171D]/80 px-2.5 py-2 border border-[#183540]">
              <Avatar className="size-8 shrink-0 border border-[#183540]">
                <AvatarFallback className="bg-[#0F5C6E] text-white text-[11px] font-semibold">
                  {initials}
                </AvatarFallback>
              </Avatar>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <p className="truncate text-xs font-semibold text-white">
                    {displayName}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 mt-0.5">
                  <Badge className="h-4 px-1.5 text-[9px] font-mono bg-[#0F5C6E]/60 text-[#90D0E5] border border-[#90D0E5]/30 hover:bg-[#0F5C6E]/60">
                    {SystemRole.ADMIN}
                  </Badge>
                </div>
              </div>
            </div>

            <Button
              type="button"
              variant="ghost"
              size="sm"
              data-testid="admin-sidebar-logout"
              onClick={logout}
              className="w-full justify-start gap-2 h-8 text-xs text-[#C3D8DE] hover:bg-red-500/15 hover:text-red-300"
            >
              <LogOut className="size-3.5 shrink-0" aria-hidden="true" />
              <span>Đăng xuất</span>
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
