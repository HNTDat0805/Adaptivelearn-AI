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
      <rect width="36" height="36" rx="9" fill="#004352" />
      <rect
        x="1"
        y="1"
        width="34"
        height="34"
        rx="8"
        stroke="#0F5C6E"
        strokeOpacity="0.85"
      />
      <path
        d="M9.5 24.5V14.2C9.5 13.1 10.3 12.2 11.4 12.2C14.2 12.2 16.5 13.4 18 15C19.5 13.4 21.8 12.2 24.6 12.2C25.7 12.2 26.5 13.1 26.5 14.2V24.5C24 23.1 20.5 23 18 24.6C15.5 23 12 23.1 9.5 24.5Z"
        stroke="#FFFFFF"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18 15V24.2"
        stroke="#90D0E5"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      <path
        d="M12.5 9.2C14.8 7.5 21.2 7.5 23.5 9.2"
        stroke="#90D0E5"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeOpacity="0.85"
      />
      <circle cx="18" cy="10.2" r="2.2" fill="#FAB981" />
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

  const wordmark = (
    <span
      className={cn(
        "font-bold tracking-tight items-center leading-none select-none",
        isLarge ? "text-[24px] sm:text-[26px]" : "text-[18px] sm:text-[19px]",
        primaryWordClass,
        variant === "responsive" ? "hidden sm:flex" : "flex",
      )}
    >
      <span>edu</span>
      <span className={secondaryWordClass}>Focus</span>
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
      aria-label={variant !== "full" ? "eduFocus - Trang chủ" : undefined}
      className="inline-flex items-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-lg transition-opacity hover:opacity-90"
    >
      {content}
    </Link>
  )
}
