import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { cn } from "@/lib/utils"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
  tagline?: string
  cardClassName?: string
}

export function AuthLayout({
  children,
  tagline = "Nền tảng học tập trực tuyến và lớp học tập trung",
  cardClassName,
}: AuthLayoutProps) {
  return (
    <div
      data-testid="auth-layout"
      className="min-h-svh w-full bg-background text-foreground lg:grid lg:grid-cols-[minmax(0,1.08fr)_minmax(440px,0.92fr)]"
    >
      {/* Left editorial column (desktop only) */}
      <aside
        aria-label="Giới thiệu eduFocus"
        className="hidden lg:flex flex-col justify-between border-r border-border bg-surface-secondary/70 p-10 xl:p-14"
      >
        <div>
          <Logo variant="full" tone="default" size="lg" asLink={true} />
        </div>

        <div className="my-auto max-w-lg space-y-8 py-8">
          <div className="space-y-3">
            <h2 className="text-[32px] font-semibold leading-[1.18] tracking-tight text-foreground">
              Lớp học tập trung cho giảng dạy và kiểm tra trực tuyến
            </h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Quản lý đề cương, phòng học trực tuyến, bài kiểm tra và theo dõi
              tiến độ từng lớp trong một không gian thống nhất
            </p>
          </div>

          {/* Quiet monochrome workspace preview card */}
          <div
            aria-hidden="true"
            className="rounded-2xl border border-border bg-card p-5 space-y-0 divide-y divide-border"
          >
            <div className="flex items-center justify-between gap-4 pb-3.5">
              <div className="flex items-center gap-2.5 min-w-0">
                <span className="size-1.5 shrink-0 rounded-full bg-brand-amber" />
                <span className="truncate text-sm font-medium text-foreground">
                  Phòng học trực tuyến
                </span>
              </div>
              <span className="shrink-0 font-mono text-xs text-muted-foreground">
                Trực tiếp
              </span>
            </div>

            <div className="flex items-center justify-between gap-4 py-3.5">
              <span className="truncate text-sm font-medium text-foreground">
                Bài kiểm tra &amp; giám sát
              </span>
              <span className="shrink-0 font-mono text-xs text-muted-foreground tabular-nums">
                45 phút · 32 học viên
              </span>
            </div>

            <div className="pt-3.5 space-y-2">
              <div className="flex items-center justify-between gap-4">
                <span className="truncate text-sm font-medium text-foreground">
                  Tiến độ giáo trình
                </span>
                <span className="shrink-0 font-mono text-xs font-medium text-foreground tabular-nums">
                  78%
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                <div className="h-full w-[78%] rounded-full bg-primary" />
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-4 text-xs text-muted-foreground">
          <span>Lớp học &amp; đề cương</span>
          <span className="h-3 w-px bg-border" aria-hidden="true" />
          <span>Kiểm tra &amp; phân tích học tập</span>
        </div>
      </aside>

      {/* Right form column */}
      <div className="flex min-h-svh flex-col justify-between bg-background px-4 py-5 sm:px-8 lg:px-12">
        <header className="flex items-center justify-between lg:justify-end">
          <div className="lg:hidden">
            <Logo variant="full" tone="default" size="default" asLink={true} />
          </div>
          <Appearance />
        </header>

        <main className="mx-auto flex w-full max-w-[440px] flex-1 flex-col justify-center py-6">
          <div data-testid="auth-brand" className="mb-5 space-y-1 text-left">
            <p className="text-xs font-medium text-muted-foreground">
              {tagline}
            </p>
          </div>

          <section
            data-testid="auth-card"
            aria-label="Xác thực tài khoản"
            className={cn(
              "w-full rounded-2xl border border-border bg-card text-card-foreground p-6 sm:p-8 shadow-[0_8px_24px_rgba(0,0,0,0.05)] dark:shadow-none",
              cardClassName,
            )}
          >
            {children}
          </section>
        </main>

        <div className="self-stretch">
          <Footer variant="auth" />
        </div>
      </div>
    </div>
  )
}
