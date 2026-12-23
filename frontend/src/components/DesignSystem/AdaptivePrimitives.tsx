import type { LucideIcon } from "lucide-react"
import { AlertTriangle, ArrowLeft, Eye, RefreshCw, Search } from "lucide-react"
import type React from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

/* ========================================================================= */
/* 1. PAGE HEADER                                                            */
/* ========================================================================= */

export function PageHeader({
  title,
  description,
  meta,
  actions,
  badge,
  hideBorder = false,
}: {
  title: string
  description?: string
  meta?: string
  actions?: React.ReactNode
  badge?: React.ReactNode
  hideBorder?: boolean
}) {
  return (
    <header
      className={cn(
        "flex flex-col gap-3.5 sm:flex-row sm:items-end sm:justify-between",
        !hideBorder && "border-b border-border/75 pb-5",
      )}
    >
      <div className="space-y-1 min-w-0">
        <div className="flex items-center gap-2.5 flex-wrap">
          <h1 className="text-2xl sm:text-[28px] font-semibold tracking-tight text-foreground leading-tight">
            {title}
          </h1>
          {badge}
          {meta && (
            <span className="text-xs font-mono text-muted-foreground bg-muted px-2 py-0.5 rounded-md border border-border/60">
              {meta}
            </span>
          )}
        </div>
        {description && (
          <p className="text-sm text-muted-foreground max-w-2xl leading-relaxed">
            {description}
          </p>
        )}
      </div>
      {actions && (
        <div className="flex items-center gap-2 shrink-0 flex-wrap">
          {actions}
        </div>
      )}
    </header>
  )
}

export function SectionHeader({
  title,
  description,
  action,
  className,
}: {
  title: string
  description?: string
  action?: React.ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-center justify-between gap-2",
        className,
      )}
    >
      <div className="min-w-0">
        <h2 className="text-base sm:text-lg font-semibold tracking-tight text-foreground">
          {title}
        </h2>
        {description && (
          <p className="text-xs text-muted-foreground mt-0.5">{description}</p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

/* ========================================================================= */
/* 2. AI SIGNATURE BADGE & INSIGHT CARD                                      */
/* ========================================================================= */

export function AiBadge({
  label = "Hỗ trợ quan sát AI",
  className,
}: {
  label?: string
  className?: string
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary",
        className,
      )}
    >
      <Eye className="size-3 text-primary shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  )
}

export function AiInsightCard({
  title,
  subtitle,
  badgeLabel = "Quan sát",
  icon: Icon = Eye,
  headerAction,
  children,
  className,
}: {
  title: string
  subtitle?: string
  badgeLabel?: string
  icon?: LucideIcon
  headerAction?: React.ReactNode
  children: React.ReactNode
  className?: string
}) {
  return (
    <Card
      className={cn(
        "shadow-none border-border/90 bg-surface overflow-hidden py-0 gap-0",
        className,
      )}
    >
      <CardHeader className="bg-surface-secondary/70 border-b border-border/75 px-5 py-3.5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div className="flex items-start gap-2.5">
            <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-surface text-primary border border-border">
              <Icon className="size-4" aria-hidden="true" />
            </div>
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 flex-wrap">
                <CardTitle className="text-sm sm:text-base font-semibold text-foreground">
                  {title}
                </CardTitle>
                <AiBadge label={badgeLabel} />
              </div>
              {subtitle && (
                <CardDescription className="text-xs text-muted-foreground">
                  {subtitle}
                </CardDescription>
              )}
            </div>
          </div>
          {headerAction && <div className="shrink-0">{headerAction}</div>}
        </div>
      </CardHeader>
      <CardContent className="p-5">{children}</CardContent>
    </Card>
  )
}

/* ========================================================================= */
/* 3. KPI METRIC CARD                                                        */
/* ========================================================================= */

export function KpiMetricCard({
  label,
  value,
  subtext,
  tone = "default",
  isLoading,
  className,
}: {
  label: string
  value: string | number
  subtext: string
  /** Kept for call-site compatibility; stat tiles are intentionally icon-free. */
  icon?: LucideIcon
  tone?: "default" | "ai" | "learning" | "success"
  isLoading?: boolean
  className?: string
}) {
  const valueToneClass =
    tone === "success"
      ? "text-success"
      : tone === "learning"
        ? "text-primary"
        : tone === "ai"
          ? "text-brand-amber"
          : "text-foreground"

  return (
    <Card
      className={cn(
        "gap-1.5 py-4 shadow-none bg-card border-border/90 hover:border-border-strong transition-colors duration-150",
        className,
      )}
    >
      <CardContent className="px-5">
        <span className="block text-xs font-medium text-muted-foreground truncate">
          {label}
        </span>
        <div className="mt-2">
          {isLoading ? (
            <Skeleton className="h-8 w-20" />
          ) : (
            <div
              className={cn(
                "text-2xl sm:text-[26px] font-semibold tracking-tight tabular-nums",
                valueToneClass,
              )}
            >
              {value}
            </div>
          )}
          <p className="mt-1 text-xs text-muted-foreground truncate">
            {subtext}
          </p>
        </div>
      </CardContent>
    </Card>
  )
}

/* ========================================================================= */
/* 4. LEARNING PROGRESS & MASTERY INDICATOR                                  */
/* ========================================================================= */

export function MasteryIndicator({
  label,
  value,
  tone = "learning",
  meta,
  className,
}: {
  label: string
  value: number
  tone?: "learning" | "ai" | "success"
  meta?: string
  className?: string
}) {
  const clamped = Math.min(100, Math.max(0, Math.round(value || 0)))
  const barToneClass = {
    learning: "bg-primary",
    ai: "bg-primary",
    success: "bg-success",
  }[tone]

  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-medium text-foreground truncate">{label}</span>
        <div className="flex items-center gap-2 shrink-0">
          {meta && (
            <span className="text-[11px] text-muted-foreground">{meta}</span>
          )}
          <span className="font-mono font-semibold text-foreground tabular-nums">
            {clamped}%
          </span>
        </div>
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={clamped}
        className="h-2 w-full overflow-hidden rounded-full bg-muted"
      >
        <div
          className={cn(
            "h-full rounded-full transition-[width] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)]",
            barToneClass,
          )}
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  )
}

