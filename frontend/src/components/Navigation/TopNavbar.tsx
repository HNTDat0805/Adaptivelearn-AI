import { Link, useNavigate, useRouterState } from "@tanstack/react-router"
import {
  Activity,
  BarChart3,
  BookOpen,
  ChevronDown,
  ClipboardCheck,
  Eye,
  FileQuestion,
  FileText,
  GraduationCap,
  History,
  Home,
  Layers,
  LayoutDashboard,
  Lock,
  LogOut,
  type LucideIcon,
  Menu,
  Plus,
  Server,
  Settings,
  ShieldCheck,
  Sliders,
  User,
  UserCheck,
  Users,
  Video,
  X,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"

import { Logo } from "@/components/Common/Logo"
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
import { cn } from "@/lib/utils"
import { getDefaultHomeRoute, getInitials } from "@/utils"

type NavLeaf = {
  id: string
  label: string
  to: string
  icon: LucideIcon
  matchPaths?: string[]
  search?: Record<string, string>
}

type NavNode =
  | {
      type: "link"
      id: string
      label: string
      to: string
      icon: LucideIcon
      matchPaths?: string[]
      search?: Record<string, string>
      separatorBefore?: boolean
    }
  | {
      type: "group"
      id: string
      label: string
      items: NavLeaf[]
    }

const STUDENT_PRIMARY_NAV: NavNode[] = [
  {
    type: "link",
    id: "user-dashboard",
    label: "Tổng quan",
    to: "/user/dashboard",
    icon: Home,
    matchPaths: ["/", "/user/dashboard"],
  },
  {
    type: "link",
    id: "user-courses",
    label: "Lớp học",
    to: "/user/courses",
    icon: BookOpen,
    matchPaths: ["/courses", "/user/courses", "/user/learn"],
  },
  {
    type: "group",
    id: "user-evaluations",
    label: "Đánh giá",
    items: [
      {
        id: "user-assessments",
        label: "Bài kiểm tra",
        to: "/user/assessments",
        icon: ClipboardCheck,
        matchPaths: ["/user/assessments", "/assessments"],
      },
      {
        id: "user-assignments",
        label: "Bài tập",
        to: "/user/assignments",
        icon: FileText,
        matchPaths: ["/user/assignments"],
      },
      {
        id: "user-history",
        label: "Kết quả",
        to: "/history",
        icon: History,
        matchPaths: ["/history"],
      },
    ],
  },
  {
    type: "link",
    id: "user-analytics",
    label: "Phân tích",
    to: "/user/analytics",
    icon: BarChart3,
    matchPaths: ["/user/analytics", "/analytics"],
  },
]

const TEACHER_PRIMARY_NAV: NavNode[] = [
  {
    type: "link",
    id: "teacher-classroom",
    label: "Lớp học của tôi",
    to: "/teacher",
    search: { tab: "classroom" },
    icon: GraduationCap,
    matchPaths: ["/teacher"],
  },
  {
    type: "link",
    id: "teacher-proctoring",
    label: "Giám sát thi",
    to: "/teacher",
    search: { tab: "proctoring" },
    icon: Eye,
    matchPaths: ["/teacher"],
  },
  {
    type: "link",
    id: "teacher-assessments",
    label: "Đánh giá",
    to: "/teacher",
    search: { tab: "assessments" },
    icon: ClipboardCheck,
    matchPaths: ["/teacher"],
  },
]

const TEACHER_NAV_ITEM: NavNode = {
  type: "link",
  id: "teacher-workspace",
  label: "Giảng dạy",
  to: "/teacher",
  icon: GraduationCap,
  matchPaths: ["/teacher"],
  separatorBefore: true,
}

const ADMIN_PRIMARY_NAV: NavNode[] = [
  {
    type: "link",
    id: "admin-dashboard",
    label: "Tổng quan",
    to: "/admin/dashboard",
    icon: LayoutDashboard,
    matchPaths: ["/admin", "/admin/dashboard"],
  },
  {
    type: "group",
    id: "admin-academics",
    label: "Học vụ",
    items: [
      {
        id: "admin-courses",
        label: "Khóa học",
        to: "/admin/courses",
        icon: BookOpen,
        matchPaths: ["/admin/courses"],
      },
      {
        id: "admin-classes",
        label: "Lớp học",
        to: "/admin/classes",
        icon: Layers,
        matchPaths: ["/admin/classes"],
      },
      {
        id: "admin-lessons",
        label: "Bài học",
        to: "/admin/lessons",
        icon: FileText,
        matchPaths: ["/admin/lessons"],
      },
      {
        id: "admin-questions",
        label: "Ngân hàng câu hỏi",
        to: "/admin/question-bank",
        icon: FileQuestion,
        matchPaths: ["/admin/question-bank"],
      },
      {
        id: "admin-assessments",
        label: "Bài kiểm tra",
        to: "/admin/assessments",
        icon: ClipboardCheck,
        matchPaths: ["/admin/assessments"],
      },
    ],
  },
  {
    type: "group",
    id: "admin-intelligence",
    label: "Trí tuệ & Giám sát",
    items: [
      {
        id: "admin-analytics",
        label: "Phân tích nền tảng",
        to: "/admin/analytics",
        icon: BarChart3,
        matchPaths: ["/admin/analytics"],
      },
      {
        id: "admin-monitoring",
        label: "Giám sát AI",
        to: "/admin/monitoring",
        icon: Eye,
        matchPaths: ["/admin/monitoring"],
      },
      {
        id: "admin-ai-config",
        label: "Cấu hình AI",
        to: "/admin/ai-configuration",
        icon: Sliders,
        matchPaths: ["/admin/ai-configuration"],
      },
    ],
  },
  {
    type: "group",
    id: "admin-system",
    label: "Hệ thống",
    items: [
      {
        id: "admin-users",
        label: "Người dùng",
        to: "/admin/users",
        icon: Users,
        matchPaths: ["/admin/users"],
      },
      {
        id: "admin-roles",
        label: "Vai trò & Phân quyền",
        to: "/admin/roles",
        icon: Lock,
        matchPaths: ["/admin/roles"],
      },
      {
        id: "admin-health",
        label: "Giám sát hệ thống",
        to: "/admin/system",
        icon: Server,
        matchPaths: ["/admin/system"],
      },
      {
        id: "admin-audit",
        label: "Nhật ký kiểm tra",
        to: "/admin/audit-logs",
        icon: Activity,
        matchPaths: ["/admin/audit-logs"],
      },
    ],
  },
]

function isPathMatch(
  pathname: string,
  target: string,
  matchPaths?: string[],
  search?: Record<string, string>,
  currentSearchTab?: string,
): boolean {
  if (search?.tab && pathname === target) {
    const effectiveTab = currentSearchTab || "classroom"
    return effectiveTab === search.tab
  }
  if (pathname === target) return true
  const prefixes = matchPaths ?? [target]
  return prefixes.some((prefix) => {
    if (prefix === "/") return pathname === "/"
    return pathname === prefix || pathname.startsWith(`${prefix}/`)
  })
}

export function TopNavbar() {
  const navigate = useNavigate()
  const routerState = useRouterState()
  const pathname = routerState.location.pathname
  const currentSearchTab = (
    routerState.location.search as { tab?: string } | undefined
  )?.tab
  const { user, isAdmin, isTeacher, isStudent, hasPermission, logout } =
    useAuth()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const prevPathnameRef = useRef(pathname)

  const canCreateRoom = hasPermission("course:update")
  const canCreateClass = hasPermission("course:create")
  const showTeacherQuickActions =
    isTeacher && !isAdmin && (canCreateRoom || canCreateClass)

  const handleTeacherAction = (action: "create-room" | "create-class") => {
    setMobileMenuOpen(false)
    void navigate({
      to: "/teacher",
      search: (action === "create-room"
        ? { tab: "classroom", action }
        : {
            ...(currentSearchTab && currentSearchTab !== "classroom"
              ? { tab: currentSearchTab }
              : {}),
            action,
          }) as never,
      replace: pathname === "/teacher",
    })
  }

  const navNodes: NavNode[] = isAdmin
    ? ADMIN_PRIMARY_NAV
    : isTeacher && isStudent
      ? [...STUDENT_PRIMARY_NAV, TEACHER_NAV_ITEM]
      : isTeacher
        ? TEACHER_PRIMARY_NAV
        : STUDENT_PRIMARY_NAV

  useEffect(() => {
    if (prevPathnameRef.current !== pathname) {
      prevPathnameRef.current = pathname
      setMobileMenuOpen(false)
    }
  }, [pathname])

  useEffect(() => {
    if (!mobileMenuOpen) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMobileMenuOpen(false)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [mobileMenuOpen])

  const homeHref = getDefaultHomeRoute(user)

  return (
    <header
      data-testid="top-navbar"
      className="sticky top-0 z-30 border-b border-border/85 bg-surface/95 backdrop-blur supports-[backdrop-filter]:bg-surface/85"
    >
      <div className="mx-auto flex h-15 max-w-[1400px] items-center justify-between gap-3 px-4 md:px-6 lg:px-8">
        {/* Left: Mobile drawer button + Brand + Desktop Primary Navigation */}
        <div className="flex items-center gap-3 lg:gap-6 min-w-0">
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="lg:hidden text-foreground hover:bg-surface-secondary shrink-0"
            aria-label={
              mobileMenuOpen ? "Đóng menu điều hướng" : "Mở menu điều hướng"
            }
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-primary-nav"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
          >
            {mobileMenuOpen ? (
              <X className="size-5" aria-hidden="true" />
            ) : (
              <Menu className="size-5" aria-hidden="true" />
            )}
          </Button>

          <Logo variant="responsive" to={homeHref} className="shrink-0" />

          <nav
            aria-label="Điều hướng chính"
            className="hidden lg:flex items-center gap-1"
          >
            {navNodes.map((node) => {
              if (node.type === "link") {
                const active = isPathMatch(
                  pathname,
                  node.to,
                  node.matchPaths,
                  node.search,
                  currentSearchTab,
                )
                return (
                  <div key={node.id} className="flex items-center">
                    {node.separatorBefore && (
                      <span
                        aria-hidden="true"
                        className="mx-1.5 h-4 w-px bg-border"
                      />
                    )}
                    <Link
                      to={node.to}
                      search={node.search as never}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        active
                          ? "bg-primary-soft text-primary font-semibold"
                          : "font-medium text-muted-foreground hover:bg-surface-secondary hover:text-foreground",
                      )}
                    >
                      <node.icon
                        className={cn(
                          "size-4 shrink-0",
                          active ? "text-primary" : "text-muted-foreground",
                        )}
                        aria-hidden="true"
                      />
                      <span>{node.label}</span>
                    </Link>
                  </div>
                )
              }

              const groupActive = node.items.some((item) =>
                isPathMatch(pathname, item.to, item.matchPaths),
              )

              return (
                <DropdownMenu key={node.id} modal={false}>
                  <DropdownMenuTrigger asChild>
                    <button
                      type="button"
                      className={cn(
                        "inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-sm whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        groupActive
                          ? "bg-primary-soft text-primary font-semibold"
                          : "font-medium text-muted-foreground hover:bg-surface-secondary hover:text-foreground",
                      )}
                    >
                      <span>{node.label}</span>
                      <ChevronDown
                        className={cn(
                          "size-3.5 shrink-0 transition-transform",
                          groupActive
                            ? "text-primary"
                            : "text-muted-foreground",
                        )}
                        aria-hidden="true"
                      />
                    </button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="center" className="w-52 p-1.5">
                    {node.items.map((item) => {
                      const itemActive = isPathMatch(
                        pathname,
                        item.to,
                        item.matchPaths,
                      )
                      return (
                        <DropdownMenuItem
                          key={item.id}
                          asChild
                          className={cn(
                            "cursor-pointer text-xs py-2",
                            itemActive &&
                              "bg-primary-soft text-primary font-semibold focus:bg-primary-soft focus:text-primary",
                          )}
                        >
                          <Link
                            to={item.to}
                            aria-current={itemActive ? "page" : undefined}
                            className="flex items-center gap-2"
                          >
                            <item.icon
                              className={cn(
                                "size-3.5 shrink-0",
                                itemActive
                                  ? "text-primary"
                                  : "text-muted-foreground",
                              )}
                              aria-hidden="true"
                            />
                            <span>{item.label}</span>
                          </Link>
                        </DropdownMenuItem>
                      )
                    })}
                  </DropdownMenuContent>
                </DropdownMenu>
              )
            })}
          </nav>
        </div>

        {/* Right: Teacher Quick Actions + Role Indicator + Theme Utility + Account Dropdown */}
        <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
          {showTeacherQuickActions && (
            <div className="hidden md:flex items-center gap-1.5 pr-1">
              {canCreateRoom && (
                <Button
                  type="button"
                  size="sm"
                  data-testid="navbar-create-room"
                  className="gap-1.5 h-8 px-3 text-xs whitespace-nowrap"
                  onClick={() => handleTeacherAction("create-room")}
                >
                  <Video className="size-3.5 shrink-0" aria-hidden="true" />
                  <span>Tạo phòng học</span>
                </Button>
              )}
              {canCreateClass && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  data-testid="navbar-create-class"
                  className="gap-1.5 h-8 px-3 text-xs bg-surface whitespace-nowrap"
                  onClick={() => handleTeacherAction("create-class")}
                >
                  <Plus className="size-3.5 shrink-0" aria-hidden="true" />
                  <span>Tạo lớp</span>
                </Button>
              )}
            </div>
          )}

          {isAdmin && (
            <Badge
              variant="outline"
              className="hidden sm:inline-flex gap-1 font-medium text-xs px-2 py-0.5 border-primary/25 bg-primary-soft text-primary"
            >
              <ShieldCheck className="size-3" aria-hidden="true" />
              Quản trị
            </Badge>
          )}

          <ThemeMenuButton />

          {user && (
            <DropdownMenu modal={false}>
              <DropdownMenuTrigger asChild>
                <Button
                  data-testid="user-menu"
                  variant="ghost"
                  size="sm"
                  className="h-8 gap-2 rounded-full sm:rounded-lg px-1.5 sm:px-2 text-xs font-normal hover:bg-surface-secondary"
                  aria-label="Menu tài khoản"
                >
                  <Avatar className="size-7 border border-border">
                    <AvatarFallback className="bg-primary text-primary-foreground text-xs font-semibold">
                      {getInitials(user.full_name || user.email || "U")}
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
                      {user.full_name || "Tài khoản"}
                    </p>
                    <p className="text-[11px] leading-none text-muted-foreground font-mono truncate pt-1">
                      {user.email}
                    </p>
                  </div>
                </DropdownMenuLabel>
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
                {isAdmin && (
                  <>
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
                  </>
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
      </div>

      {/* Responsive Mobile Top-Dropdown Menu (replaces old left AppSidebar on small viewports) */}
      {mobileMenuOpen && (
        <div
          id="mobile-primary-nav"
          className="lg:hidden border-t border-border bg-surface shadow-sm max-h-[calc(100vh-3.5rem)] overflow-y-auto"
        >
          <nav
            aria-label="Menu điều hướng di động"
            className="mx-auto max-w-[1400px] px-4 py-3 space-y-3 md:px-6"
          >
            {showTeacherQuickActions && (
              <div className="flex flex-col gap-2 pb-2 border-b border-border md:hidden">
                {canCreateRoom && (
                  <Button
                    type="button"
                    size="sm"
                    className="w-full justify-center gap-1.5 h-9 text-xs"
                    onClick={() => handleTeacherAction("create-room")}
                  >
                    <Video className="size-4 shrink-0" aria-hidden="true" />
                    <span>Tạo phòng học</span>
                  </Button>
                )}
                {canCreateClass && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="w-full justify-center gap-1.5 h-9 text-xs bg-surface"
                    onClick={() => handleTeacherAction("create-class")}
                  >
                    <Plus className="size-4 shrink-0" aria-hidden="true" />
                    <span>Tạo lớp</span>
                  </Button>
                )}
              </div>
            )}

            {navNodes.map((node) => {
              if (node.type === "link") {
                const active = isPathMatch(
                  pathname,
                  node.to,
                  node.matchPaths,
                  node.search,
                  currentSearchTab,
                )
                return (
                  <Link
                    key={node.id}
                    to={node.to}
                    search={node.search as never}
                    onClick={() => setMobileMenuOpen(false)}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm transition-colors",
                      active
                        ? "bg-primary-soft text-primary font-semibold"
                        : "text-foreground hover:bg-surface-secondary",
                    )}
                  >
                    <node.icon
                      className={cn(
                        "size-4 shrink-0",
                        active ? "text-primary" : "text-muted-foreground",
                      )}
                      aria-hidden="true"
                    />
                    <span>{node.label}</span>
                  </Link>
                )
              }

              return (
                <div key={node.id} className="space-y-1 pt-1">
                  <p className="px-3 text-xs font-medium text-muted-foreground">
                    {node.label}
                  </p>
                  <div className="space-y-0.5">
                    {node.items.map((item) => {
                      const active = isPathMatch(
                        pathname,
                        item.to,
                        item.matchPaths,
                      )
                      return (
                        <Link
                          key={item.id}
                          to={item.to}
                          onClick={() => setMobileMenuOpen(false)}
                          aria-current={active ? "page" : undefined}
                          className={cn(
                            "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
                            active
                              ? "bg-primary-soft text-primary font-semibold"
                              : "text-foreground hover:bg-surface-secondary",
                          )}
                        >
                          <item.icon
                            className={cn(
                              "size-4 shrink-0",
                              active ? "text-primary" : "text-muted-foreground",
                            )}
                            aria-hidden="true"
                          />
                          <span>{item.label}</span>
                        </Link>
                      )
                    })}
                  </div>
                </div>
              )
            })}

            {user && (
              <div className="border-t border-border pt-3 space-y-1">
                <p className="px-3 text-xs font-medium text-muted-foreground">
                  Tài khoản
                </p>
                <Link
                  to="/user/profile"
                  onClick={() => setMobileMenuOpen(false)}
                  className={cn(
                    "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
                    pathname === "/user/profile"
                      ? "bg-primary-soft text-primary font-semibold"
                      : "text-foreground hover:bg-surface-secondary",
                  )}
                >
                  <User
                    className="size-4 shrink-0 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <span>Hồ sơ cá nhân</span>
                </Link>
                <Link
                  to="/settings"
                  onClick={() => setMobileMenuOpen(false)}
                  className={cn(
                    "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
                    pathname === "/settings"
                      ? "bg-primary-soft text-primary font-semibold"
                      : "text-foreground hover:bg-surface-secondary",
                  )}
                >
                  <Settings
                    className="size-4 shrink-0 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <span>Cài đặt</span>
                </Link>
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false)
                    logout()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-destructive transition-colors hover:bg-destructive/10"
                >
                  <LogOut className="size-4 shrink-0" aria-hidden="true" />
                  <span>Đăng xuất</span>
                </button>
              </div>
            )}
          </nav>
        </div>
      )}
    </header>
  )
}
export default TopNavbar
