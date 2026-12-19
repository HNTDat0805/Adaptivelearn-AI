import { Link } from "@tanstack/react-router"
import { ArrowRight } from "lucide-react"

import type { StudentEnrolledCourseItem } from "@/client"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardFooter } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

function CourseProgressBar({
  completed,
  total,
  value,
  isDone,
}: {
  completed: number
  total: number
  value: number
  isDone: boolean
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between gap-2 text-xs">
        <span className="text-muted-foreground">Tiến độ học tập</span>
        <div className="flex items-baseline gap-2 tabular-nums">
          <span className="text-[11px] text-muted-foreground">
            {completed}/{total} bài
          </span>
          <span
            className={cn(
              "font-semibold",
              isDone ? "text-success" : "text-foreground",
            )}
          >
            {value}%
          </span>
        </div>
      </div>
      <div
        role="progressbar"
        aria-label="Tiến độ học tập"
        aria-valuenow={value}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1.5 w-full overflow-hidden rounded-full bg-surface-secondary"
      >
        <div
          className={cn(
            "h-full rounded-full transition-all duration-300",
            isDone ? "bg-success" : "bg-brand-navy dark:bg-primary",
          )}
          style={{ width: `${value}%` }}
        />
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
          className="gap-0 overflow-hidden rounded-xl border border-border bg-surface py-0 shadow-none"
        >
          <div className="space-y-4 p-5">
            <div className="flex items-center justify-between gap-2">
              <Skeleton className="h-5 w-20 rounded-md" />
              <Skeleton className="h-4 w-16 rounded-md" />
            </div>
            <div className="space-y-2">
              <Skeleton className="h-5 w-3/4" />
              <Skeleton className="h-3.5 w-full" />
            </div>
            <Skeleton className="h-3.5 w-2/5" />
            <div className="space-y-2 pt-2">
              <div className="flex justify-between">
                <Skeleton className="h-3 w-24" />
                <Skeleton className="h-3 w-16" />
              </div>
              <Skeleton className="h-1.5 w-full rounded-full" />
            </div>
          </div>
          <div className="border-t border-border/60 px-5 py-3.5">
            <Skeleton className="h-9 w-full rounded-md" />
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
      className={cn(
        "group flex h-full flex-col justify-between gap-0 overflow-hidden rounded-xl border border-border border-t-2 bg-surface py-0 shadow-none transition-colors duration-150 hover:border-border-strong",
        isDone
          ? "border-t-success"
          : "border-t-brand-navy/85 dark:border-t-primary/70",
      )}
    >
      <CardContent className="flex flex-1 flex-col justify-between gap-5 p-5">
        <div className="space-y-3.5">
          {/* Top metadata rail */}
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center rounded-md border border-border/80 bg-surface-secondary px-2 py-0.5 font-mono text-[11px] font-medium text-muted-foreground">
              Lớp học
            </span>

            <span className="inline-flex shrink-0 items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
              <span
                aria-hidden="true"
                className={cn(
                  "size-1.5 rounded-full",
                  isDone ? "bg-success" : "bg-primary",
                )}
              />
              {isDone ? "Hoàn thành" : "Đang học"}
            </span>
          </div>

          {/* Class title & summary */}
          <div className="space-y-1.5">
            <h3 className="line-clamp-2 text-[17px] font-semibold tracking-tight text-foreground leading-snug transition-colors group-hover:text-primary">
              {course.class_name}
            </h3>
            {course.course_description && (
              <p className="line-clamp-2 text-xs text-muted-foreground leading-relaxed">
                {course.course_description}
              </p>
            )}
          </div>

          {/* Instructor metadata */}
          {course.teacher_name && (
            <p className="truncate text-xs text-muted-foreground">
              Giảng viên:{" "}
              <span className="font-medium text-foreground">
                {course.teacher_name}
              </span>
            </p>
          )}
        </div>

        {/* Minimal progress bar */}
        <CourseProgressBar
          completed={course.completed_lessons}
          total={course.total_lessons}
          value={progressValue}
          isDone={isDone}
        />
      </CardContent>

      <CardFooter className="border-t border-border/60 px-5 py-3.5">
        <Link
          to="/courses/$courseId"
          params={{ courseId: course.course_id }}
          className="w-full"
        >
          <Button
            size="sm"
            variant="outline"
            className="h-9 w-full justify-between px-3.5 text-xs font-medium bg-surface text-foreground border-border transition-colors hover:border-primary/50 hover:bg-primary-soft/50 hover:text-primary cursor-pointer"
          >
            <span>Vào học ngay</span>
            <ArrowRight
              className="size-3.5 transition-transform duration-150 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </Button>
        </Link>
      </CardFooter>
    </Card>
  )
}
