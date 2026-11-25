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
  tagline = "Nền tảng học tập trực tuyến thông minh",
  cardClassName,
}: AuthLayoutProps) {
  return (
    <div
      data-testid="auth-layout"
      className="relative grid min-h-svh w-full grid-rows-[minmax(3.5rem,1fr)_auto_minmax(3.5rem,1fr)] overflow-x-hidden bg-background text-foreground"
    >
      {/* Subtle LMS background canvas with low-opacity educational geometry */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 overflow-hidden select-none"
      >
        <div className="absolute inset-0 bg-[linear-gradient(155deg,#F8FAFC_0%,#F1F6FF_48%,#EAF2FF_100%)] dark:bg-[linear-gradient(155deg,#0B1120_0%,#0E172A_55%,#111E3A_100%)]" />

        {/* Soft ambient depth glows */}
        <div className="hidden sm:block absolute -top-28 -left-24 h-96 w-96 rounded-full bg-brand-blue/[0.07] blur-3xl dark:bg-brand-blue/[0.14]" />
        <div className="hidden sm:block absolute -bottom-28 -right-24 h-[26rem] w-[26rem] rounded-full bg-brand-sky/[0.12] blur-3xl dark:bg-brand-sky/[0.10]" />

        {/* Radial-masked architectural dot grid leaving card area clean */}
        <div
          className="absolute inset-0 opacity-[0.38] dark:opacity-[0.18]"
          style={{
            backgroundImage:
              "radial-gradient(rgba(23, 37, 84, 0.14) 1px, transparent 1px)",
            backgroundSize: "28px 28px",
            maskImage:
              "radial-gradient(ellipse 72% 62% at 50% 48%, transparent 22%, black 88%)",
            WebkitMaskImage:
              "radial-gradient(ellipse 72% 62% at 50% 48%, transparent 22%, black 88%)",
          }}
        />

        {/* Subtle educational SVG motifs (hidden on mobile for clean focus) */}
        <svg
          aria-hidden="true"
          className="hidden md:block absolute top-14 left-8 lg:left-16 size-44 text-brand-navy/[0.06] dark:text-brand-sky/[0.09]"
          viewBox="0 0 180 180"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <path
            d="M28 122V56C28 50.477 32.477 46 38 46C58 46 74 54 90 65C106 54 122 46 142 46C147.523 46 152 50.477 152 56V122C134 112 110 111 90 122C70 111 46 112 28 122Z"
            stroke="currentColor"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M90 65V122"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          />
          <circle cx="90" cy="28" r="7" stroke="currentColor" strokeWidth="2" />
          <path
            d="M48 144C62 152 118 152 132 144"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeDasharray="4 5"
          />
        </svg>

        <svg
          aria-hidden="true"
          className="hidden md:block absolute bottom-16 right-8 lg:right-16 size-48 text-brand-blue/[0.07] dark:text-brand-sky/[0.09]"
          viewBox="0 0 200 200"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <rect
            x="28"
            y="40"
            width="144"
            height="104"
            rx="14"
            stroke="currentColor"
            strokeWidth="2"
          />
          <path
            d="M52 118V94M80 118V76M108 118V86M136 118V64"
            stroke="currentColor"
            strokeWidth="3"
            strokeLinecap="round"
          />
          <circle cx="136" cy="64" r="5" fill="currentColor" />
          <path
            d="M44 162H156"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeDasharray="5 5"
          />
        </svg>

        <svg
          aria-hidden="true"
          className="hidden lg:block absolute top-24 right-20 size-36 text-brand-navy/[0.05] dark:text-brand-sky/[0.08]"
          viewBox="0 0 140 140"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <circle
            cx="70"
            cy="70"
            r="46"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeDasharray="6 6"
          />
          <circle
            cx="70"
            cy="70"
            r="26"
            stroke="currentColor"
            strokeWidth="1.6"
          />
          <path
            d="M70 16V28M70 112V124M16 70H28M112 70H124"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        </svg>

        <svg
          aria-hidden="true"
          className="hidden lg:block absolute bottom-20 left-20 size-36 text-brand-blue/[0.06] dark:text-brand-sky/[0.08]"
          viewBox="0 0 140 140"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <rect
            x="24"
            y="28"
            width="64"
            height="44"
            rx="8"
            stroke="currentColor"
            strokeWidth="1.8"
          />
          <rect
            x="52"
            y="68"
            width="64"
            height="44"
            rx="8"
            stroke="currentColor"
            strokeWidth="1.8"
          />
          <path
            d="M38 45H70M38 56H58M66 85H98M66 96H88"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        </svg>
      </div>

      {/* Top utility row (keeps centered card mathematically balanced) */}
      <header className="relative z-10 flex items-start justify-end px-4 pt-4 sm:px-6 sm:pt-5">
        <Appearance />
      </header>

      {/* Centered branding + auth card */}
      <main className="relative z-10 flex w-full flex-col items-center justify-center px-4 py-4 sm:px-6">
        <div
          data-testid="auth-brand"
          className="mb-6 flex flex-col items-center gap-2 text-center"
        >
          <Logo variant="full" tone="default" size="lg" asLink={true} />
          {tagline && (
            <p className="text-[13px] sm:text-sm font-medium text-muted-foreground">
              {tagline}
            </p>
          )}
        </div>

        <section
          data-testid="auth-card"
          aria-label="Xác thực tài khoản"
          className={cn(
            "w-full max-w-[440px] rounded-[18px] border border-border/90 bg-card text-card-foreground p-6 sm:p-8 shadow-[0_14px_40px_-14px_rgba(23,37,84,0.12),0_2px_10px_-2px_rgba(15,23,42,0.05)] dark:border-border-strong/70 dark:shadow-[0_20px_50px_-12px_rgba(2,6,23,0.65)]",
            cardClassName,
          )}
        >
          {children}
        </section>
      </main>

      {/* Bottom footer anchored without displacing centered card */}
      <div className="relative z-10 self-end">
        <Footer variant="auth" />
      </div>
    </div>
  )
}
