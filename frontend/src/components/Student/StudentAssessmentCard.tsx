import { Link } from "@tanstack/react-router"
import {
  Award,
  Camera,
  CheckCircle2,
  Clock,
  ExternalLink,
  PlayCircle,
  RotateCcw,
  ShieldAlert,
} from "lucide-react"

import type {
  StudentAssessmentHistoryItem,
  StudentAssessmentResponse,
  StudentEnrolledCourseItem,
} from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { cn } from "@/lib/utils"

export function getAssessmentTypeLabel(type: string): string {
  switch (type.toUpperCase()) {
    case "EXAM":
      return "Kỳ thi"
    case "QUIZ":
      return "Trắc nghiệm"
    case "ASSIGNMENT":
      return "Bài tập"
    default:
      return type
  }
}

export function filterAssessmentsForEnrolledCourses<
  T extends Pick<StudentAssessmentResponse, "course_id" | "class_id">,
>(assessments: T[], enrolledCourses: StudentEnrolledCourseItem[]): T[] {
  if (enrolledCourses.length === 0) return []
  const enrolledByCourse = new Map<string, Set<string>>()
  for (const item of enrolledCourses) {
    const classSet = enrolledByCourse.get(item.course_id) ?? new Set<string>()
    if (item.class_id) {
      classSet.add(item.class_id)
    }
    enrolledByCourse.set(item.course_id, classSet)
  }

  return assessments.filter((assessment) => {
    const classSet = enrolledByCourse.get(assessment.course_id)
    if (!classSet) return false
    if (!assessment.class_id) return true
    return classSet.has(assessment.class_id)
  })
}

export function indexAttemptsByAssessmentId(
  attempts: StudentAssessmentHistoryItem[],
): Map<
  string,
  {
    usedAttempts: number
    inProgressAttempt?: StudentAssessmentHistoryItem
    latestAttempt?: StudentAssessmentHistoryItem
  }
> {
  const byAssessment = new Map<
    string,
    {
      usedAttempts: number
      inProgressAttempt?: StudentAssessmentHistoryItem
      latestAttempt?: StudentAssessmentHistoryItem
    }
  >()

  for (const attempt of attempts) {
    const existing = byAssessment.get(attempt.assessment_id) ?? {
      usedAttempts: 0,
    }
    existing.usedAttempts += 1
    if (attempt.status === "IN_PROGRESS" && !existing.inProgressAttempt) {
      existing.inProgressAttempt = attempt
    }
    if (!existing.latestAttempt) {
      existing.latestAttempt = attempt
    }
    byAssessment.set(attempt.assessment_id, existing)
  }

  return byAssessment
}

