import { Link as RouterLink } from "@tanstack/react-router"
import { ChevronsUpDown, LogOut, Settings } from "lucide-react"

import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { getInitials } from "@/utils"

interface UserInfoProps {
  fullName?: string
  email?: string
  onLightSurface?: boolean
}

function UserInfo({ fullName, email, onLightSurface = false }: UserInfoProps) {
  return (
    <div className="flex items-center gap-2.5 w-full min-w-0">
      <Avatar className="size-8 border border-sidebar-border">
        <AvatarFallback className="bg-brand-jade text-white text-xs font-semibold">
          {getInitials(fullName || email || "User")}
        </AvatarFallback>
      </Avatar>
      <div className="flex flex-col items-start min-w-0">
        <p
          className={
            onLightSurface
              ? "text-sm font-semibold truncate w-full text-foreground"
              : "text-sm font-medium truncate w-full text-sidebar-foreground"
          }
        >
          {fullName || "Người dùng"}
        </p>
        <p
          className={
            onLightSurface
              ? "text-xs text-muted-foreground truncate w-full font-mono"
              : "text-xs text-sidebar-foreground/70 truncate w-full font-mono"
          }
        >
          {email}
        </p>
      </div>
    </div>
  )
}

export function User({ user }: { user: any }) {
  const { logout, isAdmin } = useAuth()
  const { isMobile, setOpenMobile } = useSidebar()

  if (!user) return null

  const handleMenuClick = () => {
    if (isMobile) {
      setOpenMobile(false)
    }
  }
  const handleLogout = async () => {
    logout()
  }

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              size="lg"
              className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
              data-testid="user-menu"
            >
              <UserInfo fullName={user?.full_name} email={user?.email} />
              <ChevronsUpDown className="ml-auto size-4 text-sidebar-foreground/70" />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className="w-(--radix-dropdown-menu-trigger-width) min-w-56 rounded-lg"
            side={isMobile ? "bottom" : "right"}
            align="end"
            sideOffset={4}
          >
            <DropdownMenuLabel className="p-2 font-normal">
              <UserInfo
                fullName={user?.full_name}
                email={user?.email}
                onLightSurface
              />
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <RouterLink
              to={isAdmin ? "/settings" : "/user/profile"}
              onClick={handleMenuClick}
            >
              <DropdownMenuItem>
                <Settings />
                Cài đặt tài khoản
              </DropdownMenuItem>
            </RouterLink>
            <DropdownMenuItem
              onClick={handleLogout}
              className="text-destructive focus:text-destructive"
            >
              <LogOut />
              Đăng xuất
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
