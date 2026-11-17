import { Link } from "@tanstack/react-router"
import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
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
        <linearGradient id="al-logo-bg" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#0D9488" />
          <stop offset="60%" stopColor="#0F766E" />
          <stop offset="100%" stopColor="#047857" />
        </linearGradient>
        <linearGradient id="al-logo-spark" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#FBBF24" />
          <stop offset="100%" stopColor="#D97706" />
        </linearGradient>
      </defs>
      {/* Rounded Squircle Background */}
      <rect x="1" y="1" width="34" height="34" rx="9" fill="url(#al-logo-bg)" />
      <rect
        x="1.5"
        y="1.5"
        width="33"
        height="33"
        rx="8.5"
        stroke="white"
        strokeOpacity="0.2"
      />
      {/* Stylized Learning Pathway / Open Book */}
      <path
        d="M9 25V13.8C9 12.8 9.8 12 10.8 12C14.2 12 16.5 13.5 18 15C19.5 13.5 21.8 12 25.2 12C26.2 12 27 12.8 27 13.8V25C24.4 23.4 20.6 23.2 18 25C15.4 23.2 11.6 23.4 9 25Z"
        stroke="white"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18 15.5V24.5"
        stroke="white"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      {/* AI Spark Star */}
      <circle cx="18" cy="8.5" r="2.2" fill="url(#al-logo-spark)" />
      <path
        d="M18 5V6.2M18 10.8V12M14.5 8.5H15.7M20.3 8.5H21.5"
        stroke="url(#al-logo-spark)"
        strokeWidth="1.2"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  let content: React.ReactNode

  if (variant === "icon") {
    content = <AdaptiveLogoIcon className={className} />
  } else if (variant === "responsive") {
    content = (
      <div className={cn("inline-flex items-center gap-2.5", className)}>
        <AdaptiveLogoIcon />
        <span className="font-extrabold tracking-tight text-lg text-foreground flex items-center leading-none group-data-[collapsible=icon]:hidden select-none">
          Adaptive<span className="text-teal-600 dark:text-teal-400">Learn</span>
          <span className="ml-1.5 inline-flex items-center rounded-md bg-gradient-to-r from-teal-600 to-emerald-600 px-1.5 py-0.5 text-[10px] font-bold text-white uppercase tracking-wider shadow-xs">
            AI
          </span>
        </span>
      </div>
    )
  } else {
    // variant === "full"
    content = (
      <div className={cn("inline-flex items-center gap-2.5", className)}>
        <AdaptiveLogoIcon />
        <span className="font-extrabold tracking-tight text-lg text-foreground flex items-center leading-none select-none">
          Adaptive<span className="text-teal-600 dark:text-teal-400">Learn</span>
          <span className="ml-1.5 inline-flex items-center rounded-md bg-gradient-to-r from-teal-600 to-emerald-600 px-1.5 py-0.5 text-[10px] font-bold text-white uppercase tracking-wider shadow-xs">
            AI
          </span>
        </span>
      </div>
    )
  }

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
