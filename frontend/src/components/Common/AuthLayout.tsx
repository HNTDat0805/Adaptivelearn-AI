import { BookOpen, GraduationCap, Laptop, PenTool } from "lucide-react"

import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { cn } from "@/lib/utils"

interface AuthLayoutProps {
  children: React.ReactNode
  tagline?: string
  cardClassName?: string
}

export function AuthLayout({ children, cardClassName }: AuthLayoutProps) {
  const currentYear = new Date().getFullYear()

  return (
    <div
      data-testid="auth-layout"
      className="relative flex min-h-svh w-full flex-col justify-between overflow-x-clip bg-background text-foreground"
    >
      {/* Unified Blue-Cyan blurred decorative background */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 overflow-hidden"
      >
        <div className="absolute -top-32 -left-24 size-[420px] rounded-full bg-primary/12 blur-3xl dark:bg-primary/15" />
        <div className="absolute -right-24 top-1/4 size-[380px] rounded-full bg-accent-cyan/15 blur-3xl dark:bg-accent-cyan/10" />
        <div className="absolute -bottom-32 left-1/3 size-[400px] rounded-full bg-secondary blur-3xl opacity-80 dark:opacity-50" />

        {/* Subtle blurred educational motifs */}
        <Laptop className="hidden sm:block absolute top-[22%] left-[7%] size-28 -rotate-12 text-primary opacity-[0.20] blur-[0.5px] dark:opacity-[0.15]" />
        <BookOpen className="hidden sm:block absolute bottom-[22%] left-[12%] size-24 rotate-6 text-info opacity-[0.20] blur-[0.5px] dark:text-accent-cyan dark:opacity-[0.14]" />
        <GraduationCap className="hidden sm:block absolute top-[18%] right-[8%] size-32 rotate-12 text-primary opacity-[0.20] blur-[0.5px] dark:opacity-[0.15]" />
        <PenTool className="hidden sm:block absolute bottom-[20%] right-[11%] size-24 -rotate-12 text-info opacity-[0.20] blur-[0.5px] dark:text-accent-cyan dark:opacity-[0.14]" />

        {/* Gentle blue-tinted blur overlay so foreground content remains crisp */}
        <div className="absolute inset-0 bg-gradient-to-br from-secondary/55 via-primary/[0.06] to-accent-cyan/[0.09] backdrop-blur-[1px] dark:from-background/30 dark:via-background/20 dark:to-primary/[0.06]" />
      </div>

      {/* Top Header: Logo top-left + Theme switcher top-right */}
      <header className="relative z-10 flex w-full items-center justify-between px-4 py-4 sm:px-8 sm:py-5 lg:px-10">
        <Logo variant="full" tone="default" size="default" asLink={true} />
        <Appearance />
      </header>

      {/* Centered Content: Intro above + Form card centered */}
      <main className="relative z-10 mx-auto flex w-full max-w-[640px] flex-1 flex-col items-center justify-center px-4 py-6 sm:px-6">
        <div
          data-testid="auth-brand"
          className="mb-7 max-w-xl space-y-2.5 text-center"
        >
          <h1 className="text-2xl sm:text-[30px] font-semibold leading-[1.22] tracking-tight text-foreground">
            Lớp học tập trung cho giảng dạy và kiểm tra trực tuyến
          </h1>
          <p className="text-sm leading-relaxed text-muted-foreground">
            Quản lý đề cương, phòng học trực tuyến, bài kiểm tra và theo dõi
            tiến độ từng lớp trong một không gian thống nhất
          </p>
        </div>

        <section
          data-testid="auth-card"
          aria-label="Xác thực tài khoản"
          className={cn(
            "w-full max-w-[440px] rounded-2xl border border-border bg-card/95 text-card-foreground p-6 sm:p-8 shadow-[0_12px_32px_rgba(57,120,214,0.08)] backdrop-blur-sm dark:bg-card dark:shadow-[0_12px_32px_rgba(0,0,0,0.3)]",
            cardClassName,
          )}
        >
          {children}
        </section>
      </main>

      {/* Bottom Footer */}
      <footer className="relative z-10 w-full px-4 py-4 sm:px-8 sm:py-5 lg:px-10">
        <div className="flex flex-col items-center justify-between gap-2 text-xs text-muted-foreground sm:flex-row">
          <div className="flex flex-wrap items-center justify-center gap-3 sm:justify-start">
            <span>Lớp học &amp; đề cương</span>
            <span className="h-3 w-px bg-border" aria-hidden="true" />
            <span>Kiểm tra &amp; phân tích học tập</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="font-semibold text-foreground">eduFocus</span>
            <span className="text-border-strong" aria-hidden="true">
              •
            </span>
            <span>© {currentYear}</span>
          </div>
        </div>
      </footer>
    </div>
  )
}
