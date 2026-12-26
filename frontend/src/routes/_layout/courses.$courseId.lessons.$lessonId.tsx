import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useParams } from "@tanstack/react-router"
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  Circle,
  Download,
  ExternalLink,
  FileText,
  PlayCircle,
} from "lucide-react"
import { useState } from "react"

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
import { cn } from "@/lib/utils"
import { getAccessToken } from "@/services/authSession"
import {
  downloadDocumentFile,
  isExternalDocumentUrl,
} from "@/services/documentService"

interface ResolvedExternalResource {
  mode: "video" | "embed" | "link" | "invalid"
  openUrl: string
  embedUrl?: string
  hostLabel?: string
}

function normalizeHttpUrl(rawUrl: string): URL | null {
  const trimmed = rawUrl.trim()
  if (!trimmed) return null
  let candidate = trimmed
  if (
    !/^[a-z][a-z0-9+.-]*:/i.test(candidate) &&
    /^(?:www\.|youtu\.be\/|youtube\.com\/|m\.youtube\.com\/|drive\.google\.com\/|docs\.google\.com\/|vimeo\.com\/|loom\.com\/)/i.test(
      candidate,
    )
  ) {
    candidate = `https://${candidate}`
  }
  try {
    const parsed = new URL(candidate)
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null
    }
    return parsed
  } catch {
    return null
  }
}

function isDirectVideoUrl(rawUrl: string): boolean {
  const clean = rawUrl.split(/[?#]/)[0].toLowerCase()
  return (
    clean.endsWith(".mp4") ||
    clean.endsWith(".webm") ||
    clean.endsWith(".mov") ||
    clean.endsWith(".ogg")
  )
}

function resolveExternalResource(rawUrl: string): ResolvedExternalResource {
  const parsed = normalizeHttpUrl(rawUrl)
  if (!parsed) {
    return { mode: "invalid", openUrl: "" }
  }
  const openUrl = parsed.toString()
  const host = parsed.hostname.toLowerCase()
  const hostLabel = host.replace(/^www\./, "")

  if (isDirectVideoUrl(openUrl)) {
    return { mode: "video", openUrl, hostLabel }
  }

  // YouTube: watch?v=, youtu.be/, /shorts/, /live/, /embed/
  if (host.includes("youtube.com")) {
    const watchId = parsed.searchParams.get("v")
    if (parsed.pathname === "/watch" && watchId) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://www.youtube.com/embed/${watchId}`,
        hostLabel,
      }
    }
    const ytMatch = /^\/(?:shorts|live|embed)\/([^/?#]+)/i.exec(parsed.pathname)
    if (ytMatch?.[1]) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://www.youtube.com/embed/${ytMatch[1]}`,
        hostLabel,
      }
    }
  }
  if (host === "youtu.be" && parsed.pathname.length > 1) {
    const id = parsed.pathname.slice(1).split("/")[0]
    if (id) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://www.youtube.com/embed/${id}`,
        hostLabel,
      }
    }
  }

  // Vimeo
  const vimeoMatch =
    host === "player.vimeo.com"
      ? /^\/video\/(\d+)/.exec(parsed.pathname)
      : host.includes("vimeo.com")
        ? /^\/(\d+)/.exec(parsed.pathname)
        : null
  if (vimeoMatch?.[1]) {
    return {
      mode: "embed",
      openUrl,
      embedUrl: `https://player.vimeo.com/video/${vimeoMatch[1]}`,
      hostLabel,
    }
  }

  // Google Drive files
  if (host === "drive.google.com") {
    const driveFileMatch = /^\/file\/d\/([^/]+)/.exec(parsed.pathname)
    const driveId = driveFileMatch?.[1] || parsed.searchParams.get("id")
    if (driveId) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://drive.google.com/file/d/${driveId}/preview`,
        hostLabel,
      }
    }
  }

  // Google Docs / Slides / Sheets
  if (host === "docs.google.com") {
    const gdocMatch =
      /^\/(document|presentation|spreadsheets)\/d\/([^/]+)/.exec(
        parsed.pathname,
      )
    if (gdocMatch?.[1] && gdocMatch[2]) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://docs.google.com/${gdocMatch[1]}/d/${gdocMatch[2]}/preview`,
        hostLabel,
      }
    }
  }

  // Loom
  if (host.includes("loom.com")) {
    const loomMatch = /^\/(?:share|embed)\/([^/?#]+)/.exec(parsed.pathname)
    if (loomMatch?.[1]) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://www.loom.com/embed/${loomMatch[1]}`,
        hostLabel,
      }
    }
  }

  return { mode: "link", openUrl, hostLabel }
}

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
 *  - phone/tablet: the outline folds into one disclosure row, and the three
 *    actions used every lesson (previous / complete / next) sit in a thumb-reach
 *    bar. Prev/next stays visible because removing it forces learners to open
 *    the index after every lesson.
 */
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

  const progressMutation = useMutation({
    mutationFn: async (isCompleted: boolean) => {
      const res =
        await LessonsService.updateLessonProgressApiV1LessonsLessonIdProgressPost(
          {
            path: { lesson_id: lessonId },
            body: { is_completed: isCompleted },
          },
        )
      return res.data
    },
    onSuccess: (data) => {
      showSuccessToast(
        data.is_completed
          ? "Đã đánh dấu hoàn thành bài học!"
          : "Đã bỏ đánh dấu hoàn thành bài học.",
      )
      queryClient.invalidateQueries({ queryKey: ["lessonDetail", lessonId] })
      queryClient.invalidateQueries({ queryKey: ["courseProgress", courseId] })
      queryClient.invalidateQueries({ queryKey: ["studentDashboard"] })
      queryClient.invalidateQueries({ queryKey: ["studentCourses"] })
      queryClient.invalidateQueries({ queryKey: ["studentHistory"] })
    },
    onError: () => {
      showErrorToast("Không thể cập nhật tiến độ bài học.")
    },
  })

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

  const isCompleted = !!lesson.is_completed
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
        ) : (
          <Button
            variant={isCompleted ? "outline" : "default"}
            size="sm"
            onClick={() => progressMutation.mutate(!isCompleted)}
            disabled={progressMutation.isPending}
            className="hidden gap-2 sm:inline-flex"
          >
            {isCompleted ? (
              <>
                <CheckCircle2
                  className="size-4 text-success"
                  aria-hidden="true"
                />
                Đã hoàn thành (nhấn để hoàn tác)
              </>
            ) : (
              <>
                <Circle className="size-4" aria-hidden="true" />
                Đánh dấu hoàn thành
              </>
            )}
          </Button>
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

        {allLessons.length > 0 && (
          <aside className="hidden lg:sticky lg:top-18 lg:block">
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
          </aside>
        )}
      </div>

      {/* Phone action bar: the three actions used on every lesson, within thumb reach */}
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

        {isPureTeacher ? (
          <div className="flex flex-1 justify-center">
            <Badge variant="outline" className="text-xs">
              Chế độ xem giảng viên
            </Badge>
          </div>
        ) : (
          <Button
            variant={isCompleted ? "outline" : "default"}
            onClick={() => progressMutation.mutate(!isCompleted)}
            disabled={progressMutation.isPending}
            className="flex-1 gap-2"
          >
            {isCompleted ? (
              <>
                <CheckCircle2
                  className="size-4 text-success"
                  aria-hidden="true"
                />
                Đã hoàn thành
              </>
            ) : (
              <>
                <Circle className="size-4" aria-hidden="true" />
                Hoàn thành bài
              </>
            )}
          </Button>
        )}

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
