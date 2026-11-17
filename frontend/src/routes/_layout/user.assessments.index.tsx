import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowRight,
  Award,
  BookOpen,
  ClipboardCheck,
  ExternalLink,
  FileCheck2,
  PlayCircle,
  Search,
} from "lucide-react"
import { useState } from "react"

import { StudentService } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/user/assessments/")({
  component: UserAssessmentsPage,
  head: () => ({
    meta: [
      {
        title: "Kiểm tra & Thi trực tuyến - AdaptiveLearn AI",
      },
    ],
  }),
})

export function UserAssessmentsPage() {
  const [searchTerm, setSearchTerm] = useState("")

  const { data: history, isLoading: isLoadingHistory } = useQuery({
    queryKey: ["studentHistory"],
    queryFn: async () => {
      const res = await StudentService.getStudentHistoryApiV1StudentHistoryGet()
      return res.data
    },
  })

  const { data: enrolledCoursesData, isLoading: isLoadingCourses } = useQuery({
    queryKey: ["studentCourses"],
    queryFn: async () => {
      const res =
        await StudentService.listStudentCoursesApiV1StudentCoursesGet()
      return res.data
    },
  })

  if (isLoadingHistory || isLoadingCourses) {
    return (
      <div className="space-y-6 animate-pulse">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-32 w-full rounded-xl" />
        <Skeleton className="h-32 w-full rounded-xl" />
      </div>
    )
  }

  const attempts = history?.assessments ?? []
  const enrolledCourses = Array.isArray(enrolledCoursesData)
    ? enrolledCoursesData
    : []

  const filteredAttempts = attempts.filter(
    (a) =>
      a.assessment_title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      a.assessment_type.toLowerCase().includes(searchTerm.toLowerCase()),
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight flex items-center gap-2">
            <ClipboardCheck className="size-7 text-primary" />
            Kiểm tra &amp; Đánh giá
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Làm bài kiểm tra theo khóa học, xem bảng điểm đã chấm và theo dõi
            lịch sử thi cử.
          </p>
        </div>
        <div className="relative w-full sm:w-64">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 size-4 text-muted-foreground" />
          <Input
            placeholder="Lọc bài kiểm tra..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="pl-9 h-9 text-xs"
          />
        </div>
      </div>

      {/* Enrolled Course Assessment Portals */}
      {enrolledCourses.length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base flex items-center gap-2">
              <BookOpen className="size-4 text-primary" />
              Cổng Bài kiểm tra Theo khóa học
            </CardTitle>
            <CardDescription className="text-xs">
              Chọn một khóa học đã đăng ký để xem và mở các bài kiểm tra trắc
              nghiệm hoặc kỳ thi tính giờ
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {enrolledCourses.map((c) => (
              <div
                key={`${c.course_id}-${c.class_id}`}
                className="flex items-center justify-between rounded-lg border p-3 hover:border-primary/40 transition-colors"
              >
                <div className="min-w-0 pr-2">
                  <div className="text-xs font-semibold truncate">
                    {c.course_title}
                  </div>
                  <div className="text-[11px] text-muted-foreground truncate">
                    {c.class_name}
                  </div>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  asChild
                  className="shrink-0 text-xs h-8"
                >
                  <Link
                    to="/user/courses/$courseId"
                    params={{ courseId: c.course_id }}
                  >
                    Đề thi
                    <ArrowRight className="ml-1.5 size-3" />
                  </Link>
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Assessment Attempts & Results */}
      <div className="space-y-3">
        <h2 className="text-lg font-bold tracking-tight flex items-center gap-2">
          <Award className="size-5 text-primary" />
          Lịch sử Làm bài &amp; Bảng điểm ({filteredAttempts.length})
        </h2>

        {filteredAttempts.length === 0 ? (
          <Card className="border-dashed p-10 text-center">
            <CardContent className="space-y-3 pt-4">
              <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-secondary">
                <FileCheck2 className="size-6 text-muted-foreground" />
              </div>
              <h3 className="text-base font-semibold">
                Chưa có lượt làm bài nào
              </h3>
              <p className="text-xs text-muted-foreground max-w-sm mx-auto">
                Mở một khóa học đã đăng ký để bắt đầu bài kiểm tra chẩn đoán
                hoặc kỳ thi tính giờ.
              </p>
              <Button variant="outline" size="sm" asChild>
                <Link to="/user/courses">Đến Khóa học của tôi</Link>
              </Button>
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-3">
            {filteredAttempts.map((att) => (
              <Card key={att.attempt_id}>
                <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-semibold text-foreground">
                        {att.assessment_title}
                      </span>
                      <Badge variant="outline" className="text-[10px]">
                        {att.assessment_type}
                      </Badge>
                      <Badge
                        variant="outline"
                        className={
                          att.passed
                            ? "bg-success/12 text-success border-success/30 text-[10px]"
                            : "bg-warning/12 text-warning border-warning/30 text-[10px]"
                        }
                      >
                        {att.passed ? "Đạt" : "Đã chấm"}
                      </Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      Lần thi #{att.attempt_number} • Điểm số:{" "}
                      <span className="font-bold text-foreground">
                        {att.total_score} điểm
                      </span>{" "}
                      ({att.percentage ?? 0}%)
                    </p>
                    {att.submitted_at && (
                      <p className="text-[11px] text-muted-foreground">
                        Nộp bài lúc{" "}
                        {new Date(att.submitted_at).toLocaleString()}
                      </p>
                    )}
                  </div>

                  <div className="shrink-0 flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      asChild
                      className="text-xs gap-1.5"
                    >
                      <Link
                        to="/user/assessments/$assessmentId"
                        params={{ assessmentId: att.assessment_id }}
                      >
                        <PlayCircle className="size-3.5" />
                        Vào thi lại
                      </Link>
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      asChild
                      className="text-xs gap-1.5"
                    >
                      <Link
                        to="/assessments/$assessmentId/result/$attemptId"
                        params={{
                          assessmentId: att.assessment_id,
                          attemptId: att.attempt_id,
                        }}
                      >
                        Bảng điểm
                        <ExternalLink className="size-3" />
                      </Link>
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export default UserAssessmentsPage
