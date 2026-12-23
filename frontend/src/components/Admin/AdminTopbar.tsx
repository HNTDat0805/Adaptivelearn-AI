import { Link } from "@tanstack/react-router"
import {
  ChevronDown,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  ShieldCheck,
  User,
  UserCheck,
} from "lucide-react"

import { ThemeMenuButton } from "@/components/Common/ThemeMenuButton"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"
import { getInitials } from "@/utils"
import { AdminBreadcrumb } from "./AdminBreadcrumb"

interface AdminTopbarProps {
  pathname: string
  collapsed: boolean
  isMobileViewport: boolean
  onToggleSidebar: () => void
  onOpenMobileDrawer: () => void
}

/** Top navigation bar for Admin workspace with sidebar toggle, breadcrumb, and account menu. */
export function AdminTopbar({
  pathname,
  collapsed,
  isMobileViewport,
  onToggleSidebar,
  onOpenMobileDrawer,
}: AdminTopbarProps) {
  const { user, logout } = useAuth()

  const handleToggleClick = () => {
    if (isMobileViewport) {
      onOpenMobileDrawer()
    } else {
      onToggleSidebar()
    }
  }

  return (
    <header
      data-testid="admin-topbar"
      className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur supports-[backdrop-filter]:bg-surface/85"
    >
      <div className="flex h-15 items-center justify-between gap-3 px-4 md:px-6 lg:px-8">
        {/* Left: Sidebar Toggle + Breadcrumb */}
        <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            data-testid="admin-sidebar-toggle"
            onClick={handleToggleClick}
            aria-label={
              isMobileViewport
                ? "Mở menu quản trị"
                : collapsed
                  ? "Mở rộng thanh bên"
                  : "Thu gọn thanh bên"
            }
            aria-expanded={isMobileViewport ? undefined : !collapsed}
            className="text-foreground hover:bg-surface-secondary shrink-0"
          >
            {isMobileViewport ? (
              <Menu className="size-4" aria-hidden="true" />
            ) : collapsed ? (
              <PanelLeftOpen className="size-4" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="size-4" aria-hidden="true" />
            )}
          </Button>

          <AdminBreadcrumb pathname={pathname} />
        </div>

        {/* Right: Admin Badge + Theme Switcher + Account Dropdown */}
        <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
          <Badge
            variant="outline"
            className="gap-1 font-medium text-[10px] px-2 py-0.5 border-primary/25 bg-primary-soft text-primary"
          >
            <ShieldCheck className="size-3" aria-hidden="true" />
            Quản trị
          </Badge>

          <ThemeMenuButton />

          {user && (
            <DropdownMenu modal={false}>
              <DropdownMenuTrigger asChild>
                <Button
                  data-testid="user-menu"
                  variant="ghost"
                  size="sm"
                  className="h-8 gap-2 px-1.5 sm:px-2 text-xs font-normal hover:bg-surface-secondary"
                  aria-label="Menu tài khoản"
                >
                  <Avatar className="size-6 border border-border">
                    <AvatarFallback className="bg-primary text-primary-foreground text-[10px] font-semibold">
                      {getInitials(user.full_name || user.email || "A")}
                    </AvatarFallback>
                  </Avatar>
                  <span className="hidden lg:inline font-medium text-foreground max-w-[140px] truncate">
                    {user.full_name || user.email}
                  </span>
                  <ChevronDown
                    className="hidden sm:inline size-3 text-muted-foreground"
                    aria-hidden="true"
                  />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuLabel className="font-normal">
                  <div className="flex flex-col space-y-0.5">
                    <p className="text-xs font-semibold leading-none text-foreground">
                      {user.full_name || "Quản trị viên"}
                    </p>
                    <p className="text-[11px] leading-none text-muted-foreground font-mono truncate pt-1">
                      {user.email}
                    </p>
                  </div>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild>
                  <Link
                    to="/admin/$section"
                    params={{ section: "dashboard" }}
                    className="cursor-pointer text-xs"
                  >
                    <LayoutDashboard
                      className="mr-2 size-3.5"
                      aria-hidden="true"
                    />
                    Bảng điều khiển Quản trị
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link to="/teacher" className="cursor-pointer text-xs">
                    <GraduationCap
                      className="mr-2 size-3.5"
                      aria-hidden="true"
                    />
                    Không gian Giảng dạy
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link to="/user/dashboard" className="cursor-pointer text-xs">
                    <UserCheck className="mr-2 size-3.5" aria-hidden="true" />
                    Không gian Học tập
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild>
                  <Link to="/user/profile" className="cursor-pointer text-xs">
                    <User className="mr-2 size-3.5" aria-hidden="true" />
                    Hồ sơ cá nhân
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link to="/settings" className="cursor-pointer text-xs">
                    <Settings className="mr-2 size-3.5" aria-hidden="true" />
                    Cài đặt
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  onClick={logout}
                  className="cursor-pointer text-xs text-destructive focus:text-destructive"
                >
                  <LogOut className="mr-2 size-3.5" aria-hidden="true" />
                  Đăng xuất
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
      </div>
    </header>
  )
}
