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
  Camera,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FileText,
  GraduationCap,
  Lock,
  PlayCircle,
  ShieldAlert,
  Users,
  Video,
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
import { ClassroomService } from "@/client/classroomService"
import {
  EmptyStateCard,
  MasteryIndicator,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { getAssessmentTypeLabel } from "@/components/Student/StudentAssessmentCard"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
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

  // 2. Fetch Course Classes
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

  // 4. Fetch Course Lessons only when viewer is authorized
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

  // 7. Fetch Online Classroom Sessions for enrolled class
  const { data: classroomSessionsData } = useQuery({
    queryKey: ["classroomSessions", "course", activeEnrollment?.class_id],
    enabled: Boolean(isEnrolled && activeEnrollment?.class_id),
    queryFn: () =>
      ClassroomService.listSessions({
        classId: activeEnrollment?.class_id,
        scope: "student",
      }),
  })
  const activeOrUpcomingClassrooms = (
    classroomSessionsData?.items ?? []
  ).filter(
    (s) =>
      s.status === "LIVE" || s.status === "LOBBY" || s.status === "SCHEDULED",
  )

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
      <div className="space-y-6">
        <Skeleton className="h-5 w-36" />
        <Skeleton className="h-44 w-full rounded-xl" />
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2 space-y-3">
            <Skeleton className="h-16 w-full rounded-xl" />
            <Skeleton className="h-16 w-full rounded-xl" />
            <Skeleton className="h-16 w-full rounded-xl" />
          </div>
          <Skeleton className="h-64 w-full rounded-xl" />
        </div>
      </div>
    )
  }

  if (isCourseError || !course) {
    return (
      <Card className="max-w-lg mx-auto">
        <EmptyStateCard
          icon={BookOpen}
          title="Không tìm thấy khóa học"
          description="Khóa học bạn yêu cầu không tồn tại hoặc bạn chưa có quyền xem nội dung này."
          action={
            <Link to="/courses">
              <Button variant="outline" size="sm" className="gap-1.5">
                <ArrowLeft className="size-4" aria-hidden="true" />
                Quay lại danh sách khóa học
              </Button>
            </Link>
          }
        />
      </Card>
    )
  }

  const lessons: LessonResponse[] = lessonsData?.items || []
  const assessments: StudentAssessmentResponse[] = assessmentsData?.items || []
  const completedLessonIds = new Set(progress?.completed_lesson_ids ?? [])
  const progressPercent = progress?.progress_percentage ?? 0
  const completedCount = progress?.completed_lessons ?? completedLessonIds.size
  const totalLessons = lessons.length

  const firstIncompleteLesson =
    lessons.find((l: LessonResponse) => !completedLessonIds.has(l.id)) ||
    lessons[0]

  const enrolledClassName = activeEnrollment
    ? availableClasses.find((c) => c.id === activeEnrollment.class_id)?.name
    : undefined

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/courses"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft className="size-3.5" aria-hidden="true" />
          Quay lại khóa học &amp; lớp học
        </Link>
      </div>

      {/* Course Overview Card */}
      <Card className="p-6">
        <div className="flex flex-col gap-5 md:flex-row md:items-start md:justify-between">
          <div className="space-y-2.5 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              {enrolledClassName && (
                <Badge
                  variant="secondary"
                  className="text-xs font-medium text-primary"
                >
                  {enrolledClassName}
                </Badge>
              )}
              {isEnrolled && (
                <Badge
                  variant="outline"
                  className="bg-success/10 text-success border-success/25 text-xs gap-1"
                >
                  <CheckCircle2 className="size-3" aria-hidden="true" /> Đã tham
                  gia
                </Badge>
              )}
              {course.status === "DRAFT" && (
                <Badge
                  variant="outline"
                  className="text-xs border-warning/35 text-warning bg-warning/10"
                >
                  Bản nháp
                </Badge>
              )}
            </div>

            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
              {course.title}
            </h1>

            {course.description && (
              <p className="text-sm text-muted-foreground leading-relaxed">
                {course.description}
              </p>
            )}
          </div>

          <div className="shrink-0 flex flex-col gap-2 sm:w-56">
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
                  <Button className="w-full gap-2 font-medium">
                    <PlayCircle className="size-4" aria-hidden="true" />
                    {completedCount > 0
                      ? "Tiếp tục học"
                      : "Bắt đầu bài đầu tiên"}
                  </Button>
                </Link>
              ) : (
                <Button disabled variant="outline" className="w-full gap-2">
                  Chưa có bài học
                </Button>
              )
            ) : openClasses.length > 0 ? (
              <Button
                onClick={() => enrollMutation.mutate(openClasses[0].id)}
                disabled={enrollMutation.isPending}
                className="w-full gap-2 font-medium"
              >
                <GraduationCap className="size-4" aria-hidden="true" />
                {enrollMutation.isPending
                  ? "Đang tham gia..."
                  : `Tham gia: ${openClasses[0].name}`}
              </Button>
            ) : (
              <Button disabled variant="outline" className="w-full">
                Chưa có lớp học mở
              </Button>
            )}
            {assessments.length > 0 && (
              <a href="#course-assessments" className="w-full">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="w-full gap-1.5 text-xs bg-surface"
                >
                  <ClipboardCheck
                    className="size-3.5 text-primary"
                    aria-hidden="true"
                  />
                  Bài kiểm tra ({assessments.length})
                </Button>
              </a>
            )}
          </div>
        </div>

        {isEnrolled && (
          <div className="mt-5 pt-4 border-t border-border/70">
            <MasteryIndicator
              label="Tiến độ hoàn thành khóa học"
              value={progressPercent}
              tone={progressPercent === 100 ? "success" : "learning"}
              meta={`${completedCount}/${totalLessons} bài học`}
            />
          </div>
        )}
      </Card>

      {/* Main Content Grid: Syllabus & Assessments / Cohort */}
      {isEnrolled && activeOrUpcomingClassrooms.length > 0 && (
        <Card className="p-4 border-primary/25 bg-primary-soft/35 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Video className="size-4 text-primary" aria-hidden="true" />
            Phòng học trực tuyến lớp của bạn
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {activeOrUpcomingClassrooms.map((room) => (
              <div
                key={room.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface p-3"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={room.status === "LIVE" ? "default" : "secondary"}
                      className="text-[10px]"
                    >
                      {room.status === "LIVE"
                        ? "Đang diễn ra"
                        : room.status === "LOBBY"
                          ? "Phòng chờ mở"
                          : "Sắp diễn ra"}
                    </Badge>
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {room.room_code}
                    </span>
                  </div>
                  <p className="text-sm font-medium text-foreground truncate">
                    {room.title}
                  </p>
                </div>
                <Link
                  to="/classroom/$sessionId"
                  params={{ sessionId: room.id }}
                >
                  <Button size="sm" className="gap-1.5 text-xs">
                    <Video className="size-3.5" aria-hidden="true" />
                    Vào phòng học
                  </Button>
                </Link>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left 2 Cols: Syllabus */}
        <div className="space-y-3 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold tracking-tight text-foreground">
              Đề cương bài học
              {canViewSyllabus && !isLoadingLessons
                ? ` (${lessons.length})`
                : ""}
            </h2>
          </div>

          {!canViewSyllabus ? (
            isLoadingClasses || isLoadingEnrollments ? (
              <div className="space-y-2.5">
                <Skeleton className="h-16 w-full rounded-xl" />
                <Skeleton className="h-16 w-full rounded-xl" />
              </div>
            ) : (
              <Card className="border-dashed">
                <EmptyStateCard
                  icon={Lock}
                  title="Tham gia lớp học để mở khóa đề cương và bài giảng"
                  description="Ghi danh một lớp đang mở để học toàn bộ giáo trình, tải tài liệu và theo dõi tiến độ."
                  action={
                    openClasses.length > 0 && (
                      <Button
                        size="sm"
                        className="gap-1.5"
                        disabled={enrollMutation.isPending}
                        onClick={() => enrollMutation.mutate(openClasses[0].id)}
                      >
                        <GraduationCap className="size-4" aria-hidden="true" />
                        {enrollMutation.isPending
                          ? "Đang tham gia..."
                          : `Tham gia ngay: ${openClasses[0].name}`}
                      </Button>
                    )
                  }
                />
              </Card>
            )
          ) : isLoadingLessons ? (
            <div className="space-y-2.5">
              <Skeleton className="h-16 w-full rounded-xl" />
              <Skeleton className="h-16 w-full rounded-xl" />
              <Skeleton className="h-16 w-full rounded-xl" />
            </div>
          ) : lessons.length === 0 ? (
            <Card className="border-dashed">
              <EmptyStateCard
                icon={FileText}
                title="Chưa có bài học nào"
                description="Khóa học hiện chưa có bài giảng hoặc tài liệu học tập."
              />
            </Card>
          ) : (
            <Card className="py-0 divide-y divide-border overflow-hidden">
              {lessons.map((lesson: LessonResponse, idx: number) => {
                const isCompleted = completedLessonIds.has(lesson.id)

                return (
                  <div
                    key={lesson.id}
                    className="p-4 flex items-center justify-between gap-4 hover:bg-muted/35 transition-colors"
                  >
                    <div className="flex items-center gap-3.5 min-w-0">
                      <div className="shrink-0">
                        {isCompleted ? (
                          <div className="flex size-8 items-center justify-center rounded-full bg-success/15 text-success">
                            <CheckCircle2
                              className="size-4.5"
                              aria-hidden="true"
                            />
                          </div>
                        ) : (
                          <div className="flex size-8 items-center justify-center rounded-full bg-muted text-xs font-semibold text-muted-foreground">
                            {idx + 1}
                          </div>
                        )}
                      </div>

                      <div className="min-w-0">
                        <Link
                          to="/courses/$courseId/lessons/$lessonId"
                          params={{
                            courseId: course.id,
                            lessonId: lesson.id,
                          }}
                          className="text-sm font-semibold hover:text-primary transition-colors line-clamp-1 text-foreground"
                        >
                          {lesson.title}
                        </Link>
                        {lesson.description && (
                          <p className="text-xs text-muted-foreground line-clamp-1 mt-0.5">
                            {lesson.description}
                          </p>
                        )}
                      </div>
                    </div>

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
                        className="gap-1.5 text-xs h-8"
                      >
                        {isCompleted ? "Ôn lại" : "Bắt đầu"}
                        <ArrowRight className="size-3.5" aria-hidden="true" />
                      </Button>
                    </Link>
                  </div>
                )
              })}
            </Card>
          )}
        </div>

        {/* Right 1 Col: Assessments & Classes */}
        <div className="space-y-5">
          {/* Course Assessments */}
          <Card
            id="course-assessments"
            data-testid="course-assessments-panel"
            className="py-0 gap-0 overflow-hidden"
          >
            <CardHeader className="px-4 py-3.5 border-b border-border/70">
              <CardTitle className="text-sm font-semibold flex items-center gap-2">
                <Award className="size-4 text-primary" aria-hidden="true" />
                Bài kiểm tra ({assessments.length})
              </CardTitle>
            </CardHeader>

            <CardContent className="p-0">
              {assessments.length === 0 ? (
                <p className="text-xs text-muted-foreground text-center py-6 px-4">
                  {isEnrolled
                    ? "Chưa có bài kiểm tra nào được giảng viên xuất bản cho khóa học này."
                    : "Chưa có bài kiểm tra cho khóa học này."}
                </p>
              ) : (
                <div className="divide-y divide-border">
                  {assessments.map((ass: StudentAssessmentResponse) => {
                    const requiresCam = Boolean(
                      ass.require_camera || ass.assessment_type === "EXAM",
                    )
                    const preventsTab = Boolean(
                      ass.prevent_tab_switch || ass.assessment_type === "EXAM",
                    )
                    return (
                      <div key={ass.id} className="p-4 space-y-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                          <Badge
                            variant="outline"
                            className="text-[10px] font-semibold text-primary border-primary/30 bg-primary-soft"
                          >
                            {getAssessmentTypeLabel(ass.assessment_type)}
                          </Badge>
                          <div className="flex items-center gap-2">
                            {ass.time_limit_minutes && (
                              <span className="flex items-center gap-1">
                                <Clock className="size-3" aria-hidden="true" />
                                {ass.time_limit_minutes} phút
                              </span>
                            )}
                            <span>Đạt ≥ {ass.passing_score_percentage}%</span>
                          </div>
                        </div>
                        <h4 className="text-sm font-semibold line-clamp-2 text-foreground">
                          {ass.title}
                        </h4>
                        {(requiresCam || preventsTab) && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            {requiresCam && (
                              <span className="inline-flex items-center gap-1 rounded border border-warning/35 bg-warning/10 px-1.5 py-0.5 text-[10px] font-medium text-foreground">
                                <Camera
                                  className="size-3 text-warning"
                                  aria-hidden="true"
                                />
                                Camera
                              </span>
                            )}
                            {preventsTab && (
                              <span className="inline-flex items-center gap-1 rounded border border-warning/35 bg-warning/10 px-1.5 py-0.5 text-[10px] font-medium text-foreground">
                                <ShieldAlert
                                  className="size-3 text-warning"
                                  aria-hidden="true"
                                />
                                Tối đa {ass.max_violations ?? 3} lần cảnh báo
                              </span>
                            )}
                          </div>
                        )}
                        <Link
                          to="/assessments/$assessmentId"
                          params={{ assessmentId: ass.id }}
                          className="block pt-0.5"
                        >
                          <Button
                            size="sm"
                            className="w-full gap-1.5 text-xs h-8 font-medium"
                          >
                            <PlayCircle
                              className="size-3.5"
                              aria-hidden="true"
                            />
                            Bắt đầu làm bài
                          </Button>
                        </Link>
                      </div>
                    )
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Classes for this Course */}
          <Card className="py-0 gap-0 overflow-hidden">
            <CardHeader className="px-4 py-3.5 border-b border-border/70">
              <CardTitle className="text-sm font-semibold flex items-center gap-2">
                <Users className="size-4 text-primary" aria-hidden="true" />
                Danh sách Lớp học ({availableClasses.length})
              </CardTitle>
            </CardHeader>
            <CardContent className="p-0 text-xs">
              {availableClasses.length === 0 ? (
                <p className="text-muted-foreground py-6 px-4 text-center">
                  Khóa học chưa có lớp học đang mở.
                </p>
              ) : (
                <div className="divide-y divide-border">
                  {availableClasses.map((cls: ClassResponse) => {
                    const isMember = myEnrollments.some(
                      (e: EnrollmentResponse) => e.class_id === cls.id,
                    )
                    return (
                      <div key={cls.id} className="p-3.5 space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-foreground">
                            {cls.name}
                          </span>
                          {isMember ? (
                            <span className="text-[11px] font-medium text-success">
                              Đã tham gia
                            </span>
                          ) : (
                            <span className="text-[11px] text-muted-foreground">
                              {cls.status === "PUBLISHED"
                                ? "Đang mở"
                                : cls.status}
                            </span>
                          )}
                        </div>
                        {cls.description && (
                          <p className="text-xs text-muted-foreground line-clamp-2">
                            {cls.description}
                          </p>
                        )}
                        {!isMember && cls.status === "PUBLISHED" && (
                          <Button
                            size="sm"
                            className="w-full h-8 text-xs gap-1.5"
                            disabled={enrollMutation.isPending}
                            onClick={() => enrollMutation.mutate(cls.id)}
                          >
                            <GraduationCap
                              className="size-3.5"
                              aria-hidden="true"
                            />
                            Tham gia lớp học
                          </Button>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
export default CourseOverviewPage
