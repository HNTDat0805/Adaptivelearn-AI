import {
  createFileRoute,
  Link,
  Outlet,
  redirect,
  useRouterState,
} from "@tanstack/react-router"
import {
  BookOpen,
  ChevronRight,
  LogOut,
  Settings,
  ShieldCheck,
  UserCheck,
} from "lucide-react"

import { Footer } from "@/components/Common/Footer"
import AppSidebar from "@/components/Sidebar/AppSidebar"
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
import { Separator } from "@/components/ui/separator"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { getInitials, SystemRole } from "@/utils"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

const ADMIN_SECTION_LABELS: Record<string, { group: string; title: string }> = {
  dashboard: { group: "Tổng quan", title: "Bảng điều khiển" },
  users: { group: "Quản lý nền tảng", title: "Người dùng" },
  courses: { group: "Quản lý nền tảng", title: "Khóa học" },
  classes: { group: "Quản lý nền tảng", title: "Lớp học" },
  lessons: { group: "Quản lý nền tảng", title: "Bài học" },
  "question-bank": { group: "Quản lý nền tảng", title: "Ngân hàng câu hỏi" },
  assessments: { group: "Quản lý nền tảng", title: "Bài kiểm tra" },
  analytics: { group: "Trí tuệ & Phân tích", title: "Phân tích" },
  monitoring: { group: "Trí tuệ & Phân tích", title: "Giám sát AI" },
  "ai-configuration": { group: "Trí tuệ & Phân tích", title: "Cấu hình AI" },
  system: { group: "Hệ thống", title: "Giám sát hệ thống" },
  "audit-logs": { group: "Hệ thống", title: "Nhật ký kiểm tra" },
  roles: { group: "Hệ thống", title: "Vai trò & Phân quyền" },
}

function getBreadcrumbs(pathname: string): {
  rootLabel: string
  rootHref: string
  groupLabel?: string
  currentLabel: string
} {
  if (pathname.startsWith("/admin")) {
    const parts = pathname.split("/").filter(Boolean)
    const sectionKey = parts[1] || "dashboard"
    const meta = ADMIN_SECTION_LABELS[sectionKey] || {
      group: "Quản trị",
      title: "Tổng quan",
    }
    return {
      rootLabel: "Quản trị",
      rootHref: "/admin/dashboard",
      groupLabel: meta.group,
      currentLabel: meta.title,
    }
  }
  if (pathname === "/" || pathname === "/user/dashboard") {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Tổng quan",
      currentLabel: "Bảng điều khiển",
    }
  }
  if (pathname.startsWith("/courses") || pathname.startsWith("/user/courses")) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Học tập",
      currentLabel: "Khóa học",
    }
  }
  if (pathname.startsWith("/user/learn")) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Học tập",
      currentLabel: "Bài học",
    }
  }
  if (pathname.startsWith("/user/assignments")) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Học tập",
      currentLabel: "Bài tập",
    }
  }
  if (
    pathname.startsWith("/assessments") ||
    pathname.startsWith("/user/assessments")
  ) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Học tập",
      currentLabel: "Bài kiểm tra",
    }
  }
  if (pathname.startsWith("/history")) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Học tập",
      currentLabel: "Lịch sử học tập",
    }
  }
  if (
    pathname.startsWith("/analytics") ||
    pathname.startsWith("/user/analytics")
  ) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Trí tuệ & Phân tích",
      currentLabel: "Phân tích học tập",
    }
  }
  if (pathname.startsWith("/user/recommendations")) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Trí tuệ & Phân tích",
      currentLabel: "Gợi ý AI",
    }
  }
  if (pathname.startsWith("/teacher")) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Quản lý",
      currentLabel: "Quản lý lớp học",
    }
  }
  if (
    pathname.startsWith("/settings") ||
    pathname.startsWith("/user/profile")
  ) {
    return {
      rootLabel: "Không gian học",
      rootHref: "/user/dashboard",
      groupLabel: "Tùy chọn",
      currentLabel: "Cài đặt tài khoản",
    }
  }
  return {
    rootLabel: "AdaptiveLearn AI",
    rootHref: "/",
    currentLabel: "Tổng quan",
  }
}

