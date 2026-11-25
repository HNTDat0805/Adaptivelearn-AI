import { ShieldCheck } from "lucide-react"

import { cn } from "@/lib/utils"

interface FooterProps {
  variant?: "default" | "auth"
  className?: string
}

export function Footer({ variant = "default", className }: FooterProps) {
  const currentYear = new Date().getFullYear()
  const isAuth = variant === "auth"

  return (
    <footer
      className={cn(
        isAuth
          ? "py-4 px-4 sm:px-6 bg-transparent"
          : "border-t border-border/80 py-3.5 px-4 md:px-6 bg-surface",
        className,
      )}
    >
      <div
        className={cn(
          "mx-auto flex flex-col items-center gap-1.5 text-center text-xs text-muted-foreground sm:flex-row sm:justify-between sm:text-left",
          isAuth ? "max-w-3xl" : "max-w-7xl gap-2",
        )}
      >
        <div className="flex items-center gap-2">
          <span className="font-medium text-foreground">AdaptiveLearn AI</span>
          <span className="text-border-strong" aria-hidden="true">
            •
          </span>
          <span>© {currentYear}</span>
        </div>

        <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
          <ShieldCheck
            className="size-3.5 text-success shrink-0"
            aria-hidden="true"
          />
          <span>Học tập trực tuyến an toàn và tôn trọng quyền riêng tư</span>
        </div>
      </div>
    </footer>
  )
}
