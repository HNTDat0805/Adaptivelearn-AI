import { Monitor, Moon, Sun } from "lucide-react"

import { type Theme, useTheme } from "@/components/Common/ThemeProvider"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

export const Appearance = () => {
  const { setTheme, theme } = useTheme()
  const Icon = theme === "dark" ? Moon : theme === "light" ? Sun : Monitor

  return (
    <div className="flex items-center justify-center">
      <DropdownMenu modal={false}>
        <DropdownMenuTrigger asChild>
          <Button data-testid="theme-button" variant="outline" size="icon">
            <Icon className="h-[1.2rem] w-[1.2rem]" aria-hidden="true" />
            <span className="sr-only">Chuyển đổi giao diện</span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem
            data-testid="light-mode"
            onClick={() => setTheme("light" as Theme)}
          >
            <Sun className="mr-2 h-4 w-4" aria-hidden="true" />
            Sáng
          </DropdownMenuItem>
          <DropdownMenuItem
            data-testid="dark-mode"
            onClick={() => setTheme("dark" as Theme)}
          >
            <Moon className="mr-2 h-4 w-4" aria-hidden="true" />
            Tối
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => setTheme("system" as Theme)}>
            <Monitor className="mr-2 h-4 w-4" aria-hidden="true" />
            Theo hệ thống
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}
