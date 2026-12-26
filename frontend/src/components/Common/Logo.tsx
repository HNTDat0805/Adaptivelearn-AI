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
      <rect
        width="36"
        height="36"
        rx="9"
        className="fill-[#3978D6] dark:fill-[#263C59]"
        stroke="currentColor"
        strokeOpacity="0.14"
        strokeWidth="1"
      />
      <path
        d="M9.5 24.5V14.2C9.5 13.1 10.3 12.2 11.4 12.2C14.2 12.2 16.5 13.4 18 15C19.5 13.4 21.8 12.2 24.6 12.2C25.7 12.2 26.5 13.1 26.5 14.2V24.5C24 23.1 20.5 23 18 24.6C15.5 23 12 23.1 9.5 24.5Z"
        stroke="#FFFFFF"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18 15V24.2"
        stroke="#FFFFFF"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeOpacity="0.85"
      />
      <circle cx="18" cy="9.6" r="2.1" fill="#38BDF8" />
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
  const isLightText = tone === "inverted" || tone === "sidebar"
  const isLarge = size === "lg"
  const primaryWordClass = isLightText ? "text-white" : "text-foreground"
  const secondaryWordClass = isLightText ? "text-brand-sky" : "text-brand-amber"

  const wordmark = (
    <span
      className={cn(
        "font-semibold tracking-tight items-center leading-none select-none",
        isLarge ? "text-[24px] sm:text-[26px]" : "text-[18px]",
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
      className="inline-flex items-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-lg transition-opacity duration-150 hover:opacity-90"
    >
      {content}
    </Link>
  )
}
