import { ShieldCheck, Sparkles } from "lucide-react"
import { FaGithub } from "react-icons/fa"

export function Footer() {
  const currentYear = new Date().getFullYear()

  return (
    <footer className="border-t border-border py-5 px-4 md:px-6 bg-surface/60">
      <div className="mx-auto max-w-7xl flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between text-xs text-muted-foreground">
        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          <div className="flex items-center gap-1.5 font-semibold text-foreground">
            <Sparkles className="size-3.5 text-ai-accent" aria-hidden="true" />
            <span>AdaptiveLearn AI</span>
          </div>
          <span className="hidden sm:inline text-border">•</span>
          <span>Nền tảng Học tập Thích ứng Lấy con người làm trung tâm</span>
          <span className="hidden sm:inline text-border">•</span>
          <span>© {currentYear}</span>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
            <ShieldCheck className="size-3.5 text-success" aria-hidden="true" />
            <span>Dữ liệu quan sát bảo vệ quyền riêng tư</span>
          </div>
          <a
            href="https://github.com/HNTDat0805/Adaptivelearn-AI"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Kho mã nguồn GitHub"
            className="flex items-center gap-1.5 hover:text-foreground transition-colors"
          >
            <FaGithub className="h-4 w-4" aria-hidden="true" />
            <span>GitHub</span>
          </a>
        </div>
      </div>
    </footer>
  )
}
