import { ShieldCheck } from "lucide-react"

export function Footer() {
  const currentYear = new Date().getFullYear()

  return (
    <footer className="border-t border-border/80 py-3.5 px-4 md:px-6 bg-surface">
      <div className="mx-auto max-w-7xl flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between text-xs text-muted-foreground">
        <div className="flex items-center gap-2">
          <span className="font-medium text-foreground">AdaptiveLearn AI</span>
          <span className="text-border">•</span>
          <span>© {currentYear}</span>
        </div>

        <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
          <ShieldCheck
            className="size-3.5 text-success shrink-0"
            aria-hidden="true"
          />
          <span>Nền tảng học tập tôn trọng quyền riêng tư</span>
        </div>
      </div>
    </footer>
  )
}
