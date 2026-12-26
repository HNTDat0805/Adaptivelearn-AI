import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useParams } from "@tanstack/react-router"
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  Circle,
  Clock,
  Download,
  ExternalLink,
  FileText,
  PlayCircle,
} from "lucide-react"
import { useEffect, useMemo, useRef, useState } from "react"

import { CoursesService, LessonsService } from "@/client"
import { client } from "@/client/client.gen"
import {
  BACK_NAV_CLASSNAME,
  EmptyStateCard,
  MasteryIndicator,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import {
  computeLessonContentProfile,
  createVideoWatchState,
  evaluateLessonCompletion,
  type LessonCompletionEvaluation,
  recordVideoTimeSample,
  resolveExternalResource,
  type VideoWatchSampleState,
} from "@/lib/lessonCompletion"
import { cn } from "@/lib/utils"
import { getAccessToken } from "@/services/authSession"
import {
  downloadDocumentFile,
  isExternalDocumentUrl,
} from "@/services/documentService"

function buildInternalVideoStreamUrl(videoId: string): string {
  const baseUrl = (client.getConfig().baseURL || "").replace(/\/+$/, "")
  const token = getAccessToken()
  const query = token ? `?token=${encodeURIComponent(token)}` : ""
  return `${baseUrl}/api/v1/videos/${videoId}/stream${query}`
}

export const Route = createFileRoute(
  "/_layout/courses/$courseId/lessons/$lessonId",
)({
  component: LessonLearningPage,
  head: () => ({
    meta: [
      {
        title: "Học bài giảng - eduFocus",
      },
    ],
  }),
})

/**
 * Design intent: this is a reading/watching surface, so the lesson owns the
 * page. Navigation is context-aware:
 *  - desktop: the lesson outline is a persistent side rail (like a course index)
 *  - phone/tablet: the outline folds into one disclosure row, and prev/next
 *    navigation sits in a thumb-reach bar. Prev/next stays visible because
 *    removing it forces learners to open the index after every lesson.
 */
function AutoEvaluationCard({
  evaluation,
  isCompleted,
  isConfirming,
  confirmFailed,
  onRetry,
  compact = false,
}: {
  evaluation: LessonCompletionEvaluation
  isCompleted: boolean
  isConfirming: boolean
  confirmFailed: boolean
  onRetry: () => void
  compact?: boolean
}) {
  if (isCompleted) {
    return (
      <Card
        data-testid="lesson-auto-evaluation-card"
        className="gap-0 border-success/30 bg-success-soft/50 py-0"
      >
        <CardContent
          className={cn(
            "flex items-center gap-2.5",
            compact ? "px-3.5 py-2.5" : "p-4",
          )}
        >
          <CheckCircle2
            className="size-4 shrink-0 text-success"
            aria-hidden="true"
          />
          <p className="text-xs font-medium text-success">
            Đã tự động xác nhận hoàn thành bài học
          </p>
        </CardContent>
      </Card>
    )
  }

  return (
    <Card
      data-testid="lesson-auto-evaluation-card"
      className="gap-0 overflow-hidden py-0"
    >
      <CardHeader
        className={cn(
          "space-y-2 border-b border-border/70",
          compact ? "px-3.5 py-2.5" : "p-4",
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="text-xs font-semibold sm:text-sm">
            Đánh giá hoàn thành tự động
          </CardTitle>
          <span className="text-xs font-semibold tabular-nums text-primary">
            {evaluation.overallPercent}%
          </span>
        </div>
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-muted">
          <div
            className="h-full rounded-full bg-primary transition-all duration-300"
            style={{ width: `${evaluation.overallPercent}%` }}
          />
        </div>
      </CardHeader>
      <CardContent className={cn("space-y-2.5", compact ? "p-3.5" : "p-4")}>
        <ul className="space-y-2">
          {evaluation.criteria.map((criterion) => (
            <li
              key={criterion.id}
              className="flex items-start gap-2 text-xs leading-snug"
            >
              {criterion.satisfied ? (
                <CheckCircle2
                  className="mt-0.5 size-3.5 shrink-0 text-success"
                  aria-hidden="true"
                />
              ) : (
                <Circle
                  className="mt-0.5 size-3.5 shrink-0 text-muted-foreground"
                  aria-hidden="true"
                />
              )}
              <div className="min-w-0 flex-1">
                <p
                  className={cn(
                    "font-medium",
                    criterion.satisfied
                      ? "text-foreground"
                      : "text-muted-foreground",
                  )}
                >
                  {criterion.label}
                </p>
                <p className="text-[11px] text-muted-foreground tabular-nums">
                  {criterion.detail}
                </p>
              </div>
            </li>
          ))}
        </ul>
        {confirmFailed ? (
          <div className="flex items-center justify-between gap-2 pt-1">
            <p className="text-[11px] text-danger">
              Chưa thể gửi xác nhận tự động.
            </p>
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="h-7 px-2.5 text-[11px]"
              disabled={isConfirming}
              onClick={onRetry}
            >
              Thử xác nhận lại
            </Button>
          </div>
        ) : (
          <p className="pt-0.5 text-[11px] text-muted-foreground">
            {isConfirming
              ? "Đang gửi xác nhận hoàn thành..."
              : "Hệ thống tự động xác nhận khi bạn đạt đủ các tiêu chí."}
          </p>
        )}
      </CardContent>
    </Card>
  )
}

export function LessonLearningPage() {
  const { courseId: routeCourseId, lessonId = "" } = useParams({
    strict: false,
  }) as {
    courseId?: string
    lessonId?: string
  }
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { isTeacher, isStudent, isAdmin } = useAuth()
  const isPureTeacher = isTeacher && !isStudent && !isAdmin
  const [downloadingDocId, setDownloadingDocId] = useState<string | null>(null)
  const [activeStudySeconds, setActiveStudySeconds] = useState(0)
  const [hasReachedContentEnd, setHasReachedContentEnd] = useState(false)
  const [videoWatchRatios, setVideoWatchRatios] = useState<
    Record<string, number>
  >({})
  const [videoDurations, setVideoDurations] = useState<Record<string, number>>(
    {},
  )
  const [videoEndedIds, setVideoEndedIds] = useState<Set<string>>(
    () => new Set(),
  )
  const [videoErrorIds, setVideoErrorIds] = useState<Set<string>>(
    () => new Set(),
  )
  const [openedLinkIds, setOpenedLinkIds] = useState<Set<string>>(
    () => new Set(),
  )
  const [openedDocIds, setOpenedDocIds] = useState<Set<string>>(() => new Set())
  const [autoConfirmFailed, setAutoConfirmFailed] = useState(false)

  const contentEndRef = useRef<HTMLDivElement | null>(null)
  const videoTrackersRef = useRef<Record<string, VideoWatchSampleState>>({})
  const submittedLessonIdRef = useRef<string | null>(null)

  const {
    data: lesson,
    isLoading: isLoadingLesson,
    isError: isLessonError,
  } = useQuery({
    queryKey: ["lessonDetail", lessonId],
    queryFn: async () => {
      const res = await LessonsService.getLessonApiV1LessonsLessonIdGet({
        path: { lesson_id: lessonId },
      })
      return res.data
    },
    enabled: Boolean(lessonId),
  })

  const courseId = routeCourseId || lesson?.course_id || ""

  const { data: lessonsData } = useQuery({
    queryKey: ["courseLessons", courseId],
    queryFn: async () => {
      const res =
        await CoursesService.listCourseLessonsApiV1CoursesCourseIdLessonsGet({
          path: { course_id: courseId },
        })
      return res.data
    },
    enabled: Boolean(courseId),
  })

  const { data: courseProgress } = useQuery({
    queryKey: ["courseProgress", courseId],
    queryFn: async () => {
      try {
        const res =
          await CoursesService.getCourseProgressApiV1CoursesCourseIdProgressGet(
            {
              path: { course_id: courseId },
            },
          )
        return res.data
      } catch {
        return null
      }
    },
    enabled: Boolean(courseId),
    retry: false,
  })

  const isCompleted = !!lesson?.is_completed
  const isLoadedCurrentLesson = Boolean(lesson && lesson.id === lessonId)

  // Reset engagement tracking whenever navigating to a different lesson
  // biome-ignore lint/correctness/useExhaustiveDependencies: reset all per-lesson engagement state on lessonId change
  useEffect(() => {
    setActiveStudySeconds(0)
    setHasReachedContentEnd(false)
    setVideoWatchRatios({})
    setVideoDurations({})
    setVideoEndedIds(new Set())
    setVideoErrorIds(new Set())
    setOpenedLinkIds(new Set())
    setOpenedDocIds(new Set())
    setAutoConfirmFailed(false)
    videoTrackersRef.current = {}
    submittedLessonIdRef.current = null
  }, [lessonId])

  // Track active visible study time (pauses when tab is hidden)
  useEffect(() => {
    if (isPureTeacher || isCompleted || !isLoadedCurrentLesson) {
      return
    }
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        setActiveStudySeconds((prev) => prev + 1)
      }
    }, 1000)
    return () => window.clearInterval(timer)
  }, [isPureTeacher, isCompleted, isLoadedCurrentLesson])

  // Observe when learner scrolls to the end of lesson content
  useEffect(() => {
    if (isPureTeacher || isCompleted || !isLoadedCurrentLesson) {
      return
    }
    if (typeof IntersectionObserver === "undefined") {
      setHasReachedContentEnd(true)
      return
    }
    const sentinel = contentEndRef.current
    if (!sentinel) {
      return
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setHasReachedContentEnd(true)
          observer.disconnect()
        }
      },
      { threshold: 0.1 },
    )
    observer.observe(sentinel)
    return () => observer.disconnect()
  }, [isPureTeacher, isCompleted, isLoadedCurrentLesson])

  const contentProfile = useMemo(
    () =>
      computeLessonContentProfile({
        description: lesson?.description,
        videos: lesson?.videos,
        documents: lesson?.documents,
      }),
    [lesson?.description, lesson?.videos, lesson?.documents],
  )

  const evaluation = useMemo(
    () =>
      evaluateLessonCompletion(contentProfile, {
        activeStudySeconds,
        hasReachedContentEnd,
        videoWatchRatios,
        videoEndedIds,
        videoDurations,
        videoErrorIds,
        openedLinkIds,
        openedDocIds,
      }),
    [
      contentProfile,
      activeStudySeconds,
      hasReachedContentEnd,
      videoWatchRatios,
      videoEndedIds,
      videoDurations,
      videoErrorIds,
      openedLinkIds,
      openedDocIds,
    ],
  )

  const autoCompleteMutation = useMutation({
    mutationFn: async (targetLessonId: string) => {
      const res =
        await LessonsService.updateLessonProgressApiV1LessonsLessonIdProgressPost(
          {
            path: { lesson_id: targetLessonId },
            body: { is_completed: true },
          },
        )
      return res.data
    },
    onSuccess: (_data, targetLessonId) => {
      setAutoConfirmFailed(false)
      showSuccessToast("Hệ thống đã tự động xác nhận hoàn thành bài học!")
      queryClient.invalidateQueries({
        queryKey: ["lessonDetail", targetLessonId],
      })
      queryClient.invalidateQueries({ queryKey: ["courseProgress", courseId] })
      queryClient.invalidateQueries({ queryKey: ["studentDashboard"] })
      queryClient.invalidateQueries({ queryKey: ["studentCourses"] })
      queryClient.invalidateQueries({ queryKey: ["studentHistory"] })
    },
    onError: () => {
      setAutoConfirmFailed(true)
      showErrorToast("Không thể tự động xác nhận hoàn thành bài học.")
    },
  })

  // Automatically confirm completion as soon as all criteria are satisfied
  useEffect(() => {
    if (
      isPureTeacher ||
      isCompleted ||
      !isLoadedCurrentLesson ||
      !evaluation.isEligibleForCompletion ||
      !lesson
    ) {
      return
    }
    if (submittedLessonIdRef.current === lesson.id) {
      return
    }
    submittedLessonIdRef.current = lesson.id
    autoCompleteMutation.mutate(lesson.id)
  }, [
    isPureTeacher,
    isCompleted,
    isLoadedCurrentLesson,
    evaluation.isEligibleForCompletion,
    lesson,
    autoCompleteMutation,
  ])

  const handleVideoLoadedMetadata = (vidId: string, duration: number) => {
    if (!Number.isFinite(duration) || duration <= 0) return
    setVideoDurations((prev) =>
      prev[vidId] === duration ? prev : { ...prev, [vidId]: duration },
    )
  }

  const handleVideoTimeUpdate = (vidId: string, videoEl: HTMLVideoElement) => {
    const prevTracker =
      videoTrackersRef.current[vidId] ?? createVideoWatchState()
    const isPlaying = !videoEl.paused && !videoEl.seeking
    const nextTracker = recordVideoTimeSample(
      prevTracker,
      videoEl.currentTime,
      videoEl.duration,
      isPlaying,
    )
    videoTrackersRef.current[vidId] = nextTracker
    setVideoWatchRatios((prev) => {
      if (Math.abs((prev[vidId] ?? 0) - nextTracker.watchRatio) < 0.01) {
        return prev
      }
      return { ...prev, [vidId]: nextTracker.watchRatio }
    })
  }

  const handleVideoSeekReset = (vidId: string, currentTime: number) => {
    const prevTracker =
      videoTrackersRef.current[vidId] ?? createVideoWatchState()
    videoTrackersRef.current[vidId] = {
      ...prevTracker,
      lastTime: Number.isFinite(currentTime) ? currentTime : null,
    }
  }

  const handleVideoPause = (vidId: string) => {
    const prevTracker = videoTrackersRef.current[vidId]
    if (!prevTracker) return
    videoTrackersRef.current[vidId] = {
      ...prevTracker,
      lastTime: null,
    }
  }

  const handleVideoEnded = (vidId: string, duration: number) => {
    handleVideoLoadedMetadata(vidId, duration)
    setVideoEndedIds((prev) => {
      if (prev.has(vidId)) return prev
      const next = new Set(prev)
      next.add(vidId)
      return next
    })
  }

  const handleVideoError = (vidId: string) => {
    setVideoErrorIds((prev) => {
      if (prev.has(vidId)) return prev
      const next = new Set(prev)
      next.add(vidId)
      return next
    })
  }

  const handleRetryAutoConfirm = () => {
    if (!lesson) return
    setAutoConfirmFailed(false)
    submittedLessonIdRef.current = lesson.id
    autoCompleteMutation.mutate(lesson.id)
  }

  if (isLoadingLesson) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-5 w-48" />
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_280px]">
          <div className="space-y-5">
            <Skeleton className="h-10 w-3/4" />
            <Skeleton className="h-80 w-full rounded-xl" />
          </div>
          <Skeleton className="hidden h-96 w-full rounded-xl lg:block" />
        </div>
      </div>
    )
  }

  if (isLessonError || !lesson) {
    return (
      <div className="mx-auto max-w-md space-y-4">
        <div>
          <Link
            to="/courses/$courseId"
            params={{ courseId }}
            className={BACK_NAV_CLASSNAME}
          >
            <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
            Quay lại lớp học
          </Link>
        </div>
        <Card>
          <EmptyStateCard
            icon={BookOpen}
            title="Bài học không khả dụng"
            description="Không thể tải nội dung bài học này hoặc bạn chưa có quyền truy cập."
          />
        </Card>
      </div>
    )
  }

  const allLessons = lessonsData?.items || []
  const currentIndex = allLessons.findIndex((l) => l.id === lessonId)
  const prevLesson = currentIndex > 0 ? allLessons[currentIndex - 1] : null
  const nextLesson =
    currentIndex >= 0 && currentIndex < allLessons.length - 1
      ? allLessons[currentIndex + 1]
      : null

  const videos = lesson.videos || []
  const documents = lesson.documents || []
  const completedIds = new Set(courseProgress?.completed_lesson_ids ?? [])
  if (isCompleted) {
    completedIds.add(lesson.id)
  }
  const progressPct =
    courseProgress?.progress_percentage ??
    (allLessons.length > 0
      ? Math.round((completedIds.size / allLessons.length) * 100)
      : 0)

  const outline = (
    <nav aria-label="Danh sách bài học" className="space-y-0.5">
      {allLessons.map((item, idx) => {
        const isCurrent = item.id === lessonId
        const itemDone = completedIds.has(item.id)
        return (
          <Link
            key={item.id}
            to="/courses/$courseId/lessons/$lessonId"
            params={{ courseId, lessonId: item.id }}
            aria-current={isCurrent ? "page" : undefined}
            className={cn(
              "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors",
              isCurrent
                ? "bg-primary-soft font-semibold text-accent-foreground"
                : "text-foreground hover:bg-surface-secondary",
            )}
          >
            <span className="shrink-0">
              {itemDone ? (
                <CheckCircle2
                  className="size-4 text-success"
                  aria-label="Đã hoàn thành"
                />
              ) : (
                <span
                  className={cn(
                    "flex size-4 items-center justify-center rounded-full text-[10px] font-medium",
                    isCurrent
                      ? "bg-primary text-primary-foreground"
                      : "bg-surface-muted text-muted-foreground",
                  )}
                >
                  {idx + 1}
                </span>
              )}
            </span>
            <span className="flex-1 truncate">{item.title}</span>
          </Link>
        )
      })}
    </nav>
  )

  return (
    <div className="space-y-5 pb-4">
      <div className="flex items-center justify-between gap-3">
        <Link
          to="/courses/$courseId"
          params={{ courseId }}
          className={BACK_NAV_CLASSNAME}
        >
          <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
          Quay lại lớp học
        </Link>

        {isPureTeacher ? (
          <Badge variant="outline" className="hidden sm:inline-flex text-xs">
            Chế độ xem giảng viên
          </Badge>
        ) : isCompleted ? (
          <Badge
            data-testid="lesson-completion-badge"
            variant="outline"
            className="hidden gap-1.5 border-success/40 bg-success-soft/60 text-xs font-medium text-success sm:inline-flex"
          >
            <CheckCircle2 className="size-3.5" aria-hidden="true" />
            Đã hoàn thành
          </Badge>
        ) : (
          <Badge
            data-testid="lesson-completion-badge"
            variant="outline"
            className="hidden gap-1.5 text-xs font-medium text-muted-foreground sm:inline-flex"
          >
            <Clock className="size-3.5" aria-hidden="true" />
            {autoCompleteMutation.isPending
              ? "Đang xác nhận hoàn thành..."
              : `Tự động đánh giá · ${evaluation.overallPercent}%`}
          </Badge>
        )}
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="min-w-0 space-y-5">
          <div className="space-y-1">
            <p className="text-xs text-muted-foreground">
              {currentIndex >= 0
                ? `Bài ${currentIndex + 1} / ${allLessons.length}`
                : `Bài #${lesson.position}`}
              {isCompleted && " · Đã hoàn thành"}
            </p>
            <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
              {lesson.title}
            </h1>
          </div>

          {!isPureTeacher && (
            <div className="lg:hidden">
              <AutoEvaluationCard
                evaluation={evaluation}
                isCompleted={isCompleted}
                isConfirming={autoCompleteMutation.isPending}
                confirmFailed={autoConfirmFailed}
                onRetry={handleRetryAutoConfirm}
                compact
              />
            </div>
          )}

          {allLessons.length > 0 && (
            <details className="group rounded-lg border border-border bg-surface lg:hidden">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-3.5 py-2.5 text-sm font-medium">
                <span>Danh sách bài học ({completedIds.size} đã xong)</span>
                <ChevronDown
                  className="size-4 text-muted-foreground transition-transform group-open:rotate-180"
                  aria-hidden="true"
                />
              </summary>
              <div className="border-t border-border p-2">{outline}</div>
            </details>
          )}

          {videos.map((vid) => {
            const rawPath = (vid.storage_path || "").trim()
            const resolvedExternal = resolveExternalResource(rawPath)
            const isExternal = resolvedExternal.mode !== "invalid"
            const internalStreamUrl =
              !isExternal && rawPath
                ? buildInternalVideoStreamUrl(vid.id)
                : null

            if (resolvedExternal.mode === "link") {
              return (
                <div
                  key={vid.id}
                  className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex min-w-0 items-start gap-3">
                    <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                      <ExternalLink className="size-4" aria-hidden="true" />
                    </div>
                    <div className="min-w-0 space-y-0.5">
                      <p className="truncate text-sm font-medium text-foreground">
                        {vid.title}
                      </p>
                      {vid.description && (
                        <p className="text-xs text-muted-foreground">
                          {vid.description}
                        </p>
                      )}
                      <p className="truncate text-xs text-muted-foreground">
                        Liên kết ngoài ({resolvedExternal.hostLabel})
                      </p>
                    </div>
                  </div>
                  <Button asChild size="sm" className="shrink-0 gap-1.5">
                    <a
                      href={resolvedExternal.openUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={() =>
                        setOpenedLinkIds((prev) => {
                          if (prev.has(vid.id)) return prev
                          const next = new Set(prev)
                          next.add(vid.id)
                          return next
                        })
                      }
                    >
                      <ExternalLink className="size-3.5" aria-hidden="true" />
                      Mở liên kết
                    </a>
                  </Button>
                </div>
              )
            }

            return (
              <div
                key={vid.id}
                className="space-y-2 overflow-hidden rounded-xl border border-border bg-surface"
              >
                <div className="flex aspect-video w-full items-center justify-center bg-brand-navy">
                  {internalStreamUrl ? (
                    <video
                      src={internalStreamUrl}
                      controls
                      preload="metadata"
                      className="h-full w-full"
                      onLoadedMetadata={(e) =>
                        handleVideoLoadedMetadata(
                          vid.id,
                          e.currentTarget.duration,
                        )
                      }
                      onTimeUpdate={(e) =>
                        handleVideoTimeUpdate(vid.id, e.currentTarget)
                      }
                      onSeeking={(e) =>
                        handleVideoSeekReset(
                          vid.id,
                          e.currentTarget.currentTime,
                        )
                      }
                      onSeeked={(e) =>
                        handleVideoSeekReset(
                          vid.id,
                          e.currentTarget.currentTime,
                        )
                      }
                      onPause={() => handleVideoPause(vid.id)}
                      onEnded={(e) =>
                        handleVideoEnded(vid.id, e.currentTarget.duration)
                      }
                      onError={() => handleVideoError(vid.id)}
                    >
                      <track kind="captions" />
                      Trình duyệt của bạn không hỗ trợ phát video.
                    </video>
                  ) : resolvedExternal.mode === "video" ? (
                    <video
                      src={resolvedExternal.openUrl}
                      controls
                      preload="metadata"
                      className="h-full w-full"
                      onLoadedMetadata={(e) =>
                        handleVideoLoadedMetadata(
                          vid.id,
                          e.currentTarget.duration,
                        )
                      }
                      onTimeUpdate={(e) =>
                        handleVideoTimeUpdate(vid.id, e.currentTarget)
                      }
                      onSeeking={(e) =>
                        handleVideoSeekReset(
                          vid.id,
                          e.currentTarget.currentTime,
                        )
                      }
                      onSeeked={(e) =>
                        handleVideoSeekReset(
                          vid.id,
                          e.currentTarget.currentTime,
                        )
                      }
                      onPause={() => handleVideoPause(vid.id)}
                      onEnded={(e) =>
                        handleVideoEnded(vid.id, e.currentTarget.duration)
                      }
                      onError={() => handleVideoError(vid.id)}
                    >
                      <track kind="captions" />
                      Trình duyệt của bạn không hỗ trợ phát video.
                    </video>
                  ) : resolvedExternal.mode === "embed" &&
                    resolvedExternal.embedUrl ? (
                    <iframe
                      src={resolvedExternal.embedUrl}
                      title={vid.title}
                      className="h-full w-full border-0"
                      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen"
                      allowFullScreen
                    />
                  ) : (
                    <div className="space-y-2 p-6 text-center">
                      <PlayCircle
                        className="mx-auto size-11 text-primary-soft"
                        aria-hidden="true"
                      />
                      <p className="text-sm font-medium text-white">
                        {vid.title}
                      </p>
                    </div>
                  )}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 px-4 pb-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-foreground">
                      {vid.title}
                    </p>
                    {vid.description && (
                      <p className="mt-0.5 text-xs font-normal text-muted-foreground">
                        {vid.description}
                      </p>
                    )}
                  </div>
                  {isExternal && resolvedExternal.openUrl && (
                    <Button
                      asChild
                      variant="outline"
                      size="sm"
                      className="h-8 shrink-0 gap-1.5 text-xs"
                    >
                      <a
                        href={resolvedExternal.openUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <ExternalLink className="size-3.5" aria-hidden="true" />
                        Mở liên kết gốc
                      </a>
                    </Button>
                  )}
                </div>
              </div>
            )
          })}

          <Card className="gap-0 py-0">
            <CardHeader className="border-b border-border/70 px-5 py-3.5">
              <CardTitle className="text-sm font-semibold">
                Nội dung bài học
              </CardTitle>
            </CardHeader>
            <CardContent className="p-5">
              {lesson.description ? (
                <div className="max-w-none whitespace-pre-line font-sans text-sm leading-relaxed text-foreground sm:text-base">
                  {lesson.description}
                </div>
              ) : (
                <p className="py-2 text-xs text-muted-foreground">
                  Chưa có ghi chú văn bản cho bài học này.
                </p>
              )}
            </CardContent>
          </Card>

          {documents.length > 0 && (
            <section className="space-y-2" aria-label="Tài liệu đính kèm">
              <h2 className="text-sm font-semibold text-foreground">
                Tài liệu đính kèm ({documents.length})
              </h2>
              <div className="grid gap-2 sm:grid-cols-2">
                {documents.map((doc) => {
                  const externalUrl = isExternalDocumentUrl(doc)
                  return (
                    <div
                      key={doc.id}
                      className="flex items-center justify-between gap-3 rounded-lg border border-border bg-surface p-3"
                    >
                      <div className="flex min-w-0 items-center gap-2.5">
                        {externalUrl ? (
                          <ExternalLink
                            className="size-4 shrink-0 text-primary"
                            aria-hidden="true"
                          />
                        ) : (
                          <FileText
                            className="size-4 shrink-0 text-primary"
                            aria-hidden="true"
                          />
                        )}
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-foreground">
                            {doc.title}
                          </p>
                          <p className="truncate text-xs text-muted-foreground">
                            {externalUrl
                              ? "Liên kết tài liệu bên ngoài"
                              : `${doc.mime_type || "Tài liệu"}${
                                  doc.file_size
                                    ? ` · ${(doc.file_size / 1024).toFixed(1)} KB`
                                    : ""
                                }`}
                          </p>
                        </div>
                      </div>
                      {externalUrl ? (
                        <Button
                          asChild
                          size="icon-sm"
                          variant="outline"
                          className="shrink-0"
                        >
                          <a
                            href={externalUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            aria-label={`Mở liên kết tài liệu ${doc.title}`}
                            title={`Mở ${doc.title}`}
                            onClick={() =>
                              setOpenedDocIds((prev) => {
                                if (prev.has(doc.id)) return prev
                                const next = new Set(prev)
                                next.add(doc.id)
                                return next
                              })
                            }
                          >
                            <ExternalLink
                              className="size-4"
                              aria-hidden="true"
                            />
                          </a>
                        </Button>
                      ) : (
                        <Button
                          size="icon-sm"
                          variant="outline"
                          className="shrink-0"
                          disabled={downloadingDocId === doc.id}
                          aria-label={`Tải tài liệu ${doc.title}`}
                          title={`Tải xuống ${doc.file_name || doc.title}`}
                          onClick={async () => {
                            setDownloadingDocId(doc.id)
                            try {
                              await downloadDocumentFile(doc)
                              setOpenedDocIds((prev) => {
                                if (prev.has(doc.id)) return prev
                                const next = new Set(prev)
                                next.add(doc.id)
                                return next
                              })
                            } catch {
                              showErrorToast(
                                "Không thể tải xuống tài liệu. Vui lòng thử lại.",
                              )
                            } finally {
                              setDownloadingDocId(null)
                            }
                          }}
                        >
                          <Download className="size-4" aria-hidden="true" />
                        </Button>
                      )}
                    </div>
                  )
                })}
              </div>
            </section>
          )}

          {/* Sentinel observed to verify learner reached end of lesson content */}
          <div
            ref={contentEndRef}
            data-testid="lesson-content-end"
            aria-hidden="true"
            className="h-px w-full"
          />

          {/* Previous / next for tablet and desktop */}
          <div className="hidden items-center justify-between gap-3 pt-2 sm:flex">
            {prevLesson ? (
              <Link
                to="/courses/$courseId/lessons/$lessonId"
                params={{ courseId, lessonId: prevLesson.id }}
                className="min-w-0 max-w-xs flex-1"
              >
                <Button
                  variant="outline"
                  className="h-auto w-full justify-start gap-2 py-2.5 text-left"
                >
                  <ArrowLeft className="size-4 shrink-0" aria-hidden="true" />
                  <span className="min-w-0 truncate">
                    <span className="block text-[11px] text-muted-foreground">
                      Bài trước
                    </span>
                    <span className="block truncate text-xs font-medium">
                      {prevLesson.title}
                    </span>
                  </span>
                </Button>
              </Link>
            ) : (
              <span />
            )}

            {nextLesson ? (
              <Link
                to="/courses/$courseId/lessons/$lessonId"
                params={{ courseId, lessonId: nextLesson.id }}
                className="min-w-0 max-w-xs flex-1"
              >
                <Button
                  variant="outline"
                  className="h-auto w-full justify-end gap-2 py-2.5 text-right"
                >
                  <span className="min-w-0 truncate">
                    <span className="block text-[11px] text-muted-foreground">
                      Bài tiếp theo
                    </span>
                    <span className="block truncate text-xs font-medium">
                      {nextLesson.title}
                    </span>
                  </span>
                  <ArrowRight className="size-4 shrink-0" aria-hidden="true" />
                </Button>
              </Link>
            ) : (
              <Link to="/courses/$courseId" params={{ courseId }}>
                <Button size="sm" className="gap-1.5">
                  <CheckCircle2 className="size-4" aria-hidden="true" />
                  Về lớp học
                </Button>
              </Link>
            )}
          </div>
        </div>

        {(allLessons.length > 0 || !isPureTeacher) && (
          <aside className="hidden space-y-4 lg:sticky lg:top-18 lg:block">
            {!isPureTeacher && (
              <AutoEvaluationCard
                evaluation={evaluation}
                isCompleted={isCompleted}
                isConfirming={autoCompleteMutation.isPending}
                confirmFailed={autoConfirmFailed}
                onRetry={handleRetryAutoConfirm}
              />
            )}
            {allLessons.length > 0 && (
              <Card className="gap-0 overflow-hidden py-0">
                <CardHeader className="space-y-2.5 border-b border-border/70 p-4">
                  <CardTitle className="text-sm font-semibold">
                    Danh sách bài học
                  </CardTitle>
                  <MasteryIndicator
                    label="Tiến độ"
                    value={progressPct}
                    tone={progressPct === 100 ? "success" : "learning"}
                    meta={`${completedIds.size}/${allLessons.length}`}
                  />
                </CardHeader>
                <CardContent className="max-h-[60vh] overflow-y-auto p-2">
                  {outline}
                </CardContent>
              </Card>
            )}
          </aside>
        )}
      </div>

      {/* Phone action bar: prev/next navigation within thumb reach */}
      <div className="sticky bottom-0 z-20 -mx-4 flex items-center gap-2 border-t border-border bg-surface px-4 py-2.5 sm:hidden">
        {prevLesson ? (
          <Link
            to="/courses/$courseId/lessons/$lessonId"
            params={{ courseId, lessonId: prevLesson.id }}
            aria-label="Bài trước"
          >
            <Button variant="outline" size="icon">
              <ArrowLeft className="size-4" aria-hidden="true" />
            </Button>
          </Link>
        ) : (
          <Button variant="outline" size="icon" disabled aria-label="Bài trước">
            <ArrowLeft className="size-4" aria-hidden="true" />
          </Button>
        )}

        <div className="flex flex-1 justify-center">
          {isPureTeacher ? (
            <Badge variant="outline" className="text-xs">
              Chế độ xem giảng viên
            </Badge>
          ) : isCompleted ? (
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-success">
              <CheckCircle2 className="size-3.5" aria-hidden="true" />
              Đã hoàn thành
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground tabular-nums">
              <Clock className="size-3.5" aria-hidden="true" />
              {autoCompleteMutation.isPending
                ? "Đang xác nhận..."
                : `Tự động · ${evaluation.overallPercent}%`}
            </span>
          )}
        </div>

        {nextLesson ? (
          <Link
            to="/courses/$courseId/lessons/$lessonId"
            params={{ courseId, lessonId: nextLesson.id }}
            aria-label="Bài tiếp theo"
          >
            <Button variant="outline" size="icon">
              <ArrowRight className="size-4" aria-hidden="true" />
            </Button>
          </Link>
        ) : (
          <Button
            variant="outline"
            size="icon"
            disabled
            aria-label="Bài tiếp theo"
          >
            <ArrowRight className="size-4" aria-hidden="true" />
          </Button>
        )}
      </div>
    </div>
  )
}
export default LessonLearningPage
