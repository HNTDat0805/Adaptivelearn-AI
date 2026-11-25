import { Link } from "@tanstack/react-router"
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  GraduationCap,
  Layers,
  UserPlus,
  Users,
} from "lucide-react"
import type { ReactNode } from "react"

import type { CourseResponse, StudentEnrolledCourseItem } from "@/client"
import type { AvailableClassItem } from "@/client/teacherService"
import {
  MasteryIndicator,
  StatusBadge,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardFooter } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

const COVER_PALETTES = [
  "from-[#172554] via-[#1E3A8A] to-[#2563EB]",
  "from-[#1E3A8A] via-[#2563EB] to-[#0284C7]",
  "from-[#0F172A] via-[#172554] to-[#1D4ED8]",
  "from-[#172554] via-[#1D4ED8] to-[#0EA5E9]",
] as const

function pickCoverPalette(seed: string): string {
  let hash = 0
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0
  }
  return COVER_PALETTES[hash % COVER_PALETTES.length]
}

/**
 * Deterministic geometric EdTech cover banner aligned with the AdaptiveLearn AI
 * Deep Navy / Royal Blue / Sky palette without random stock imagery.
 */
export function CourseCoverBanner({
  seed,
  icon = "book",
  topLeft,
  topRight,
}: {
  seed: string
  icon?: "book" | "layers"
  topLeft?: ReactNode
  topRight?: ReactNode
}) {
  const gradientClass = pickCoverPalette(seed)
  const Icon = icon === "layers" ? Layers : BookOpen

  return (
    <div
      className={cn(
        "relative flex h-28 w-full flex-col justify-between overflow-hidden bg-gradient-to-br p-4 text-white",
        gradientClass,
      )}
    >
      {/* Subtle geometric LMS line pattern */}
      <svg
        aria-hidden="true"
        className="pointer-events-none absolute -right-4 -bottom-6 size-32 text-white/[0.11]"
        viewBox="0 0 120 120"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <circle
          cx="60"
          cy="60"
          r="46"
          stroke="currentColor"
          strokeWidth="1.8"
        />
        <circle
          cx="60"
          cy="60"
          r="28"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeDasharray="4 4"
        />
        <path
          d="M20 60H100M60 20V100"
          stroke="currentColor"
          strokeWidth="1.2"
        />
      </svg>

      <div className="relative z-10 flex items-start justify-between gap-2">
        <div className="min-w-0">{topLeft}</div>
        {topRight && <div className="shrink-0">{topRight}</div>}
      </div>

      <div className="relative z-10 flex items-center justify-between">
        <div className="flex size-8 items-center justify-center rounded-lg bg-white/15 backdrop-blur-xs border border-white/20">
          <Icon className="size-4 text-white" aria-hidden="true" />
        </div>
      </div>
    </div>
  )
}

export function CardGridSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div
      className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3"
      data-testid="courses-grid-skeleton"
    >
      {Array.from({ length: count }).map((_, index) => (
        <Card
          key={index}
          className="gap-0 overflow-hidden border-border/80 py-0 shadow-xs"
        >
          <Skeleton className="h-28 w-full rounded-none" />
          <div className="space-y-3 p-5">
            <Skeleton className="h-5 w-3/4" />
            <Skeleton className="h-3.5 w-full" />
            <Skeleton className="h-3.5 w-2/3" />
            <Skeleton className="mt-4 h-2 w-full rounded-full" />
            <Skeleton className="mt-3 h-9 w-full rounded-md" />
          </div>
        </Card>
      ))}
    </div>
  )
}

export function EnrolledCourseCard({
  course,
}: {
  course: StudentEnrolledCourseItem
}) {
  const progressValue = Math.min(
    100,
    Math.max(0, Math.round(course.progress_percentage ?? 0)),
  )
  const isDone = progressValue === 100

  return (
    <Card
      data-testid={`enrolled-course-card-${course.course_id}`}
      className="group flex h-full flex-col justify-between gap-0 overflow-hidden rounded-2xl border-border/90 bg-card py-0 shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md"
    >
      <div>
        <CourseCoverBanner
          seed={course.course_id}
          icon="book"
          topLeft={
            <span className="inline-flex max-w-full items-center gap-1 rounded-full bg-white/15 px-2.5 py-0.5 text-[11px] font-medium text-white backdrop-blur-xs border border-white/20">
              <Users className="size-3 shrink-0" aria-hidden="true" />
              <span className="truncate">{course.class_name}</span>
            </span>
          }
          topRight={
            <span
              className={cn(
                "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium backdrop-blur-xs",
                isDone
                  ? "bg-emerald-500/25 text-white border border-emerald-300/40"
                  : "bg-white/15 text-white border border-white/20",
              )}
            >
              {isDone && (
                <CheckCircle2 className="size-3 shrink-0" aria-hidden="true" />
              )}
              {isDone ? "Hoàn thành" : "Đang học"}
            </span>
          }
        />

        <CardContent className="space-y-3.5 p-5">
          <div className="space-y-1.5">
            <h3 className="line-clamp-2 text-base font-semibold tracking-tight text-foreground leading-snug group-hover:text-primary transition-colors">
              {course.course_title}
            </h3>
            {course.course_description && (
              <p className="line-clamp-2 text-xs text-muted-foreground leading-relaxed">
                {course.course_description}
              </p>
            )}
          </div>

          {course.teacher_name && (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <GraduationCap
                className="size-3.5 shrink-0 text-primary/80"
                aria-hidden="true"
              />
              <span className="truncate">
                Giảng viên:{" "}
                <span className="font-medium text-foreground">
                  {course.teacher_name}
                </span>
              </span>
            </div>
          )}

          <div className="pt-1">
            <MasteryIndicator
              label="Tiến độ học tập"
              value={progressValue}
              tone={isDone ? "success" : "learning"}
              meta={`${course.completed_lessons}/${course.total_lessons} bài`}
            />
          </div>
        </CardContent>
      </div>

      <CardFooter className="border-t border-border/70 bg-surface-secondary/40 px-5 py-3.5">
        <Link
          to="/courses/$courseId"
          params={{ courseId: course.course_id }}
          className="w-full"
        >
          <Button
            size="sm"
            variant={isDone ? "outline" : "default"}
            className="h-9 w-full justify-center gap-1.5 font-medium"
          >
            <span>Vào học ngay</span>
            <ArrowRight className="size-3.5" aria-hidden="true" />
          </Button>
        </Link>
      </CardFooter>
    </Card>
  )
}