/* ========================================================================= */
/* 5. SEMANTIC STATUS BADGE                                                  */
/* ========================================================================= */

const STATUS_LABELS: Record<string, string> = {
  HEALTHY: "ỔN ĐỊNH",
  READY: "SẴN SÀNG",
  OK: "ỔN ĐỊNH",
  PUBLISHED: "ĐÃ XUẤT BẢN",
  ACTIVE: "HOẠT ĐỘNG",
  MASTERED: "THÀNH THẠO",
  ON_TRACK: "ĐÚNG TIẾN ĐỘ",
  PASSED: "ĐẠT",
  COMPLETED: "HOÀN THÀNH",
  LEARNING: "ĐANG HỌC",
  NORMAL: "ỔN ĐỊNH",
  NORMAL_OBSERVATION: "QUAN SÁT BÌNH THƯỜNG",
  ADVANCING: "TIẾN BỘ TỐT",
  PROFICIENT: "THÀNH THẠO",
  PROFFICIENT: "THÀNH THẠO",
  "OBSERVATIONAL ONLY": "CHỈ QUAN SÁT",
  OBSERVATIONAL_ONLY: "CHỈ QUAN SÁT",
  STUDENT: "HỌC VIÊN",
  TEACHER: "GIẢNG VIÊN",
  ADMIN: "QUẢN TRỊ VIÊN",
  STANDARD: "TIÊU CHUẨN",
  DEGRADED: "SUY GIẢM",
  DRAFT: "BẢN NHÁP",
  PENDING: "ĐANG CHỜ",
  BEGINNER: "MỚI BẮT ĐẦU",
  IDLE: "TẠM NGHỈ",
  SLOWER: "CHẬM LẠI",
  REVIEW_SUGGESTED: "CẦN GIÁO VIÊN XEM XÉT",
  OBSERVATION_REQUIRES_ATTENTION: "CẦN XEM XÉT",
  ARCHIVED: "LƯU TRỮ",
  UNAVAILABLE: "KHÔNG KHẢ DỤNG",
  UNHEALTHY: "BẤT ỔN",
  ERROR: "LỖI",
  DEACTIVATED: "VÔ HIỆU HÓA",
  NEEDS_SUPPORT: "CẦN HỖ TRỢ",
  CRITICAL: "NGHIÊM TRỌNG",
  INACTIVE: "NGƯNG HOẠT ĐỘNG",
  IN_PROGRESS: "ĐANG THỰC HIỆN",
  COMPETENT: "ĐẠT CHUẨN",
  FASTER: "TĂNG TỐC",
  UNKNOWN: "KHÔNG RÕ",
}

