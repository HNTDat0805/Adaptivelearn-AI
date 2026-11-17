import {
  Activity,
  BarChart3,
  BookOpen,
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
  Server,
  Settings,
  Sliders,
  Sparkles,
  UserCheck,
  Users,
} from "lucide-react"

import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { type Item, Main } from "./Main"
import { User } from "./User"

const userOverviewItems: Item[] = [
  { icon: Home, title: "Bảng điều khiển", path: "/user/dashboard" },
]

const userLearningItems: Item[] = [
  { icon: BookOpen, title: "Khóa học & Lớp học", path: "/user/courses" },
  { icon: FileText, title: "Bài tập", path: "/user/assignments" },
  { icon: ClipboardCheck, title: "Bài kiểm tra", path: "/user/assessments" },
  { icon: History, title: "Lịch sử học tập", path: "/history" },
]

const userIntelligenceItems: Item[] = [
  { icon: BarChart3, title: "Phân tích học tập", path: "/user/analytics" },
  {
    icon: Sparkles,
    title: "Gợi ý AI",
    path: "/user/recommendations",
  },
]

const adminOverviewItems: Item[] = [
  { icon: LayoutDashboard, title: "Bảng điều khiển", path: "/admin/dashboard" },
]

const adminPlatformManagementItems: Item[] = [
  { icon: Users, title: "Người dùng", path: "/admin/users" },
  { icon: BookOpen, title: "Khóa học", path: "/admin/courses" },
  { icon: Layers, title: "Lớp học", path: "/admin/classes" },
  { icon: FileText, title: "Bài học", path: "/admin/lessons" },
  {
    icon: FileQuestion,
    title: "Ngân hàng câu hỏi",
    path: "/admin/question-bank",
  },
  { icon: ClipboardCheck, title: "Bài kiểm tra", path: "/admin/assessments" },
]

const adminIntelligenceItems: Item[] = [
  { icon: BarChart3, title: "Phân tích", path: "/admin/analytics" },
  { icon: Eye, title: "Giám sát AI", path: "/admin/monitoring" },
  { icon: Sliders, title: "Cấu hình AI", path: "/admin/ai-configuration" },
]

const adminSystemItems: Item[] = [
  { icon: Server, title: "Giám sát hệ thống", path: "/admin/system" },
  { icon: Activity, title: "Nhật ký kiểm tra", path: "/admin/audit-logs" },
  { icon: Lock, title: "Vai trò & Phân quyền", path: "/admin/roles" },
]

export function AppSidebar() {
  const { user: currentUser, isAdmin, canViewClassIntelligence } = useAuth()

  const userCourseworkItems: Item[] = [
    ...userLearningItems,
    ...(canViewClassIntelligence && !isAdmin
      ? [
          {
            icon: GraduationCap,
            title: "Quản lý lớp học",
            path: "/teacher",
          },
        ]
      : []),
  ]

  const preferenceItems: Item[] = [
    {
      icon: isAdmin ? Settings : UserCheck,
      title: "Cài đặt tài khoản",
      path: isAdmin ? "/settings" : "/user/profile",
    },
  ]

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="px-4 py-5 border-b border-sidebar-border group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" tone="sidebar" />
      </SidebarHeader>
      <SidebarContent className="gap-1 py-2">
        {isAdmin ? (
          <>
            <Main label="Tổng quan" items={adminOverviewItems} />
            <Main
              label="Quản lý nền tảng"
              items={adminPlatformManagementItems}
            />
            <Main label="Trí tuệ & Phân tích" items={adminIntelligenceItems} />
            <Main label="Hệ thống" items={adminSystemItems} />
          </>
        ) : (
          <>
            <Main label="Tổng quan" items={userOverviewItems} />
            <Main label="Học tập" items={userCourseworkItems} />
            <Main label="Trí tuệ & Phân tích" items={userIntelligenceItems} />
          </>
        )}
        <SidebarGroup>
          <SidebarGroupLabel className="text-[11px] uppercase tracking-wider font-semibold text-sidebar-foreground/60">
            Tùy chọn
          </SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarAppearance />
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
        <Main items={preferenceItems} />
      </SidebarContent>
      <SidebarFooter className="border-t border-sidebar-border pt-2">
        <User user={currentUser} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
