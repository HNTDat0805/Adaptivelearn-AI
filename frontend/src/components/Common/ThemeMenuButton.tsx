import { type LucideIcon, Monitor, Moon, Sun } from "lucide-react"

import { type Theme, useTheme } from "@/components/Common/ThemeProvider"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

const THEME_ICONS: Record<Theme, LucideIcon> = {
  system: Monitor,
  light: Sun,
  dark: Moon,
}

/** Shared light/dark/system theme selector button for global and admin topbars. */
export function ThemeMenuButton() {
  const { setTheme, theme } = useTheme()
  const ThemeIcon = THEME_ICONS[theme]

  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button
          data-testid="theme-button"
          variant="ghost"
          size="icon-sm"
          className="text-muted-foreground hover:text-foreground hover:bg-surface-secondary"
          aria-label="Chuyển đổi giao diện sáng tối"
        >
          <ThemeIcon className="size-4" aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-40">
        <DropdownMenuItem
          data-testid="light-mode"
          onClick={() => setTheme("light")}
          className="text-xs"
        >
          <Sun className="size-3.5" aria-hidden="true" />
          Sáng
        </DropdownMenuItem>
        <DropdownMenuItem
          data-testid="dark-mode"
          onClick={() => setTheme("dark")}
          className="text-xs"
        >
          <Moon className="size-3.5" aria-hidden="true" />
          Tối
        </DropdownMenuItem>
        <DropdownMenuItem
          onClick={() => setTheme("system")}
          className="text-xs"
        >
          <Monitor className="size-3.5" aria-hidden="true" />
          Theo hệ thống
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
