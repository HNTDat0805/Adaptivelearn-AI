import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  FileText,
  PlayCircle,
  RefreshCw,
} from "lucide-react"

import { type StudentEnrolledCourseItem, StudentService } from "@/client"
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
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/user/assignments")({
  component: UserAssignmentsPage,
  head: () => ({
    meta: [
      {
        title: "Bài tập & Nhiệm vụ học tập - AdaptiveLearn AI",
      },
    ],
  }),
})

export function UserAssignmentsPage() {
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
      <div className="space-y-6">
        <Skeleton className="h-10 w-64" />
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
        </div>
      </div>
    )
  }

  if (isError || !dashboard) {
    return (
      <Card className="border-destructive/40 bg-destructive/5">
        <CardHeader>
          <CardTitle className="text-base text-destructive">
            Không thể tải danh sách bài tập
          </CardTitle>
          <CardDescription>
            Không thể truy xuất dữ liệu bài tập từ máy chủ.
          </CardDescription>
        </CardHeader>
        <CardFooter>
          <Button variant="outline" size="sm" onClick={() => refetch()}>
            <RefreshCw className="mr-2 size-4" />
            Thử lại
          </Button>
        </CardFooter>
      </Card>
    )
  }

  const enrolledCourses: StudentEnrolledCourseItem[] = dashboard.courses ?? []
  const continueCandidate =
    enrolledCourses.find(
      (c) => c.last_accessed_lesson_id && (c.progress_percentage ?? 0) < 100,
    ) || enrolledCourses.find((c) => c.last_accessed_lesson_id)

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight">
            Bài tập &amp; Nhiệm vụ học tập
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Theo dõi các bài học đang triển khai, tài liệu đọc và cột mốc hoàn
            thành trong các lớp học của bạn.
          </p>
        </div>
        <Button variant="outline" size="sm" asChild>
          <Link to="/user/courses">
            <BookOpen className="mr-2 size-4" />
            Khám phá Khóa học
          </Link>
        </Button>
      </div>

      {continueCandidate?.last_accessed_lesson_id && (
        <Card className="border-primary/30 bg-primary/5">
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between">
              <Badge variant="default" className="text-xs">
                Nhiệm vụ Ưu tiên
              </Badge>
              <span className="text-xs text-muted-foreground font-mono">
                {continueCandidate.course_title}
              </span>
            </div>
            <CardTitle className="text-lg mt-2">
              {continueCandidate.course_title}
            </CardTitle>
            <CardDescription className="text-xs">
              Học phần tiếp theo được đề xuất trong lộ trình học của bạn
            </CardDescription>
          </CardHeader>
          <CardFooter>
            <Button size="sm" asChild>
              <Link
                to="/user/learn/$lessonId"
                params={{
                  lessonId: continueCandidate.last_accessed_lesson_id,
                }}
              >
                <PlayCircle className="mr-2 size-4" />
                Tiếp tục bài học
              </Link>
            </Button>
          </CardFooter>
        </Card>
      )}

      {enrolledCourses.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center gap-3">
            <FileText className="size-10 text-muted-foreground/50" />
            <div className="text-base font-semibold">
              Chưa có bài tập nào đang hoạt động
            </div>
            <p className="text-xs text-muted-foreground max-w-md">
              Hãy tham gia một lớp học để nhận danh sách bài học và nhiệm vụ học
              tập có cấu trúc.
            </p>
            <Button size="sm" asChild className="mt-2">
              <Link to="/user/courses">Mở Danh mục Khóa học</Link>
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {enrolledCourses.map((course) => {
            const pct = course.progress_percentage ?? 0
            const isDone =
              course.total_lessons > 0 &&
              course.completed_lessons >= course.total_lessons
            return (
              <Card
                key={`${course.course_id}-${course.class_id}`}
                className="flex flex-col justify-between"
              >
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <Badge
                      variant={isDone ? "secondary" : "outline"}
                      className="text-[10px] font-mono"
                    >
                      {course.class_name}
                    </Badge>
                    {isDone ? (
                      <span className="flex items-center gap-1 text-xs text-success font-medium">
                        <CheckCircle2 className="size-3.5" aria-hidden="true" />{" "}
                        Đã hoàn thành
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-xs text-warning font-medium">
                        <Clock className="size-3.5" aria-hidden="true" /> Đang
                        thực hiện
                      </span>
                    )}
                  </div>
                  <CardTitle className="text-lg mt-2">
                    {course.course_title}
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Đã hoàn thành {course.completed_lessons} /{" "}
                    {course.total_lessons} bài học
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2">
                  <div className="flex justify-between text-xs">
                    <span className="text-muted-foreground">
                      Mức độ hoàn thành
                    </span>
                    <span className="font-semibold">{Math.round(pct)}%</span>
                  </div>
                  <Progress value={pct} className="h-2" />
                </CardContent>
                <CardFooter className="border-t pt-4">
                  <Button
                    variant="outline"
                    size="sm"
                    asChild
                    className="w-full"
                  >
                    <Link
                      to="/user/courses/$courseId"
                      params={{ courseId: course.course_id }}
                    >
                      Mở danh sách học phần
                      <ArrowRight className="ml-2 size-4" />
                    </Link>
                  </Button>
                </CardFooter>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default UserAssignmentsPage
