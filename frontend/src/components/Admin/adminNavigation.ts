import {
  Activity,
  BarChart3,
  BookOpen,
  ClipboardCheck,
  Eye,
  FileQuestion,
  FileText,
  Layers,
  LayoutDashboard,
  Lock,
  type LucideIcon,
  Server,
  Sliders,
  Users,
} from "lucide-react"

export type AdminSectionId =
  | "dashboard"
  | "users"
  | "roles"
  | "courses"
  | "classes"
  | "lessons"
  | "question-bank"
  | "assessments"
  | "analytics"
  | "monitoring"
  | "ai-configuration"
  | "system"
  | "audit-logs"

export interface AdminNavItem {
  id: AdminSectionId
  label: string
  pageTitle: string
  to: string
  section: AdminSectionId
  icon: LucideIcon
  matchPaths: string[]
}

export interface AdminNavGroup {
  id: string
  label: string
  items: AdminNavItem[]
}

export const ADMIN_NAV_GROUPS: AdminNavGroup[] = [
  {
    id: "overview",
    label: "Tổng quan",
    items: [
      {
        id: "dashboard",
        label: "Bảng điều khiển",
        pageTitle: "Tổng quan",
        to: "/admin/dashboard",
        section: "dashboard",
        icon: LayoutDashboard,
        matchPaths: ["/admin", "/admin/dashboard"],
      },
    ],
  },
  {
    id: "management",
    label: "Quản lý",
    items: [
      {
        id: "users",
        label: "Người dùng",
        pageTitle: "Người dùng",
        to: "/admin/users",
        section: "users",
        icon: Users,
        matchPaths: ["/admin/users"],
      },
      {
        id: "roles",
        label: "Vai trò & Phân quyền",
        pageTitle: "Vai trò & Phân quyền",
        to: "/admin/roles",
        section: "roles",
        icon: Lock,
        matchPaths: ["/admin/roles"],
      },
      {
        id: "courses",
        label: "Khóa học",
        pageTitle: "Quản lý Khóa học",
        to: "/admin/courses",
        section: "courses",
        icon: BookOpen,
        matchPaths: ["/admin/courses"],
      },
      {
        id: "classes",
        label: "Lớp học",
        pageTitle: "Quản lý Lớp học",
        to: "/admin/classes",
        section: "classes",
        icon: Layers,
        matchPaths: ["/admin/classes"],
      },
    ],
  },
  {
    id: "learning-assessment",
    label: "Học tập & Đánh giá",
    items: [
      {
        id: "lessons",
        label: "Bài học & Tài liệu",
        pageTitle: "Quản lý Bài học & Tài liệu",
        to: "/admin/lessons",
        section: "lessons",
        icon: FileText,
        matchPaths: ["/admin/lessons"],
      },
      {
        id: "question-bank",
        label: "Ngân hàng câu hỏi",
        pageTitle: "Ngân hàng Câu hỏi",
        to: "/admin/question-bank",
        section: "question-bank",
        icon: FileQuestion,
        matchPaths: ["/admin/question-bank"],
      },
      {
        id: "assessments",
        label: "Bài kiểm tra",
        pageTitle: "Bài kiểm tra & Đánh giá",
        to: "/admin/assessments",
        section: "assessments",
        icon: ClipboardCheck,
        matchPaths: ["/admin/assessments"],
      },
    ],
  },
  {
    id: "ai-monitoring",
    label: "AI & Giám sát",
    items: [
      {
        id: "analytics",
        label: "Phân tích nền tảng",
        pageTitle: "Phân tích Toàn Nền tảng",
        to: "/admin/analytics",
        section: "analytics",
        icon: BarChart3,
        matchPaths: ["/admin/analytics"],
      },
      {
        id: "monitoring",
        label: "Giám sát AI",
        pageTitle: "Giám sát Quan sát AI",
        to: "/admin/monitoring",
        section: "monitoring",
        icon: Eye,
        matchPaths: ["/admin/monitoring"],
      },
      {
        id: "ai-configuration",
        label: "Chính sách AI",
        pageTitle: "Cấu hình AI",
        to: "/admin/ai-configuration",
        section: "ai-configuration",
        icon: Sliders,
        matchPaths: ["/admin/ai-configuration"],
      },
    ],
  },
  {
    id: "system",
    label: "Hệ thống",
    items: [
      {
        id: "system",
        label: "Giám sát hệ thống",
        pageTitle: "Giám sát Hệ thống",
        to: "/admin/system",
        section: "system",
        icon: Server,
        matchPaths: ["/admin/system"],
      },
      {
        id: "audit-logs",
        label: "Nhật ký kiểm tra",
        pageTitle: "Nhật ký Kiểm tra & Lưu trữ",
        to: "/admin/audit-logs",
        section: "audit-logs",
        icon: Activity,
        matchPaths: ["/admin/audit-logs"],
      },
    ],
  },
]

export interface AdminRouteMeta {
  groupLabel: string
  item: AdminNavItem
}

/** Check whether the current pathname activates an Admin navigation item. */
export function isAdminNavItemActive(
  pathname: string,
  item: AdminNavItem,
): boolean {
  const normalized =
    pathname.length > 1 && pathname.endsWith("/")
      ? pathname.slice(0, -1)
      : pathname
  return item.matchPaths.some((prefix) => normalized === prefix)
}

/** Resolve group label and navigation metadata for the active Admin path. */
export function resolveAdminRouteMeta(pathname: string): AdminRouteMeta {
  for (const group of ADMIN_NAV_GROUPS) {
    for (const item of group.items) {
      if (isAdminNavItemActive(pathname, item)) {
        return { groupLabel: group.label, item }
      }
    }
  }
  const fallbackGroup = ADMIN_NAV_GROUPS[0]
  return {
    groupLabel: fallbackGroup.label,
    item: fallbackGroup.items[0],
  }
}