export function StudentAssessmentCard({
  assessment,
  courseTitle,
  cohortName,
  latestAttempt,
  inProgressAttempt,
  usedAttempts = 0,
  compact = false,
  className,
}: {
  assessment: StudentAssessmentResponse
  courseTitle?: string
  cohortName?: string
  latestAttempt?: StudentAssessmentHistoryItem
  inProgressAttempt?: StudentAssessmentHistoryItem
  usedAttempts?: number
  compact?: boolean
  className?: string
}) {
  const maxAttempts = assessment.max_attempts ?? 1
  const canStartNew = usedAttempts < maxAttempts
  const requiresCamera = Boolean(
    assessment.require_camera || assessment.assessment_type === "EXAM",
  )
  const preventsTabSwitch = Boolean(
    assessment.prevent_tab_switch || assessment.assessment_type === "EXAM",
  )
  const typeLabel = getAssessmentTypeLabel(assessment.assessment_type)

  return (
    <Card
      data-testid={`student-assessment-card-${assessment.id}`}
      className={cn(
        "p-4 flex flex-col justify-between gap-3.5 transition-colors hover:border-primary/40",
        inProgressAttempt && "border-warning/40 bg-warning-soft/20",
        className,
      )}
    >
      <div className="space-y-2.5 min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge
              variant="outline"
              className={cn(
                "text-[11px] font-semibold",
                assessment.assessment_type === "EXAM"
                  ? "border-destructive/30 bg-destructive/10 text-destructive"
                  : assessment.assessment_type === "QUIZ"
                    ? "border-primary/30 bg-primary-soft text-primary"
                    : "border-info/30 bg-info-soft text-info",
              )}
            >
              {typeLabel}
            </Badge>
            {courseTitle && (
              <span className="text-xs text-muted-foreground truncate max-w-[200px]">
                {courseTitle}
                {cohortName ? ` · ${cohortName}` : ""}
              </span>
            )}
          </div>

          {inProgressAttempt ? (
            <Badge
              variant="outline"
              className="border-warning/40 bg-warning/10 text-warning text-[11px] font-medium"
            >
              Đang làm dở
            </Badge>
          ) : latestAttempt ? (
            latestAttempt.passed ? (
              <Badge
                variant="outline"
                className="border-success/30 bg-success-soft text-success text-[11px] font-medium gap-1"
              >
                <CheckCircle2 className="size-3" aria-hidden="true" />
                Đạt · {Math.round(latestAttempt.percentage ?? 0)}%
              </Badge>
            ) : (
              <Badge
                variant="outline"
                className="border-border bg-surface-secondary text-foreground text-[11px] font-medium gap-1"
              >
                <CheckCircle2
                  className="size-3 text-muted-foreground"
                  aria-hidden="true"
                />
                Đã nộp · {Math.round(latestAttempt.percentage ?? 0)}%
              </Badge>
            )
          ) : (
            <Badge
              variant="outline"
              className="border-success/30 bg-success/10 text-success text-[11px] font-medium"
            >
              Sẵn sàng làm bài
            </Badge>
          )}
        </div>

        <div className="space-y-1 min-w-0">
          <h3 className="text-sm sm:text-base font-semibold text-foreground leading-snug line-clamp-2">
            {assessment.title}
          </h3>
          {!compact && assessment.description && (
            <p className="text-xs text-muted-foreground line-clamp-2 leading-relaxed">
              {assessment.description}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1">
            <Clock
              className="size-3.5 text-primary shrink-0"
              aria-hidden="true"
            />
            {assessment.time_limit_minutes
              ? `${assessment.time_limit_minutes} phút`
              : "Không giới hạn"}
          </span>
          <span className="inline-flex items-center gap-1">
            <Award
              className="size-3.5 text-success shrink-0"
              aria-hidden="true"
            />
            Đạt ≥ {assessment.passing_score_percentage}%
          </span>
          <span className="inline-flex items-center gap-1">
            <RotateCcw
              className="size-3.5 text-muted-foreground shrink-0"
              aria-hidden="true"
            />
            {usedAttempts > 0
              ? `Đã dùng ${usedAttempts}/${maxAttempts} lượt`
              : `Tối đa ${maxAttempts} lượt`}
          </span>
        </div>

        {(requiresCamera || preventsTabSwitch) && (
          <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
            {requiresCamera && (
              <span className="inline-flex items-center gap-1 rounded-md border border-warning/35 bg-warning/10 px-2 py-0.5 text-[11px] font-medium text-foreground">
                <Camera
                  className="size-3 text-warning shrink-0"
                  aria-hidden="true"
                />
                Bắt buộc Camera
              </span>
            )}
            {preventsTabSwitch && (
              <span className="inline-flex items-center gap-1 rounded-md border border-warning/35 bg-warning/10 px-2 py-0.5 text-[11px] font-medium text-foreground">
                <ShieldAlert
                  className="size-3 text-warning shrink-0"
                  aria-hidden="true"
                />
                Chống chuyển tab (tối đa {assessment.max_violations ?? 3} lần)
              </span>
            )}
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-border/60">
        {inProgressAttempt ? (
          <Button size="sm" asChild className="flex-1 sm:flex-none gap-1.5">
            <Link
              to="/assessments/$assessmentId/attempt/$attemptId"
              params={{
                assessmentId: assessment.id,
                attemptId: inProgressAttempt.attempt_id,
              }}
            >
              <PlayCircle className="size-4" aria-hidden="true" />
              Làm tiếp bài đang dở
            </Link>
          </Button>
        ) : canStartNew ? (
          <Button size="sm" asChild className="flex-1 sm:flex-none gap-1.5">
            <Link
              to="/assessments/$assessmentId"
              params={{ assessmentId: assessment.id }}
            >
              <PlayCircle className="size-4" aria-hidden="true" />
              Bắt đầu làm bài
            </Link>
          </Button>
        ) : (
          <Button
            size="sm"
            variant="outline"
            asChild
            className="flex-1 sm:flex-none gap-1.5 bg-surface"
          >
            <Link
              to="/assessments/$assessmentId"
              params={{ assessmentId: assessment.id }}
            >
              Xem chi tiết
            </Link>
          </Button>
        )}

        {latestAttempt && latestAttempt.status !== "IN_PROGRESS" && (
          <Button
            size="sm"
            variant="secondary"
            asChild
            className="gap-1.5 text-xs"
          >
            <Link
              to="/assessments/$assessmentId/result/$attemptId"
              params={{
                assessmentId: assessment.id,
                attemptId: latestAttempt.attempt_id,
              }}
            >
              Bảng điểm
              <ExternalLink className="size-3" aria-hidden="true" />
            </Link>
          </Button>
        )}
      </div>
    </Card>
  )
}
