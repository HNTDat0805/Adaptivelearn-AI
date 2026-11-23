import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  Outlet,
  useChildMatches,
  useParams,
} from "@tanstack/react-router"
import {
  ArrowLeft,
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  FileText,
  GraduationCap,
  Lock,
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
import useAuth from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"

function CourseRouteShell() {
  const childMatches = useChildMatches()
  if (childMatches.length > 0) {
    return <Outlet />
  }
  return <CourseOverviewPage />
}

export const Route = createFileRoute("/_layout/courses/$courseId")({
  component: CourseRouteShell,
  head: () => ({
    meta: [
      {
        title: "Tổng quan Khóa học - AdaptiveLearn AI",
      },
    ],
  }),
})

export function CourseOverviewPage() {
  const { courseId = "" } = useParams({ strict: false }) as {
    courseId?: string
  }
  const queryClient = useQueryClient()
  const { user, isAdmin } = useAuth()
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

  // 2. Fetch Course Classes (available cohorts + membership check)
  const { data: classesData, isLoading: isLoadingClasses } = useQuery({
    queryKey: ["courseClasses", courseId],
    queryFn: async () => {
      const res =
        await CoursesService.listCourseClassesApiV1CoursesCourseIdClassesGet({
          path: { course_id: courseId },
        })
      return res.data
    },
  })

  // 3. Fetch Student's My Enrollments
  const { data: myEnrollmentsData, isLoading: isLoadingEnrollments } = useQuery(
    {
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
    },
  )

  const availableClasses: ClassResponse[] = classesData?.items || []
  const openClasses = availableClasses.filter(
    (c: ClassResponse) => c.status === "PUBLISHED",
  )
  const myEnrollments: EnrollmentResponse[] = myEnrollmentsData?.items || []

  const classIdsInCourse = new Set(
    availableClasses.map((c: ClassResponse) => c.id),
  )
  const activeEnrollment = myEnrollments.find((e: EnrollmentResponse) =>
    classIdsInCourse.has(e.class_id),
  )
  const isEnrolled = !!activeEnrollment
  const isCreator = Boolean(user?.id && course?.creator_id === user.id)
  const canViewSyllabus =
    Boolean(course) && (isAdmin || isCreator || isEnrolled)

  // 4. Fetch Course Lessons only when viewer is authorized (enrolled / creator / ADMIN)
  const { data: lessonsData, isLoading: isLoadingLessons } = useQuery({
    queryKey: ["courseLessons", courseId],
    enabled: Boolean(courseId) && canViewSyllabus,
    retry: false,
    queryFn: async () => {
      const res =
        await CoursesService.listCourseLessonsApiV1CoursesCourseIdLessonsGet({
          path: { course_id: courseId },
        })
      return res.data
    },
  })

  // 5. Fetch Course Progress only for enrolled students
  const { data: progress } = useQuery({
    queryKey: ["courseProgress", courseId],
    enabled: Boolean(courseId) && isEnrolled,
    retry: false,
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

  // 6. Fetch Course Assessments
  const { data: assessmentsData } = useQuery({
    queryKey: ["courseAssessments", courseId],
    queryFn: async () => {
      const res = await AssessmentsService.listAssessmentsApiV1AssessmentsGet({
        query: { course_id: courseId },
      })
      return res.data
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
      showSuccessToast("Tham gia lớp học thành công!")
      queryClient.invalidateQueries({ queryKey: ["availableClasses"] })
      queryClient.invalidateQueries({ queryKey: ["courseClasses", courseId] })
      queryClient.invalidateQueries({ queryKey: ["myEnrollments"] })
      queryClient.invalidateQueries({ queryKey: ["studentCourses"] })
      queryClient.invalidateQueries({ queryKey: ["studentDashboard"] })
      queryClient.invalidateQueries({ queryKey: ["courseLessons", courseId] })
      queryClient.invalidateQueries({ queryKey: ["courseProgress", courseId] })
    },
    onError: (err: any) => {
      showErrorToast(
        err?.body?.error?.message ||
          err?.response?.data?.error?.message ||
          err?.response?.data?.detail ||
          "Không thể đăng ký vào lớp học.",
      )
    },
  })

  if (isLoadingCourse) {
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
        <h2 className="text-xl font-bold">Không tìm thấy khóa học</h2>
        <p className="text-sm text-muted-foreground">
          Khóa học bạn yêu cầu không tồn tại hoặc bạn không có quyền xem nội
          dung này.
        </p>
        <Link to="/courses">
          <Button variant="outline" className="gap-2">
            <ArrowLeft className="size-4" />
            Quay lại danh sách khóa học
          </Button>
        </Link>
      </div>
    )
  }

  const lessons: LessonResponse[] = lessonsData?.items || []
  const assessments: StudentAssessmentResponse[] = assessmentsData?.items || []

  // Map completed lesson ids directly from backend progress payload
  const completedLessonIds = new Set(progress?.completed_lesson_ids ?? [])

  const progressPercent = progress?.progress_percentage ?? 0
  const completedCount = progress?.completed_lessons ?? completedLessonIds.size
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
          Quay lại tất cả khóa học
        </Link>
      </div>

      {/* Course Hero Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-border/70 bg-card/60 p-6 md:p-8 backdrop-blur-sm shadow-xs">
        <div className="flex flex-col gap-6 md:flex-row md:items-start md:justify-between">
          <div className="space-y-3 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline" className="text-xs">
                {course.slug || "Khóa học"}
              </Badge>
              <Badge variant="secondary" className="text-xs">
                {course.status}
              </Badge>
              {isEnrolled && (
                <Badge
                  variant="outline"
                  className="bg-success/12 text-success border-success/30 text-xs gap-1"
                >
                  <CheckCircle2 className="size-3" aria-hidden="true" /> Đã đăng
                  ký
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
              isLoadingLessons ? (
                <Skeleton className="h-9 w-full rounded-md" />
              ) : firstIncompleteLesson ? (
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
                      ? "Tiếp tục học"
                      : "Bắt đầu bài đầu tiên"}
                  </Button>
                </Link>
              ) : (
                <Button disabled className="w-full gap-2">
                  <CheckCircle2 className="size-4" />
                  Chưa có bài học để bắt đầu
                </Button>
              )
            ) : openClasses.length > 0 ? (
              <Button
                onClick={() => enrollMutation.mutate(openClasses[0].id)}
                disabled={enrollMutation.isPending}
                className="w-full gap-2 font-semibold"
              >
                <GraduationCap className="size-4" />
                {enrollMutation.isPending
                  ? "Đang tham gia..."
                  : `Tham gia: ${openClasses[0].name}`}
              </Button>
            ) : (
              <Button disabled variant="outline" className="w-full">
                Chưa có lớp học mở
              </Button>
            )}
          </div>
        </div>

        {/* Progress bar if enrolled */}
        {isEnrolled && (
          <div className="mt-8 pt-6 border-t border-border/50 space-y-2">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span className="font-medium text-foreground">
                Tiến độ hoàn thành tổng thể
              </span>
              <span className="font-bold text-foreground">
                {progressPercent}% ({completedCount}/{totalLessons} bài học)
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
              Đề cương Khóa học
              {canViewSyllabus && !isLoadingLessons
                ? ` (${lessons.length} Bài học)`
                : ""}
            </h2>
          </div>

          {!canViewSyllabus ? (
            isLoadingClasses || isLoadingEnrollments ? (
              <div className="space-y-3">
                <Skeleton className="h-16 w-full rounded-lg" />
                <Skeleton className="h-16 w-full rounded-lg" />
              </div>
            ) : (
              <Card className="border-dashed p-8 text-center">
                <CardContent className="space-y-3 pt-4">
                  <Lock className="size-8 text-muted-foreground mx-auto" />
                  <p className="text-sm font-medium">
                    Tham gia lớp học để mở khóa đề cương và bài giảng
                  </p>
                  <p className="text-xs text-muted-foreground max-w-md mx-auto">
                    Vui lòng chọn một lớp học đang mở trong mục Danh sách Lớp
                    học để bắt đầu học tập và theo dõi tiến độ.
                  </p>
                  {openClasses.length > 0 && (
                    <Button
                      size="sm"
                      className="gap-1.5"
                      disabled={enrollMutation.isPending}
                      onClick={() => enrollMutation.mutate(openClasses[0].id)}
                    >
                      <GraduationCap className="size-4" />
                      {enrollMutation.isPending
                        ? "Đang tham gia..."
                        : `Tham gia ngay: ${openClasses[0].name}`}
                    </Button>
                  )}
                </CardContent>
              </Card>
            )
          ) : isLoadingLessons ? (
            <div className="space-y-3">
              <Skeleton className="h-16 w-full rounded-lg" />
              <Skeleton className="h-16 w-full rounded-lg" />
              <Skeleton className="h-16 w-full rounded-lg" />
            </div>
          ) : lessons.length === 0 ? (
            <Card className="border-dashed p-8 text-center">
              <CardContent className="space-y-2 pt-4">
                <FileText className="size-8 text-muted-foreground mx-auto" />
                <p className="text-sm font-medium">
                  Chưa có bài học nào được xuất bản
                </p>
                <p className="text-xs text-muted-foreground">
                  Khóa học hiện chưa có bài giảng hoặc tài liệu học tập nào.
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
                            <div className="flex size-8 items-center justify-center rounded-full bg-success/15 text-success">
                              <CheckCircle2
                                className="size-5"
                                aria-hidden="true"
                              />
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
                            <span>Bài học #{lesson.position}</span>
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
                          {isCompleted ? "Ôn lại" : "Bắt đầu"}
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
                <Award className="size-4 text-brand-amber" aria-hidden="true" />
                Bài kiểm tra &amp; Trắc nghiệm
              </CardTitle>
              <CardDescription className="text-xs">
                Các bài đánh giá gắn với khóa học này
              </CardDescription>
            </CardHeader>

            <CardContent className="p-4 space-y-3">
              {assessments.length === 0 ? (
                <p className="text-xs text-muted-foreground text-center py-4">
                  Chưa có bài kiểm tra nào cho khóa học này.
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
                            {ass.time_limit_minutes} phút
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
                            Làm bài kiểm tra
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
                  Lớp học của bạn
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs text-muted-foreground">
                <p>
                  Lớp đã tham gia:{" "}
                  <span className="font-semibold text-foreground">
                    {availableClasses.find(
                      (c: ClassResponse) => c.id === activeEnrollment.class_id,
                    )?.name || "Lớp học hiện tại"}
                  </span>
                </p>
                <p>
                  Trạng thái:{" "}
                  <Badge
                    variant="outline"
                    className="text-[10px] text-success bg-success/12 border-success/25"
                  >
                    {activeEnrollment.status === "ACTIVE"
                      ? "ĐANG HOẠT ĐỘNG"
                      : activeEnrollment.status}
                  </Badge>
                </p>
              </CardContent>
            </Card>
          )}

          {/* Available Open Classes in this Course */}
          <Card className="border-border/70 bg-card/50">
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-bold flex items-center gap-2">
                <GraduationCap className="size-4 text-primary" />
                Danh sách Lớp học ({availableClasses.length})
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {availableClasses.length === 0 ? (
                <p className="text-muted-foreground">
                  Khóa học này chưa có lớp nào đang mở ghi danh.
                </p>
              ) : (
                availableClasses.map((cls: ClassResponse) => {
                  const isMember = myEnrollments.some(
                    (e: EnrollmentResponse) => e.class_id === cls.id,
                  )
                  return (
                    <div
                      key={cls.id}
                      className="rounded-lg border border-border/60 p-3 space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-foreground">
                          {cls.name}
                        </span>
                        <Badge variant="outline" className="text-[10px]">
                          {cls.status === "PUBLISHED" ? "ĐANG MỞ" : cls.status}
                        </Badge>
                      </div>
                      {cls.description && (
                        <p className="text-[11px] text-muted-foreground">
                          {cls.description}
                        </p>
                      )}
                      {isMember ? (
                        <Badge
                          variant="outline"
                          className="text-[10px] text-success bg-success/12 border-success/25"
                        >
                          Đã tham gia lớp này
                        </Badge>
                      ) : cls.status === "PUBLISHED" ? (
                        <Button
                          size="sm"
                          className="w-full h-7 text-xs gap-1.5"
                          disabled={enrollMutation.isPending}
                          onClick={() => enrollMutation.mutate(cls.id)}
                        >
                          <GraduationCap className="size-3.5" />
                          Tham gia lớp học
                        </Button>
                      ) : null}
                    </div>
                  )
                })
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
export default CourseOverviewPage
