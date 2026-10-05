import {
  BarChart3,
  BookOpen,
  GraduationCap,
  History,
  Home,
  Users,
} from "lucide-react"

import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { type Item, Main } from "./Main"
import { User } from "./User"

const studentItems: Item[] = [
  { icon: Home, title: "Dashboard", path: "/" },
  { icon: BookOpen, title: "My Courses", path: "/courses" },
  { icon: History, title: "Learning History", path: "/history" },
  { icon: BarChart3, title: "Analytics", path: "/analytics" },
]

export function AppSidebar() {
  const { user: currentUser } = useAuth()

  const isTeacherOrAdmin =
    currentUser?.roles?.includes("teacher") ||
    currentUser?.roles?.includes("admin") ||
    (currentUser as any)?.is_superuser

  const items = isTeacherOrAdmin
    ? [
        ...studentItems,
        { icon: GraduationCap, title: "Teacher Hub", path: "/teacher" },
        { icon: Users, title: "Admin", path: "/admin" },
      ]
    : studentItems

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="px-4 py-6 group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" />
      </SidebarHeader>
      <SidebarContent>
        <Main items={items} />
      </SidebarContent>
      <SidebarFooter>
        <SidebarAppearance />
        <User user={currentUser} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
