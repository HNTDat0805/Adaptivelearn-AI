import { Link } from "@tanstack/react-router"
import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  tone?: "default" | "sidebar" | "inverted"
  size?: "default" | "lg"
  className?: string
  asLink?: boolean
  to?: string
  onClick?: () => void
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
      <rect width="36" height="36" rx="9" fill="#172554" />
      <rect
        x="1"
        y="1"
        width="34"
        height="34"
        rx="8"
        stroke="#2563EB"
        strokeOpacity="0.45"
      />
      <path
        d="M9.5 25.5V14.2C9.5 13.1 10.3 12.2 11.4 12.2C14.4 12.2 16.6 13.5 18 15C19.4 13.5 21.6 12.2 24.6 12.2C25.7 12.2 26.5 13.1 26.5 14.2V25.5C24 24 20.5 23.8 18 25.5C15.5 23.8 12 24 9.5 25.5Z"
        stroke="#FFFFFF"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18 15.2V25"
        stroke="#38BDF8"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      <circle cx="18" cy="8.5" r="2.2" fill="#38BDF8" />
    </svg>
  )
}

export function Logo({
  variant = "full",
  tone = "default",
  size = "default",
  className,
  asLink = true,
  to = "/",
  onClick,
}: LogoProps) {
  const isLightText = tone === "inverted"
  const isLarge = size === "lg"
  const primaryWordClass = isLightText ? "text-white" : "text-foreground"
  const secondaryWordClass = isLightText ? "text-brand-sky" : "text-primary"
  const badgeClass = isLightText
    ? "bg-white/12 text-brand-sky border border-white/25"
    : "bg-primary-soft text-primary border border-primary/25"

  const wordmark = (
    <span
      className={cn(
        "font-bold tracking-tight items-center leading-none select-none",
        isLarge ? "text-xl sm:text-[22px]" : "text-[16px] sm:text-[17px]",
        primaryWordClass,
        variant === "responsive" ? "hidden sm:flex" : "flex",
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
      <AdaptiveLogoIcon className={cn(isLarge && "size-10", className)} />
    ) : (
      <div
        className={cn(
          "inline-flex items-center",
          isLarge ? "gap-3" : "gap-2.5",
          className,
        )}
      >
        <AdaptiveLogoIcon className={cn(isLarge && "size-10")} />
        {wordmark}
      </div>
    )

  if (!asLink) {
    return content
  }

  return (
    <Link
      to={to}
      onClick={onClick}
      aria-label={
        variant !== "full" ? "AdaptiveLearn AI - Trang chủ" : undefined
      }
      className="inline-flex items-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-lg transition-opacity hover:opacity-90"
    >
      {content}
    </Link>
  )
}