function Layout() {
  const routerState = useRouterState()
  const { user, isUser, isAdmin, logout } = useAuth()
  const pathname = routerState.location.pathname
  const crumbs = getBreadcrumbs(pathname)

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-w-0">
        <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center justify-between border-b bg-surface/95 backdrop-blur-sm px-4 md:px-6">
          <div className="flex items-center gap-2.5 min-w-0">
            <SidebarTrigger
              className="-ml-1 text-muted-foreground hover:text-foreground transition"
              aria-label="Mở/đóng thanh điều hướng"
            />
            <Separator orientation="vertical" className="h-4" />
            <nav
              aria-label="Đường dẫn điều hướng"
              className="flex items-center gap-1.5 text-xs min-w-0"
            >
              <Link
                to={crumbs.rootHref}
                className="text-muted-foreground hover:text-foreground transition-colors font-medium hidden sm:inline"
              >
                {crumbs.rootLabel}
              </Link>
              {crumbs.groupLabel && (
                <>
                  <ChevronRight
                    className="size-3.5 text-muted-foreground/60 hidden md:inline shrink-0"
                    aria-hidden="true"
                  />
                  <span className="text-muted-foreground hidden md:inline truncate">
                    {crumbs.groupLabel}
                  </span>
                </>
              )}
              <ChevronRight
                className="size-3.5 text-muted-foreground/60 hidden sm:inline shrink-0"
                aria-hidden="true"
              />
              <span className="font-semibold text-foreground truncate">
                {crumbs.currentLabel}
              </span>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {isAdmin ? (
              <Badge
                variant="outline"
                className="gap-1 font-mono font-semibold text-[11px] border-primary/30 bg-primary/10 text-primary"
              >
                <ShieldCheck className="size-3" aria-hidden="true" />{" "}
                {SystemRole.ADMIN}
              </Badge>
            ) : isUser ? (
              <Badge
                variant="outline"
                className="gap-1 font-mono font-medium text-[11px] text-muted-foreground border-border"
              >
                <BookOpen className="size-3 text-primary" aria-hidden="true" />{" "}
                {SystemRole.USER}
              </Badge>
            ) : null}

            {user && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-8 gap-2 px-2 text-xs font-normal"
                    aria-label="Menu tài khoản"
                  >
                    <Avatar className="size-6">
                      <AvatarFallback className="bg-primary/15 text-primary text-[10px] font-semibold">
                        {getInitials(user.full_name || user.email || "U")}
                      </AvatarFallback>
                    </Avatar>
                    <span className="hidden md:inline font-medium text-foreground max-w-[160px] truncate">
                      {user.full_name || user.email}
                    </span>
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-56">
                  <DropdownMenuLabel className="font-normal">
                    <div className="flex flex-col space-y-0.5">
                      <p className="text-xs font-semibold leading-none text-foreground">
                        {user.full_name || "Tài khoản"}
                      </p>
                      <p className="text-[11px] leading-none text-muted-foreground font-mono truncate pt-1">
                        {user.email}
                      </p>
                    </div>
                  </DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem asChild>
                    <Link
                      to={isAdmin ? "/settings" : "/user/profile"}
                      className="cursor-pointer text-xs"
                    >
                      <Settings className="mr-2 size-3.5" aria-hidden="true" />
                      Cài đặt tài khoản
                    </Link>
                  </DropdownMenuItem>
                  {isAdmin && (
                    <DropdownMenuItem asChild>
                      <Link
                        to="/user/dashboard"
                        className="cursor-pointer text-xs"
                      >
                        <UserCheck
                          className="mr-2 size-3.5"
                          aria-hidden="true"
                        />
                        Không gian Học tập
                      </Link>
                    </DropdownMenuItem>
                  )}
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
        </header>

        <main className="flex-1 min-w-0 p-4 md:p-6 lg:p-8">
          <div className="mx-auto w-full max-w-7xl min-w-0">
            <Outlet />
          </div>
        </main>
        <Footer />
      </SidebarInset>
    </SidebarProvider>
  )
}