function toSentenceCase(value: string): string {
  const lowered = value.toLocaleLowerCase("vi-VN")
  return lowered.charAt(0).toLocaleUpperCase("vi-VN") + lowered.slice(1)
}

export function StatusBadge({
  status,
  className,
}: {
  status: string | undefined | null
  className?: string
}) {
  const normalized = (status || "UNKNOWN").toUpperCase()
  const displayLabel = toSentenceCase(STATUS_LABELS[normalized] ?? normalized)

  if (
    [
      "HEALTHY",
      "READY",
      "OK",
      "PUBLISHED",
      "ACTIVE",
      "MASTERED",
      "ON_TRACK",
      "PASSED",
      "COMPLETED",
      "LEARNING",
      "NORMAL",
      "NORMAL_OBSERVATION",
    ].includes(normalized)
  ) {
    return (
      <Badge
        variant="outline"
        className={cn(
          "border-transparent text-[11px] font-medium gap-1.5 text-foreground bg-success-soft before:content-[''] before:size-1.5 before:rounded-full before:bg-success",
          className,
        )}
      >
        {displayLabel}
      </Badge>
    )
  }

  if (
    [
      "ADVANCING",
      "PROFFICIENT",
      "PROFICIENT",
      "OBSERVATIONAL ONLY",
      "OBSERVATIONAL_ONLY",
    ].includes(normalized)
  ) {
    return (
      <Badge
        variant="outline"
        className={cn(
          "border-transparent text-[11px] font-medium gap-1.5 text-foreground bg-primary-soft before:content-[''] before:size-1.5 before:rounded-full before:bg-primary",
          className,
        )}
      >
        {displayLabel}
      </Badge>
    )
  }

  if (
    [
      "DEGRADED",
      "DRAFT",
      "PENDING",
      "BEGINNER",
      "IDLE",
      "SLOWER",
      "REVIEW_SUGGESTED",
      "OBSERVATION_REQUIRES_ATTENTION",
    ].includes(normalized)
  ) {
    return (
      <Badge
        variant="outline"
        className={cn(
          "border-transparent text-[11px] font-medium gap-1.5 text-foreground bg-warning-soft before:content-[''] before:size-1.5 before:rounded-full before:bg-warning",
          className,
        )}
      >
        {displayLabel}
      </Badge>
    )
  }

  if (
    [
      "UNAVAILABLE",
      "UNHEALTHY",
      "ERROR",
      "DEACTIVATED",
      "NEEDS_SUPPORT",
      "CRITICAL",
      "INACTIVE",
    ].includes(normalized)
  ) {
    return (
      <Badge
        variant="outline"
        className={cn(
          "border-transparent text-[11px] font-medium gap-1.5 text-foreground bg-danger-soft before:content-[''] before:size-1.5 before:rounded-full before:bg-danger",
          className,
        )}
      >
        {displayLabel}
      </Badge>
    )
  }

  if (["IN_PROGRESS", "COMPETENT", "FASTER"].includes(normalized)) {
    return (
      <Badge
        variant="outline"
        className={cn(
          "border-transparent text-[11px] font-medium gap-1.5 text-foreground bg-info-soft before:content-[''] before:size-1.5 before:rounded-full before:bg-info",
          className,
        )}
      >
        {displayLabel}
      </Badge>
    )
  }

  return (
    <Badge
      variant="outline"
      className={cn(
        "border-transparent text-[11px] font-medium gap-1.5 text-foreground bg-surface-secondary before:content-[''] before:size-1.5 before:rounded-full before:bg-subtle",
        className,
      )}
    >
      {displayLabel}
    </Badge>
  )
}

