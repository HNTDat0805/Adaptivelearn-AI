import { Link } from "@tanstack/react-router"
import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  tone?: "default" | "sidebar" | "inverted"
  className?: string
  asLink?: boolean
}

export function AdaptiveLogoIcon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn("size-8 shrink-0", className)}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="al-brand-bg" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#176B68" />
          <stop offset="100%" stopColor="#102F36" />
        </linearGradient>
        <linearGradient id="al-brand-spark" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#53B8A5" />
          <stop offset="100%" stopColor="#E8B86D" />
        </linearGradient>
      </defs>
      {/* Clean geometric squircle */}
      <rect
        x="1"
        y="1"
        width="34"
        height="34"
        rx="9"
        fill="url(#al-brand-bg)"
      />
      <rect
        x="1.5"
        y="1.5"
        width="33"
        height="33"
        rx="8.5"
        stroke="#53B8A5"
        strokeOpacity="0.35"
      />
      {/* Open Book / Adaptive Knowledge Pathway */}
      <path
        d="M9.5 25V14.2C9.5 13.1 10.3 12.2 11.4 12.2C14.4 12.2 16.6 13.6 18 15.1C19.4 13.6 21.6 12.2 24.6 12.2C25.7 12.2 26.5 13.1 26.5 14.2V25C24 23.5 20.5 23.3 18 25C15.5 23.3 12 23.5 9.5 25Z"
        stroke="#F4F5F0"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18 15.5V24.5"
        stroke="#53B8A5"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      {/* Refined AI Intelligence Spark Node */}
      <path
        d="M18 5.2L18.9 7.6L21.3 8.5L18.9 9.4L18 11.8L17.1 9.4L14.7 8.5L17.1 7.6L18 5.2Z"
        fill="url(#al-brand-spark)"
      />
    </svg>
  )
}

export function Logo({
  variant = "full",
  tone = "default",
  className,
  asLink = true,
}: LogoProps) {
  const isLightText = tone === "sidebar" || tone === "inverted"
  const primaryWordClass = isLightText
    ? "text-sidebar-foreground"
    : "text-foreground"
  const secondaryWordClass = isLightText ? "text-brand-mint" : "text-primary"
  const badgeClass = isLightText
    ? "bg-brand-mint/20 text-brand-mint border border-brand-mint/35"
    : "bg-ai-soft text-ai-accent border border-ai-accent/25"

  const wordmark = (
    <span
      className={cn(
        "font-bold tracking-tight text-[17px] flex items-center leading-none select-none",
        primaryWordClass,
        variant === "responsive" && "group-data-[collapsible=icon]:hidden",
      )}
    >
      <span>Adaptive</span>
      <span className={secondaryWordClass}>Learn</span>
      <span
        className={cn(
          "ml-1.5 inline-flex items-center rounded px-1.5 py-0.5 text-[10px] font-mono font-semibold uppercase tracking-wider",
          badgeClass,
        )}
      >
        AI
      </span>
    </span>
  )

  const content =
    variant === "icon" ? (
      <AdaptiveLogoIcon className={className} />
    ) : (
      <div className={cn("inline-flex items-center gap-2.5", className)}>
        <AdaptiveLogoIcon />
        {wordmark}
      </div>
    )

  if (!asLink) {
    return content
  }

  return (
    <Link
      to="/"
      className="inline-flex items-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-lg transition-opacity hover:opacity-90"
    >
      {content}
    </Link>
  )
}
