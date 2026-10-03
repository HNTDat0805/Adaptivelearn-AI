import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useParams } from "@tanstack/react-router"
import {
  ArrowLeft,
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  FileText,
  GraduationCap,
  PlayCircle,
  Users,
} from "lucide-react"

import {
  AssessmentsService,
  ClassesService,
  type ClassResponse,
  CoursesService,
  type EnrollmentResponse,
  type LessonResponse,
  type StudentAssessmentResponse,
} from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute("/_layout/courses/$courseId")({
  component: CourseOverviewPage,
  head: () => ({
    meta: [
      {
        title: "Course Overview - AdaptiveLearn AI",
      },
    ],
  }),
})

function CourseOverviewPage() {
  const { courseId } = useParams({ from: "/_layout/courses/$courseId" })
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  // 1. Fetch Course details
  const {
    data: course,
    isLoading: isLoadingCourse,
    isError: isCourseError,
  } = useQuery({
    queryKey: ["course", courseId],
    queryFn: async () => {
      const res = await CoursesService.getCourseApiV1CoursesCourseIdGet({
        path: { course_id: courseId },
      })
      return res.data
    },
  })

  // 2. Fetch Course Lessons
  const { data: lessonsData, isLoading: isLoadingLessons } = useQuery({
    queryKey: ["courseLessons", courseId],
    queryFn: async () => {
      const res =
        await CoursesService.listCourseLessonsApiV1CoursesCourseIdLessonsGet({
          path: { course_id: courseId },
        })
      return res.data
    },
  })

  // 3. Fetch Course Progress
  const { data: progress } = useQuery({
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
  })

  // 4. Fetch Course Assessments
  const { data: assessmentsData } = useQuery({
    queryKey: ["courseAssessments", courseId],
    queryFn: async () => {
      const res = await AssessmentsService.listAssessmentsApiV1AssessmentsGet({
        query: { course_id: courseId },
      })
      return res.data
    },
  })

  // 5. Fetch Course Classes (for cohort check)
  const { data: classesData } = useQuery({
    queryKey: ["courseClasses", courseId],
    queryFn: async () => {
      const res =
        await CoursesService.listCourseClassesApiV1CoursesCourseIdClassesGet({
          path: { course_id: courseId },
        })
      return res.data
    },
  })

  // 6. Fetch Student's My Enrollments
  const { data: myEnrollmentsData } = useQuery({
    queryKey: ["myEnrollments"],
    queryFn: async () => {
      try {
        const res =
          await ClassesService.listMyEnrollmentsApiV1ClassesEnrollmentsMeGet({
            query: { status: "ACTIVE" },
          })
        return res.data
      } catch {
        return { items: [], total: 0 }
      }
    },
  })

  // Enroll mutation
  const enrollMutation = useMutation({
    mutationFn: async (classId: string) => {
      return await ClassesService.enrollStudentApiV1ClassesClassIdEnrollmentsPost(
        {
          path: { class_id: classId },
          body: {},
        },
      )
    },
    onSuccess: () => {
      showSuccessToast("Successfully enrolled in class cohort!")
      queryClient.invalidateQueries({ queryKey: ["myEnrollments"] })
      queryClient.invalidateQueries({ queryKey: ["studentCourses"] })
      queryClient.invalidateQueries({ queryKey: ["studentDashboard"] })
      queryClient.invalidateQueries({ queryKey: ["courseProgress", courseId] })
    },
    onError: (err: any) => {
      showErrorToast(
        err?.response?.data?.detail || "Failed to enroll in class.",
      )
    },
  })

  if (isLoadingCourse || isLoadingLessons) {
    return (
      <div className="space-y-6 animate-pulse">
        <Skeleton className="h-6 w-32" />
        <Skeleton className="h-24 w-full rounded-xl" />
        <Skeleton className="h-32 w-full rounded-xl" />
        <div className="space-y-3">
          <Skeleton className="h-16 w-full rounded-lg" />
          <Skeleton className="h-16 w-full rounded-lg" />
          <Skeleton className="h-16 w-full rounded-lg" />
        </div>
      </div>
    )
  }

  if (isCourseError || !course) {
    return (
      <div className="text-center py-16 space-y-4">
        <div className="rounded-full bg-destructive/10 p-4 inline-block text-destructive">
          <BookOpen className="size-8" />
        </div>
        <h2 className="text-xl font-bold">Course Not Found</h2>
        <p className="text-sm text-muted-foreground">
          The requested course could not be located or you lack permissions to
          view it.
        </p>
        <Link to="/courses">
          <Button variant="outline" className="gap-2">
            <ArrowLeft className="size-4" />
            Back to Courses
          </Button>
        </Link>
      </div>
    )
  }

  const lessons: LessonResponse[] = lessonsData?.items || []
  const assessments: StudentAssessmentResponse[] = assessmentsData?.items || []
  const availableClasses: ClassResponse[] = classesData?.items || []
  const myEnrollments: EnrollmentResponse[] = myEnrollmentsData?.items || []

  // Check if student is enrolled in any class of this course
  const classIdsInCourse = new Set(
    availableClasses.map((c: ClassResponse) => c.id),
  )
  const activeEnrollment = myEnrollments.find((e: EnrollmentResponse) =>
    classIdsInCourse.has(e.class_id),
  )
  const isEnrolled = !!activeEnrollment

  // Map completed lesson ids for quick lookup
  const completedLessonIds = new Set(
    (progress?.completed_lessons
      ? lessons.slice(0, progress.completed_lessons)
      : []
    ).map((l: LessonResponse) => l.id),
  )

  const progressPercent = progress?.progress_percentage ?? 0
  const completedCount = progress?.completed_lessons ?? 0
  const totalLessons = lessons.length

  // First incomplete lesson for quick start
  const firstIncompleteLesson =
    lessons.find((l: LessonResponse) => !completedLessonIds.has(l.id)) ||
    lessons[0]

  return (
    <div className="space-y-8">
      {/* Navigation Breadcrumb */}
      <div>
        <Link
          to="/courses"
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft className="size-3.5" />
          Back to all courses
        </Link>
      </div>

      {/* Course Hero Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-border/70 bg-card/60 p-6 md:p-8 backdrop-blur-sm shadow-xs">
        <div className="flex flex-col gap-6 md:flex-row md:items-start md:justify-between">
          <div className="space-y-3 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline" className="text-xs">
                {course.slug || "Course"}
              </Badge>
              <Badge variant="secondary" className="text-xs">
                {course.status}
              </Badge>
              {isEnrolled && (
                <Badge className="bg-emerald-500/15 text-emerald-500 border-emerald-500/30 text-xs gap-1">
                  <CheckCircle2 className="size-3" /> Enrolled
                </Badge>
              )}
            </div>

            <h1 className="text-3xl font-extrabold tracking-tight md:text-4xl">
              {course.title}
            </h1>

            {course.description && (
              <p className="text-sm text-muted-foreground leading-relaxed">
                {course.description}
              </p>
            )}
          </div>

          {/* Quick CTA */}
          <div className="shrink-0 flex flex-col gap-3 sm:w-60">
            {isEnrolled ? (
              firstIncompleteLesson ? (
                <Link
                  to="/courses/$courseId/lessons/$lessonId"
                  params={{
                    courseId: course.id,
                    lessonId: firstIncompleteLesson.id,
                  }}
                  className="w-full"
                >
                  <Button className="w-full gap-2 shadow-sm font-semibold">
                    <PlayCircle className="size-4" />
                    {completedCount > 0
                      ? "Resume Learning"
                      : "Start First Lesson"}
                  </Button>
                </Link>
              ) : (
                <Button disabled className="w-full gap-2">
                  <CheckCircle2 className="size-4" />
                  Course Completed
                </Button>
              )
            ) : availableClasses.length > 0 ? (
              <Button
                onClick={() => enrollMutation.mutate(availableClasses[0].id)}
                disabled={enrollMutation.isPending}
                className="w-full gap-2 font-semibold"
              >
                <GraduationCap className="size-4" />
                {enrollMutation.isPending ? "Enrolling..." : "Enroll in Class"}
              </Button>
            ) : (
              <Button disabled variant="outline" className="w-full">
                No Cohorts Available
              </Button>
            )}
          </div>
        </div>

        {/* Progress bar if enrolled */}
        {isEnrolled && (
          <div className="mt-8 pt-6 border-t border-border/50 space-y-2">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span className="font-medium text-foreground">
                Overall Course Completion
              </span>
              <span className="font-bold text-foreground">
                {progressPercent}% ({completedCount}/{totalLessons} lessons)
              </span>
            </div>
            <Progress value={progressPercent} className="h-2.5" />
          </div>
        )}
      </div>

      {/* Main Content Sections: Syllabus & Assessments */}
      <div className="grid gap-8 lg:grid-cols-3">
        {/* Left 2 Cols: Syllabus Lessons */}
        <div className="space-y-4 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold tracking-tight flex items-center gap-2">
              <BookOpen className="size-5 text-primary" />
              Course Syllabus ({lessons.length} Lessons)
            </h2>
          </div>

          {lessons.length === 0 ? (
            <Card className="border-dashed p-8 text-center">
              <CardContent className="space-y-2 pt-4">
                <FileText className="size-8 text-muted-foreground mx-auto" />
                <p className="text-sm font-medium">No lessons published yet</p>
                <p className="text-xs text-muted-foreground">
                  The instructor has not added learning material to this course
                  yet.
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-3">
              {lessons.map((lesson: LessonResponse, idx: number) => {
                const isCompleted = completedLessonIds.has(lesson.id)

                return (
                  <Card
                    key={lesson.id}
                    className="border-border/60 bg-card/60 backdrop-blur-xs transition hover:border-primary/40 hover:shadow-xs"
                  >
                    <div className="p-4 flex items-center justify-between gap-4">
                      <div className="flex items-center gap-3.5 min-w-0">
                        {/* Status Icon */}
                        <div className="shrink-0">
                          {isCompleted ? (
                            <div className="flex size-8 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-500">
                              <CheckCircle2 className="size-5" />
                            </div>
                          ) : (
                            <div className="flex size-8 items-center justify-center rounded-full bg-secondary text-xs font-bold text-muted-foreground">
                              {idx + 1}
                            </div>
                          )}
                        </div>

                        {/* Title and details */}
                        <div className="min-w-0">
                          <Link
                            to="/courses/$courseId/lessons/$lessonId"
                            params={{
                              courseId: course.id,
                              lessonId: lesson.id,
                            }}
                            className="text-sm font-semibold hover:underline line-clamp-1 text-foreground"
                          >
                            {lesson.title}
                          </Link>
                          <div className="flex items-center gap-3 text-xs text-muted-foreground mt-0.5">
                            <span>Lesson #{lesson.position}</span>
                            <span>•</span>
                            <span>{lesson.status}</span>
                          </div>
                        </div>
                      </div>

                      {/* Action */}
                      <Link
                        to="/courses/$courseId/lessons/$lessonId"
                        params={{
                          courseId: course.id,
                          lessonId: lesson.id,
                        }}
                        className="shrink-0"
                      >
                        <Button
                          variant={isCompleted ? "outline" : "secondary"}
                          size="sm"
                          className="gap-1.5"
                        >
                          {isCompleted ? "Review" : "Start"}
                          <ArrowRight className="size-3.5" />
                        </Button>
                      </Link>
                    </div>
                  </Card>
                )
              })}
            </div>
          )}
        </div>

        {/* Right 1 Col: Course Assessments & Class Cohort */}
        <div className="space-y-6">
          {/* Assessments Card */}
          <Card className="border-border/70 bg-card/60">
            <CardHeader className="pb-3 border-b border-border/40">
              <CardTitle className="text-base font-bold flex items-center gap-2">
                <Award className="size-4 text-amber-500" />
                Assessments & Quizzes
              </CardTitle>
              <CardDescription className="text-xs">
                Evaluations linked to this course
              </CardDescription>
            </CardHeader>

            <CardContent className="p-4 space-y-3">
              {assessments.length === 0 ? (
                <p className="text-xs text-muted-foreground text-center py-4">
                  No assessments scheduled for this course.
                </p>
              ) : (
                <div className="space-y-3">
                  {assessments.map((ass: StudentAssessmentResponse) => (
                    <div
                      key={ass.id}
                      className="p-3 rounded-lg border border-border/50 bg-secondary/30 space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Badge
                          variant="outline"
                          className="text-[10px] font-semibold"
                        >
                          {ass.assessment_type}
                        </Badge>
                        {ass.time_limit_minutes && (
                          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
                            <Clock className="size-3" />
                            {ass.time_limit_minutes}m
                          </span>
                        )}
                      </div>
                      <h4 className="text-xs font-bold line-clamp-1">
                        {ass.title}
                      </h4>
                      {ass.description && (
                        <p className="text-[11px] text-muted-foreground line-clamp-2">
                          {ass.description}
                        </p>
                      )}
                      <div className="pt-1">
                        <Link
                          to="/assessments/$assessmentId"
                          params={{ assessmentId: ass.id }}
                          className="w-full"
                        >
                          <Button
                            size="sm"
                            variant="default"
                            className="w-full text-xs h-7"
                          >
                            Take Assessment
                          </Button>
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Active Class Cohort info */}
          {activeEnrollment && (
            <Card className="border-border/70 bg-card/50">
              <CardHeader className="pb-3">
                <CardTitle className="text-sm font-bold flex items-center gap-2">
                  <Users className="size-4 text-primary" />
                  Your Cohort
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs text-muted-foreground">
                <p>
                  Enrolled Class:{" "}
                  <span className="font-semibold text-foreground">
                    {availableClasses.find(
                      (c: ClassResponse) => c.id === activeEnrollment.class_id,
                    )?.name || "Active Cohort"}
                  </span>
                </p>
                <p>
                  Status:{" "}
                  <Badge
                    variant="secondary"
                    className="text-[10px] text-emerald-500 bg-emerald-500/10"
                  >
                    {activeEnrollment.status}
                  </Badge>
                </p>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
export default CourseOverviewPage