/* ========================================================================= */
/* 6. FILTER TOOLBAR                                                         */
/* ========================================================================= */

export function FilterToolbar({
  searchValue,
  onSearchChange,
  searchPlaceholder = "Tìm kiếm...",
  searchAriaLabel = "Tìm kiếm",
  filters,
  summaryText,
}: {
  searchValue: string
  onSearchChange: (val: string) => void
  searchPlaceholder?: string
  searchAriaLabel?: string
  filters?: React.ReactNode
  summaryText?: string
}) {
  return (
    <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 flex-wrap min-w-0">
      <div className="flex flex-1 flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center gap-3 min-w-0">
        <div className="relative flex-1 min-w-[200px] sm:max-w-sm">
          <Search
            className="absolute left-2.5 top-2.5 size-4 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            placeholder={searchPlaceholder}
            value={searchValue}
            onChange={(e) => onSearchChange(e.target.value)}
            className="pl-8 text-xs h-9 bg-surface"
            aria-label={searchAriaLabel}
          />
        </div>
        {filters}
      </div>
      {summaryText && (
        <div className="text-xs text-muted-foreground font-mono shrink-0">
          {summaryText}
        </div>
      )}
    </div>
  )
}

/* ========================================================================= */
/* 7. LOADING, EMPTY & ERROR STATES                                          */
/* ========================================================================= */

export function LoadingSkeletonState({
  rows = 3,
  testId,
}: {
  rows?: number
  testId?: string
}) {
  return (
    <div className="p-6 space-y-3" data-testid={testId}>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-10 w-full rounded-md" />
      ))}
    </div>
  )
}

export function EmptyStateCard({
  icon: Icon,
  title,
  description,
  action,
  testId,
}: {
  icon: LucideIcon
  title: string
  description: string
  action?: React.ReactNode
  testId?: string
}) {
  return (
    <div
      className="flex flex-col items-center justify-center p-10 text-center space-y-3"
      data-testid={testId}
    >
      <div className="flex size-11 items-center justify-center rounded-full bg-muted text-muted-foreground">
        <Icon className="size-5" aria-hidden="true" />
      </div>
      <div className="space-y-1">
        <h3 className="text-sm font-semibold text-foreground">{title}</h3>
        <p className="text-xs text-muted-foreground max-w-sm mx-auto leading-relaxed">
          {description}
        </p>
      </div>
      {action && <div className="pt-1">{action}</div>}
    </div>
  )
}

export const BACK_NAV_CLASSNAME =
  "inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-sm cursor-pointer"

export function BackNavButton({
  label,
  onClick,
  className,
  testId,
}: {
  label: string
  onClick: () => void
  className?: string
  testId?: string
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      data-testid={testId}
      className={cn(BACK_NAV_CLASSNAME, className)}
    >
      <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
      {label}
    </button>
  )
}

export function ErrorStateCard({
  title,
  message,
  onRetry,
  retryLabel = "Thử lại",
  testId,
}: {
  title: string
  message: string
  onRetry?: () => void
  retryLabel?: string
  testId?: string
}) {
  return (
    <div
      className="flex flex-col items-center justify-center p-10 text-center space-y-3"
      data-testid={testId}
    >
      <div className="flex size-11 items-center justify-center rounded-full bg-danger/12 text-danger">
        <AlertTriangle className="size-5" aria-hidden="true" />
      </div>
      <div className="space-y-1">
        <h3 className="text-sm font-semibold text-foreground">{title}</h3>
        <p className="text-xs text-muted-foreground max-w-md mx-auto leading-relaxed">
          {message}
        </p>
      </div>
      {onRetry && (
        <Button
          variant="outline"
          size="sm"
          onClick={onRetry}
          className="gap-1.5 text-xs"
        >
          <RefreshCw className="size-3.5" aria-hidden="true" />
          {retryLabel}
        </Button>
      )}
    </div>
  )
}
