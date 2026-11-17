import { ShieldCheck, Sparkles } from "lucide-react"
import { FaGithub } from "react-icons/fa"

export function Footer() {
  const currentYear = new Date().getFullYear()

  return (
    <footer className="border-t py-6 px-4 md:px-8 bg-background/50">
      <div className="mx-auto max-w-7xl flex flex-col gap-4 md:flex-row md:items-center md:justify-between text-xs text-muted-foreground">
        <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-4">
          <div className="flex items-center gap-1.5 font-semibold text-foreground">
            <Sparkles className="size-3.5 text-teal-600 dark:text-teal-400" />
            <span>AdaptiveLearn AI</span>
          </div>
          <span className="hidden sm:inline text-border">•</span>
          <span>Intelligent Adaptive Learning & Assessment Platform</span>
          <span className="hidden sm:inline text-border">•</span>
          <span>© {currentYear} MIT License</span>
        </div>

        <div className="flex flex-wrap items-center gap-4 sm:gap-6">
          <div className="flex items-center gap-1 text-[11px] text-muted-foreground/80">
            <ShieldCheck className="size-3.5 text-emerald-600" />
            <span>Privacy-First Proctoring</span>
          </div>
          <a
            href="https://github.com/AdaptiveLearn-AI"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="GitHub Repository"
            className="flex items-center gap-1.5 hover:text-foreground transition-colors"
          >
            <FaGithub className="h-4 w-4" />
            <span>GitHub</span>
          </a>
        </div>
      </div>
    </footer>
  )
}
