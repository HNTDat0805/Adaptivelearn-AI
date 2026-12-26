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
        "flex h-full flex-col bg-sidebar text-sidebar-foreground select-none",
        className,
      )}
    >
      {/* Brand Section */}
      <div
        className={cn(
          "flex shrink-0 border-b border-sidebar-border",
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
            <span className="pl-[42px] text-xs font-normal text-sidebar-foreground/60">
              Quản trị hệ thống
            </span>
          </>
        )}
      </div>

      {/* Scrollable Navigation Groups */}
      <nav
        aria-label="Điều hướng Quản trị"
        className="flex-1 overflow-y-auto px-2.5 py-3 space-y-5"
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
      <div className="shrink-0 border-t border-sidebar-border p-3">
        {collapsed ? (
          <div className="flex flex-col items-center gap-2">
            <Tooltip delayDuration={120}>
              <TooltipTrigger asChild>
                <button
                  type="button"
                  className="flex items-center justify-center rounded-lg p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring"
                  aria-label={`${displayName} (${SystemRole.ADMIN})`}
                >
                  <Avatar className="size-8 border border-sidebar-border">
                    <AvatarFallback className="bg-sidebar-primary text-sidebar-primary-foreground text-xs font-medium">
                      {initials}
                    </AvatarFallback>
                  </Avatar>
                </button>
              </TooltipTrigger>
              <TooltipContent
                side="right"
                sideOffset={10}
                className="bg-sidebar text-sidebar-foreground border border-sidebar-border"
              >
                <div className="text-xs font-medium">{displayName}</div>
                <div className="text-[11px] text-sidebar-foreground/60 font-mono">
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
                  className="size-9 text-sidebar-foreground/75 hover:bg-danger/20 hover:text-[#F87171]"
                >
                  <LogOut className="size-4" aria-hidden="true" />
                </Button>
              </TooltipTrigger>
              <TooltipContent
                side="right"
                sideOffset={10}
                className="bg-sidebar text-sidebar-foreground border border-sidebar-border"
              >
                Đăng xuất
              </TooltipContent>
            </Tooltip>
          </div>
        ) : (
          <div className="space-y-2">
            <div className="flex items-center gap-2.5 rounded-lg bg-sidebar-accent/70 px-2.5 py-2 border border-sidebar-border">
              <Avatar className="size-8 shrink-0 border border-sidebar-border">
                <AvatarFallback className="bg-sidebar-primary text-sidebar-primary-foreground text-xs font-medium">
                  {initials}
                </AvatarFallback>
              </Avatar>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-medium text-sidebar-foreground">
                  {displayName}
                </p>
                <div className="mt-0.5">
                  <Badge className="h-4 px-1.5 text-[10px] font-mono bg-sidebar-accent text-brand-sky border border-brand-sky/25 hover:bg-sidebar-accent">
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
              className="w-full justify-start gap-2 h-8 text-xs text-sidebar-foreground/75 hover:bg-danger/20 hover:text-[#F87171]"
            >
              <LogOut className="size-4 shrink-0" aria-hidden="true" />
              <span>Đăng xuất</span>
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
