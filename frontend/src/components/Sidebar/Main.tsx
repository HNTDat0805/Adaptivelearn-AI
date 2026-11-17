import { Link as RouterLink, useRouterState } from "@tanstack/react-router"
import type { LucideIcon } from "lucide-react"

import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import { cn } from "@/lib/utils"

export type Item = {
  icon: LucideIcon
  title: string
  path: string
}

interface MainProps {
  items: Item[]
  label?: string
}

export function Main({ items, label }: MainProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const router = useRouterState()
  const currentPath = router.location.pathname

  const handleMenuClick = () => {
    if (isMobile) {
      setOpenMobile(false)
    }
  }

  return (
    <SidebarGroup>
      {label && (
        <SidebarGroupLabel className="text-[11px] uppercase tracking-wider font-semibold text-sidebar-foreground/60">
          {label}
        </SidebarGroupLabel>
      )}
      <SidebarGroupContent>
        <SidebarMenu>
          {items.map((item) => {
            const isActive =
              currentPath === item.path ||
              (item.path === "/user/dashboard" && currentPath === "/") ||
              (item.path === "/user/courses" &&
                (currentPath === "/courses" ||
                  currentPath.startsWith("/user/courses/") ||
                  currentPath.startsWith("/user/learn/"))) ||
              (item.path === "/user/assessments" &&
                (currentPath.startsWith("/user/assessments/") ||
                  currentPath.startsWith("/assessments/"))) ||
              (item.path === "/user/analytics" &&
                currentPath === "/analytics") ||
              (item.path === "/user/profile" && currentPath === "/settings") ||
              (item.path === "/admin/dashboard" && currentPath === "/admin")

            return (
              <SidebarMenuItem key={item.path}>
                <SidebarMenuButton
                  tooltip={item.title}
                  isActive={isActive}
                  asChild
                  className={cn(
                    "transition-colors duration-150",
                    isActive &&
                      "bg-sidebar-accent text-sidebar-accent-foreground font-semibold [&>svg]:text-brand-mint",
                  )}
                >
                  <RouterLink to={item.path} onClick={handleMenuClick}>
                    <item.icon aria-hidden="true" />
                    <span>{item.title}</span>
                  </RouterLink>
                </SidebarMenuButton>
              </SidebarMenuItem>
            )
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}
