import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useParams } from "@tanstack/react-router"
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Circle,
  Download,
  FileText,
  Layers,
  PlayCircle,
  Video as VideoIcon,
} from "lucide-react"

import { CoursesService, LessonsService } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute(
  "/_layout/courses/$courseId/lessons/$lessonId",
)({
  component: LessonLearningPage,
  head: () => ({
    meta: [
      {
        title: "Lesson Learning - AdaptiveLearn AI",
      },
    ],
  }),
})

function LessonLearningPage() {
  const { courseId, lessonId } = useParams({
    from: "/_layout/courses/$courseId/lessons/$lessonId",
  })
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  // 1. Fetch Lesson Detail (includes videos, documents, and progress)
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
  })

  // 2. Fetch all Course Lessons for Prev/Next sequence navigation
  const { data: lessonsData } = useQuery({
    queryKey: ["courseLessons", courseId],
    queryFn: async () => {
      const res =
        await CoursesService.listCourseLessonsApiV1CoursesCourseIdLessonsGet({
          path: { course_id: courseId },
        })
      return res.data
    },
  })

  // Progress Toggle Mutation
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
          ? "Lesson marked as completed!"
          : "Lesson marked as incomplete.",
      )
      queryClient.invalidateQueries({ queryKey: ["lessonDetail", lessonId] })
      queryClient.invalidateQueries({ queryKey: ["courseProgress", courseId] })
      queryClient.invalidateQueries({ queryKey: ["studentDashboard"] })
      queryClient.invalidateQueries({ queryKey: ["studentCourses"] })
      queryClient.invalidateQueries({ queryKey: ["studentHistory"] })
    },
    onError: () => {
      showErrorToast("Failed to update lesson progress.")
    },
  })

  if (isLoadingLesson) {
    return (
      <div className="space-y-6 animate-pulse max-w-4xl mx-auto">
        <Skeleton className="h-6 w-48" />
        <Skeleton className="h-10 w-3/4" />
        <Skeleton className="h-72 w-full rounded-xl" />
        <Skeleton className="h-40 w-full rounded-xl" />
      </div>
    )
  }

  if (isLessonError || !lesson) {
    return (
      <div className="text-center py-16 space-y-4 max-w-md mx-auto">
        <div className="rounded-full bg-destructive/10 p-4 inline-block text-destructive">
          <BookOpen className="size-8" />
        </div>
        <h2 className="text-xl font-bold">Lesson Unavailable</h2>
        <p className="text-sm text-muted-foreground">
          This lesson could not be loaded or you do not have permission to
          access it.
        </p>
        <Link to="/courses/$courseId" params={{ courseId }}>
          <Button variant="outline" className="gap-2">
            <ArrowLeft className="size-4" />
            Return to Course Syllabus
          </Button>
        </Link>
      </div>
    )
  }

  // Calculate Previous and Next lessons in sequence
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

  return (
    <div className="max-w-4xl mx-auto space-y-8 pb-12">
      {/* Top Breadcrumb & Actions */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <Link
          to="/courses/$courseId"
          params={{ courseId }}
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft className="size-3.5" />
          Back to Course Overview
        </Link>

        {/* Mark Completed Toggle */}
        <Button
          variant={isCompleted ? "secondary" : "default"}
          size="sm"
          onClick={() => progressMutation.mutate(!isCompleted)}
          disabled={progressMutation.isPending}
          className="gap-2 shadow-xs"
        >
          {isCompleted ? (
            <>
              <CheckCircle2 className="size-4 text-emerald-500" />
              Completed (Click to Undo)
            </>
          ) : (
            <>
              <Circle className="size-4" />
              Mark as Complete
            </>
          )}
        </Button>
      </div>

      {/* Lesson Header */}
      <div className="space-y-2 border-b border-border/50 pb-6">
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="text-xs">
            Lesson #{lesson.position}
          </Badge>
          {isCompleted && (
            <Badge className="bg-emerald-500/15 text-emerald-500 border-emerald-500/30 text-xs gap-1">
              <CheckCircle2 className="size-3" /> Completed
            </Badge>
          )}
        </div>
        <h1 className="text-3xl font-extrabold tracking-tight md:text-4xl">
          {lesson.title}
        </h1>
      </div>

      {/* Video Content Section */}
      {videos.length > 0 && (
        <div className="space-y-4">
          <h2 className="text-lg font-bold flex items-center gap-2">
            <VideoIcon className="size-5 text-primary" />
            Video Lecture
          </h2>
          {videos.map((vid) => (
            <Card
              key={vid.id}
              className="overflow-hidden border-border/70 bg-card/60"
            >
              <div className="aspect-video w-full bg-black/80 flex items-center justify-center">
                {vid.storage_path?.includes("http") ? (
                  <iframe
                    src={vid.storage_path}
                    title={vid.title}
                    className="w-full h-full border-0"
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                    allowFullScreen
                  />
                ) : (
                  <div className="text-center p-8 text-muted-foreground space-y-2">
                    <PlayCircle className="size-12 mx-auto text-primary opacity-80" />
                    <p className="text-sm font-medium">{vid.title}</p>
                    <p className="text-xs">
                      Video content player ({vid.storage_path})
                    </p>
                  </div>
                )}
              </div>
              <CardHeader className="py-3 px-4">
                <CardTitle className="text-sm font-semibold">
                  {vid.title}
                </CardTitle>
                {vid.description && (
                  <CardDescription className="text-xs">
                    {vid.description}
                  </CardDescription>
                )}
              </CardHeader>
            </Card>
          ))}
        </div>
      )}

      {/* Text / Notes Content Section */}
      <Card className="border-border/60 bg-card/60 backdrop-blur-xs">
        <CardHeader className="pb-3 border-b border-border/40">
          <CardTitle className="text-base font-bold flex items-center gap-2">
            <FileText className="size-4 text-primary" />
            Lesson Notes & Instructions
          </CardTitle>
        </CardHeader>
        <CardContent className="pt-6">
          {lesson.description ? (
            <div className="prose prose-neutral dark:prose-invert max-w-none text-sm md:text-base leading-relaxed space-y-4 whitespace-pre-line font-sans">
              {lesson.description}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground italic py-4">
              No written notes or instructions attached to this lesson.
            </p>
          )}
        </CardContent>
      </Card>

      {/* Documents / Study Materials Section */}
      {documents.length > 0 && (
        <div className="space-y-4">
          <h2 className="text-lg font-bold flex items-center gap-2">
            <Layers className="size-5 text-primary" />
            Reading Materials & Attachments
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {documents.map((doc) => (
              <Card
                key={doc.id}
                className="border-border/60 bg-card/60 backdrop-blur-xs hover:border-primary/40 transition"
              >
                <CardContent className="p-4 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="flex size-9 items-center justify-center rounded-lg bg-secondary text-primary">
                      <FileText className="size-5" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-xs font-semibold truncate text-foreground">
                        {doc.title}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {doc.mime_type || "Document"}
                        {doc.file_size &&
                          ` • ${(doc.file_size / 1024).toFixed(1)} KB`}
                      </p>
                    </div>
                  </div>
                  <a
                    href={`/api/v1/content/documents/${doc.id}/download`}
                    target="_blank"
                    rel="noreferrer"
                    className="shrink-0"
                  >
                    <Button size="sm" variant="ghost" className="size-8 p-0">
                      <Download className="size-4" />
                    </Button>
                  </a>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Sequential Navigation Footer */}
      <div className="border-t border-border/60 pt-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        {prevLesson ? (
          <Link
            to="/courses/$courseId/lessons/$lessonId"
            params={{ courseId, lessonId: prevLesson.id }}
            className="flex-1 sm:max-w-xs"
          >
            <Button
              variant="outline"
              className="w-full justify-start gap-2 text-left h-auto py-2.5"
            >
              <ArrowLeft className="size-4 shrink-0" />
              <div className="min-w-0 truncate">
                <div className="text-[10px] text-muted-foreground uppercase">
                  Previous Lesson
                </div>
                <div className="text-xs font-medium truncate">
                  {prevLesson.title}
                </div>
              </div>
            </Button>
          </Link>
        ) : (
          <div className="hidden sm:block flex-1 sm:max-w-xs" />
        )}

        <div className="flex items-center justify-center gap-2">
          <Link to="/courses/$courseId" params={{ courseId }}>
            <Button variant="ghost" size="sm" className="text-xs">
              View Syllabus
            </Button>
          </Link>
        </div>

        {nextLesson ? (
          <Link
            to="/courses/$courseId/lessons/$lessonId"
            params={{ courseId, lessonId: nextLesson.id }}
            className="flex-1 sm:max-w-xs"
          >
            <Button
              variant="outline"
              className="w-full justify-end gap-2 text-right h-auto py-2.5"
            >
              <div className="min-w-0 truncate">
                <div className="text-[10px] text-muted-foreground uppercase">
                  Next Lesson
                </div>
                <div className="text-xs font-medium truncate">
                  {nextLesson.title}
                </div>
              </div>
              <ArrowRight className="size-4 shrink-0" />
            </Button>
          </Link>
        ) : (
          <div className="flex-1 sm:max-w-xs text-right">
            <Link to="/courses/$courseId" params={{ courseId }}>
              <Button className="gap-2">
                <CheckCircle2 className="size-4" />
                Finish Course
              </Button>
            </Link>
          </div>
        )}
      </div>
    </div>
  )
}
export default LessonLearningPage