export function OpenClassCard({
  cls,
  isJoining,
  isMutating,
  onJoin,
}: {
  cls: AvailableClassItem
  isJoining: boolean
  isMutating: boolean
  onJoin: (classId: string) => void
}) {
  return (
    <Card
      data-testid={`open-class-card-${cls.id}`}
      className="flex h-full flex-col justify-between gap-0 overflow-hidden rounded-2xl border-border/90 bg-card py-0 shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md"
    >
      <CardContent className="space-y-3.5 p-5">
        <div className="flex items-start justify-between gap-2.5">
          <div className="min-w-0 space-y-1">
            <h3 className="line-clamp-2 text-base font-semibold tracking-tight text-foreground leading-snug">
              {cls.name}
            </h3>
            <p className="flex items-center gap-1.5 text-xs font-medium text-primary">
              <BookOpen className="size-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate">{cls.course_title}</span>
            </p>
          </div>

          {cls.is_enrolled ? (
            <Badge
              variant="outline"
              className="shrink-0 gap-1 border-transparent bg-success-soft text-[11px] font-medium text-foreground"
            >
              <CheckCircle2
                className="size-3 text-success"
                aria-hidden="true"
              />
              Đã tham gia
            </Badge>
          ) : (
            <Badge
              variant="outline"
              className="shrink-0 border-primary/20 bg-primary-soft text-[11px] font-medium text-primary"
            >
              Đang mở
            </Badge>
          )}
        </div>

        {cls.description && (
          <p className="line-clamp-2 text-xs text-muted-foreground leading-relaxed">
            {cls.description}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 pt-0.5 text-xs text-muted-foreground">
          {cls.teacher_name && (
            <span className="inline-flex items-center gap-1.5 truncate">
              <GraduationCap
                className="size-3.5 shrink-0 text-muted-foreground"
                aria-hidden="true"
              />
              <span className="truncate">{cls.teacher_name}</span>
            </span>
          )}
          <span className="inline-flex items-center gap-1.5">
            <Users className="size-3.5 shrink-0" aria-hidden="true" />
            <span>{cls.student_count} học viên</span>
          </span>
        </div>
      </CardContent>

      <CardFooter className="flex items-center justify-between gap-2.5 border-t border-border/70 bg-surface-secondary/40 px-5 py-3.5">
        <Link
          to="/courses/$courseId"
          params={{ courseId: cls.course_id }}
          className="text-xs font-medium text-primary hover:text-primary-hover hover:underline underline-offset-4"
        >
          Xem chi tiết
        </Link>

        {cls.is_enrolled ? (
          <Link to="/courses/$courseId" params={{ courseId: cls.course_id }}>
            <Button size="sm" className="h-9 gap-1.5 font-medium">
              <span>Vào học ngay</span>
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </Button>
          </Link>
        ) : (
          <Button
            size="sm"
            className="h-9 gap-1.5 font-medium"
            disabled={isMutating}
            onClick={() => onJoin(cls.id)}
          >
            <UserPlus className="size-3.5" aria-hidden="true" />
            {isJoining ? "Đang tham gia..." : "Tham gia lớp học"}
          </Button>
        )}
      </CardFooter>
    </Card>
  )
}

export function CatalogCourseCard({
  course,
  isEnrolled,
}: {
  course: CourseResponse
  isEnrolled: boolean
}) {
  return (
    <Card
      data-testid={`catalog-course-card-${course.id}`}
      className="group flex h-full flex-col justify-between gap-0 overflow-hidden rounded-2xl border-border/90 bg-card py-0 shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md"
    >
      <div>
        <CourseCoverBanner
          seed={course.id}
          icon="layers"
          topLeft={<StatusBadge status={course.status} />}
          topRight={
            isEnrolled ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/25 px-2.5 py-0.5 text-[11px] font-medium text-white border border-emerald-300/40 backdrop-blur-xs">
                <CheckCircle2 className="size-3 shrink-0" aria-hidden="true" />
                Đã tham gia
              </span>
            ) : undefined
          }
        />

        <CardContent className="space-y-2.5 p-5">
          <h3 className="line-clamp-2 text-base font-semibold tracking-tight text-foreground leading-snug group-hover:text-primary transition-colors">
            {course.title}
          </h3>
          {course.description && (
            <p className="line-clamp-3 text-xs text-muted-foreground leading-relaxed">
              {course.description}
            </p>
          )}
        </CardContent>
      </div>

      <CardFooter className="border-t border-border/70 bg-surface-secondary/40 px-5 py-3.5">
        <Link
          to="/courses/$courseId"
          params={{ courseId: course.id }}
          className="w-full"
        >
          <Button
            size="sm"
            variant={isEnrolled ? "default" : "outline"}
            className="h-9 w-full justify-center gap-1.5 font-medium"
          >
            <span>{isEnrolled ? "Vào học ngay" : "Xem chi tiết"}</span>
            <ArrowRight className="size-3.5" aria-hidden="true" />
          </Button>
        </Link>
      </CardFooter>
    </Card>
  )
}
