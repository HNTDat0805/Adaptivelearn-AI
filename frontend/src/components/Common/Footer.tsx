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
          "mx-auto flex items-center justify-center text-center text-xs text-muted-foreground",
          isAuth ? "max-w-3xl" : "max-w-7xl sm:justify-start sm:text-left",
        )}
      >
        <div className="flex items-center gap-2">
          <span className="font-medium text-foreground">AdaptiveLearn AI</span>
          <span className="text-border-strong" aria-hidden="true">
            •
          </span>
          <span>© {currentYear}</span>
        </div>
      </div>
    </footer>
  )
}
