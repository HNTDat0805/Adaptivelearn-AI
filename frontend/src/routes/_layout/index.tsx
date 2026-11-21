import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Compass,
  FileCheck2,
  PlayCircle,
} from "lucide-react"

import { StudentService } from "@/client"
import { AdaptiveGuidance } from "@/components/Adaptive/AdaptiveGuidance"
import {
  AiBadge,
  EmptyStateCard,
  ErrorStateCard,
  KpiMetricCard,
  MasteryIndicator,
  PageHeader,
  StatusBadge,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/")({
  component: LearningDashboardPage,
  head: () => ({
    meta: [
      {
        title: "Bảng điều khiển học tập - AdaptiveLearn AI",
      },
    ],
  }),
})

function LearningDashboardPage() {
  const { user } = useAuth()

  const {
    data: dashboard,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["studentDashboard"],
    queryFn: async () => {
      const res =
        await StudentService.getStudentDashboardApiV1StudentDashboardGet()
      return res.data
    },
  })

  if (isLoading) {
    return (
      <div className="space-y-8">
        <div className="space-y-2 border-b border-border pb-5">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-4 w-96" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
        <Skeleton className="h-48 rounded-xl" />
        <div className="grid gap-6 md:grid-cols-2">
          <Skeleton className="h-72 rounded-xl" />
          <Skeleton className="h-72 rounded-xl" />
        </div>
      </div>
    )
  }

  if (isError || !dashboard) {
    return (
      <Card className="border-border bg-card shadow-none">
        <ErrorStateCard
          title="Không thể tải bảng điều khiển"
          message="Đã xảy ra lỗi khi kết nối tới dữ liệu học tập của bạn. Vui lòng kiểm tra kết nối và thử lại."
          onRetry={() => refetch()}
          retryLabel="Thử lại"
        />
      </Card>
    )
  }

  const total_enrolled_courses = dashboard?.enrolled_courses_count ?? 0
  const total_completed_lessons = dashboard?.completed_lessons_count ?? 0
  const total_submitted_assessments =
    dashboard?.completed_assessments_count ?? 0
  const courses = dashboard?.courses ?? []
  const recent_lessons = dashboard?.recent_lessons ?? []
  const recent_assessments = dashboard?.recent_assessments ?? []
  const learnerName =
    user?.full_name || user?.email?.split("@")[0] || "Người học"

  // Pick the best "Continue Learning" candidate
  const continueCandidate =
    courses.find(
      (c) => c.last_accessed_lesson_id && (c.progress_percentage ?? 0) < 100,
    ) ||
    courses.find((c) => (c.progress_percentage ?? 0) < 100) ||
    courses[0]

  return (
    <div className="space-y-8">
      {/* Header Greeting */}
      <PageHeader
        title={`Chào mừng trở lại, ${learnerName}!`}
        description="Theo dõi tiến độ khóa học, tiếp tục bài học đang dở và xem các gợi ý thích ứng từ AI."
        badge={<AiBadge label="Học tập Thích ứng" />}
        actions={
          <div className="flex items-center gap-2">
            <Link to="/user/courses" search={{ tab: "classes" } as any}>
              <Button size="sm" className="gap-2">
                Tham gia lớp học
              </Button>
            </Link>
            <Link to="/courses">
              <Button variant="outline" size="sm" className="gap-2 bg-surface">
                <Compass className="size-4" aria-hidden="true" />
                Khám phá Khóa học
              </Button>
            </Link>
          </div>
        }
      />

      {/* Metrics Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <KpiMetricCard
          label="Khóa học đã đăng ký"
          value={total_enrolled_courses}
          subtext="Các lớp học và giáo trình đang theo học"
          icon={BookOpen}
          tone="default"
        />
        <KpiMetricCard
          label="Bài học đã hoàn thành"
          value={total_completed_lessons}
          subtext="Các cột mốc kiến thức đã lưu"
          icon={CheckCircle2}
          tone="success"
        />
        <KpiMetricCard
          label="Bài kiểm tra đã nộp"
          value={total_submitted_assessments}
          subtext="Lượt thi và bài đánh giá đã chấm"
          icon={Award}
          tone="learning"
        />
      </div>

      {/* Hero Continue Learning Card */}
      {continueCandidate && (
        <Card className="overflow-hidden border-border bg-card shadow-none">
          <div className="bg-brand-deep-teal px-6 py-5 text-white">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-brand-mint">
                <PlayCircle className="size-4" aria-hidden="true" />
                <span>Tiếp tục học tập</span>
              </div>
              <Badge
                variant="outline"
                className="border-white/20 bg-white/10 text-white text-[11px] font-medium"
              >
                Lớp: {continueCandidate.class_name}
              </Badge>
            </div>
            <h2 className="mt-2 text-xl md:text-2xl font-bold tracking-tight text-white">
              {continueCandidate.course_title}
            </h2>
          </div>

          <CardContent className="pt-5 pb-4 space-y-4">
            <MasteryIndicator
              label="Tiến độ khóa học"
              value={continueCandidate.progress_percentage ?? 0}
              tone="learning"
              meta={`${continueCandidate.completed_lessons}/${continueCandidate.total_lessons} bài học`}
            />
          </CardContent>

          <CardFooter className="pt-0 pb-5">
            {continueCandidate.last_accessed_lesson_id ? (
              <Link
                to="/courses/$courseId/lessons/$lessonId"
                params={{
                  courseId: continueCandidate.course_id,
                  lessonId: continueCandidate.last_accessed_lesson_id,
                }}
              >
                <Button className="gap-2 font-medium shadow-none">
                  <PlayCircle className="size-4" aria-hidden="true" />
                  Học tiếp bài giảng
                </Button>
              </Link>
            ) : (
              <Link
                to="/courses/$courseId"
                params={{
                  courseId: continueCandidate.course_id,
                }}
              >
                <Button className="gap-2 font-medium shadow-none">
                  <PlayCircle className="size-4" aria-hidden="true" />
                  Mở khóa học
                </Button>
              </Link>
            )}
          </CardFooter>
        </Card>
      )}

      {/* AI Adaptive Guidance Section */}
      <AdaptiveGuidance />

      {/* Main Grid: Enrolled Courses & Learning History Activity */}
      <div className="grid gap-8 lg:grid-cols-3">
        {/* Left 2 Cols: My Enrolled Courses */}
        <div className="space-y-4 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold tracking-tight text-foreground">
              Khóa học đang theo dõi
            </h2>
            <Link
              to="/courses"
              className="text-xs font-semibold text-primary hover:underline"
            >
              Xem tất cả ({courses.length})
            </Link>
          </div>

          {courses.length === 0 ? (
            <Card className="border-dashed border-border bg-card shadow-none">
              <EmptyStateCard
                icon={BookOpen}
                title="Chưa đăng ký khóa học nào"
                description="Bạn chưa tham gia lớp học nào. Hãy khám phá danh mục khóa học để bắt đầu lộ trình học tập."
                action={
                  <Link to="/user/courses" search={{ tab: "classes" } as any}>
                    <Button size="sm">Tìm &amp; Tham gia lớp học</Button>
                  </Link>
                }
              />
            </Card>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {courses.map((course) => (
                <Card
                  key={course.course_id}
                  className="flex flex-col justify-between border-border bg-card shadow-none transition-colors hover:border-primary/40"
                >
                  <CardHeader className="pb-3">
                    <div className="flex items-center justify-between gap-2">
                      <Badge
                        variant="outline"
                        className="text-[11px] font-normal truncate max-w-[160px]"
                      >
                        {course.class_name}
                      </Badge>
                      <span className="text-xs font-mono font-semibold text-primary tabular-nums">
                        {course.progress_percentage}%
                      </span>
                    </div>
                    <CardTitle className="text-base font-bold line-clamp-1 mt-1.5">
                      {course.course_title}
                    </CardTitle>
                    {course.course_description && (
                      <CardDescription className="text-xs line-clamp-2">
                        {course.course_description}
                      </CardDescription>
                    )}
                  </CardHeader>
                  <CardContent className="space-y-2.5 pb-3">
                    <MasteryIndicator
                      label="Tiến độ giáo trình"
                      value={course.progress_percentage ?? 0}
                      tone={
                        course.progress_percentage === 100
                          ? "success"
                          : "learning"
                      }
                      meta={`${course.completed_lessons}/${course.total_lessons}`}
                    />
                    <div className="flex justify-between items-center text-[11px] text-muted-foreground">
                      <span>
                        {course.completed_lessons} / {course.total_lessons} bài
                        học
                      </span>
                      {course.progress_percentage === 100 ? (
                        <span className="text-success font-medium flex items-center gap-1">
                          <CheckCircle2 className="size-3" aria-hidden="true" />{" "}
                          Đã hoàn thành
                        </span>
                      ) : (
                        <span>Đang học</span>
                      )}
                    </div>
                  </CardContent>
                  <CardFooter className="pt-0">
                    <Link
                      to="/courses/$courseId"
                      params={{ courseId: course.course_id }}
                      className="w-full"
                    >
                      <Button variant="secondary" size="sm" className="w-full">
                        Xem khóa học
                      </Button>
                    </Link>
                  </CardFooter>
                </Card>
              ))}
            </div>
          )}
        </div>

        {/* Right 1 Col: Recent Learning Activity */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold tracking-tight text-foreground">
              Hoạt động Gần đây
            </h2>
            <Link
              to="/history"
              className="text-xs font-semibold text-primary hover:underline"
            >
              Lịch sử đầy đủ
            </Link>
          </div>

          <div className="space-y-4">
            {/* Recent Lessons */}
            <Card className="border-border bg-card shadow-none">
              <CardHeader className="py-3 px-4 border-b border-border">
                <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                  <Clock className="size-3.5" aria-hidden="true" />
                  Bài học gần đây
                </CardTitle>
              </CardHeader>
              <CardContent className="p-3">
                {recent_lessons.length === 0 ? (
                  <p className="text-xs text-muted-foreground py-4 text-center">
                    Chưa có hoạt động bài học nào.
                  </p>
                ) : (
                  <div className="divide-y divide-border/60">
                    {recent_lessons.map((item) => (
                      <div
                        key={item.lesson_id}
                        className="py-2.5 first:pt-0 last:pb-0 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0 flex-1">
                          <Link
                            to="/courses/$courseId/lessons/$lessonId"
                            params={{
                              courseId: item.course_id,
                              lessonId: item.lesson_id,
                            }}
                            className="text-xs font-medium hover:underline line-clamp-1 text-foreground"
                          >
                            {item.lesson_title}
                          </Link>
                          <p className="text-[11px] text-muted-foreground truncate">
                            {item.course_title}
                          </p>
                        </div>
                        {item.is_completed ? (
                          <StatusBadge
                            status="COMPLETED"
                            className="text-[10px]"
                          />
                        ) : (
                          <Badge
                            variant="outline"
                            className="text-[10px] text-muted-foreground"
                          >
                            CHƯA XONG
                          </Badge>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Recent Assessments */}
            <Card className="border-border bg-card shadow-none">
              <CardHeader className="py-3 px-4 border-b border-border">
                <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                  <FileCheck2 className="size-3.5" aria-hidden="true" />
                  Kết quả Kiểm tra
                </CardTitle>
              </CardHeader>
              <CardContent className="p-3">
                {recent_assessments.length === 0 ? (
                  <p className="text-xs text-muted-foreground py-4 text-center">
                    Chưa có bài kiểm tra nào được nộp.
                  </p>
                ) : (
                  <div className="divide-y divide-border/60">
                    {recent_assessments.map((att) => (
                      <div
                        key={att.attempt_id}
                        className="py-2.5 first:pt-0 last:pb-0 flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0 flex-1">
                          <Link
                            to="/assessments/$assessmentId/result/$attemptId"
                            params={{
                              assessmentId: att.assessment_id,
                              attemptId: att.attempt_id,
                            }}
                            className="text-xs font-medium hover:underline line-clamp-1 text-foreground"
                          >
                            {att.assessment_title}
                          </Link>
                          <p className="text-[11px] text-muted-foreground font-mono">
                            Điểm:{" "}
                            <span className="font-semibold text-foreground">
                              {att.total_score}
                            </span>{" "}
                            ({att.percentage ?? 0}%)
                          </p>
                        </div>
                        {att.passed ? (
                          <StatusBadge
                            status="PASSED"
                            className="text-[10px]"
                          />
                        ) : (
                          <Badge
                            variant="outline"
                            className="text-[10px] font-mono border-warning/35 bg-warning/12 text-warning"
                          >
                            ĐÃ CHẤM
                          </Badge>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </div>
  )
}
export default LearningDashboardPage
