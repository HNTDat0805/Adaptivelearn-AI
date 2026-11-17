import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  Award,
  BookOpen,
  Calendar,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileCheck2,
  History,
  Search,
} from "lucide-react"
import { useState } from "react"

import { StudentService } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

export const Route = createFileRoute("/_layout/history")({
  component: LearningHistoryPage,
  head: () => ({
    meta: [
      {
        title: "Lịch sử Học tập - AdaptiveLearn AI",
      },
    ],
  }),
})

function LearningHistoryPage() {
  const [searchTerm, setSearchTerm] = useState("")

  const { data: history, isLoading } = useQuery({
    queryKey: ["studentHistory"],
    queryFn: async () => {
      const res = await StudentService.getStudentHistoryApiV1StudentHistoryGet()
      return res.data
    },
  })

  if (isLoading) {
    return (
      <div className="space-y-6 max-w-5xl mx-auto animate-pulse">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-72" />
        <Skeleton className="h-10 w-64" />
        <div className="space-y-3">
          <Skeleton className="h-20 w-full rounded-xl" />
          <Skeleton className="h-20 w-full rounded-xl" />
          <Skeleton className="h-20 w-full rounded-xl" />
        </div>
      </div>
    )
  }

  const lessons = history?.lessons || []
  const assessments = history?.assessments || []

  const filteredLessons = lessons.filter(
    (l) =>
      l.lesson_title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      l.course_title.toLowerCase().includes(searchTerm.toLowerCase()),
  )

  const filteredAssessments = assessments.filter(
    (a) =>
      a.assessment_title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      a.assessment_type.toLowerCase().includes(searchTerm.toLowerCase()),
  )

  return (
    <div className="max-w-5xl mx-auto space-y-6 pb-12">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight flex items-center gap-2">
            <History className="size-7 text-primary" />
            Lịch sử Học tập
          </h1>
          <p className="text-sm text-muted-foreground">
            Nhật ký đầy đủ theo thời gian các bài học đã xem và các bài kiểm tra
            đã nộp.
          </p>
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="absolute left-2.5 top-2.5 size-4 text-muted-foreground" />
          <Input
            placeholder="Tìm kiếm lịch sử..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="pl-9 bg-card/60"
          />
        </div>
      </div>

      {/* Tabs */}
      <Tabs defaultValue="lessons" className="space-y-6">
        <TabsList className="bg-secondary/60 p-1">
          <TabsTrigger value="lessons" className="gap-2">
            <BookOpen className="size-4" />
            Bài học đã mở ({lessons.length})
          </TabsTrigger>
          <TabsTrigger value="assessments" className="gap-2">
            <Award className="size-4" />
            Bài kiểm tra đã nộp ({assessments.length})
          </TabsTrigger>
        </TabsList>

        {/* Tab 1: Lesson Activity */}
        <TabsContent value="lessons" className="space-y-4">
          {filteredLessons.length === 0 ? (
            <Card className="border-dashed p-10 text-center">
              <CardContent className="space-y-3 pt-6">
                <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-secondary">
                  <Clock className="size-6 text-muted-foreground" />
                </div>
                <h3 className="text-base font-semibold">
                  Chưa có hoạt động bài học
                </h3>
                <p className="text-xs text-muted-foreground max-w-sm mx-auto">
                  {searchTerm
                    ? "Không có kết quả nào khớp với tiêu chí lọc."
                    : "Bạn chưa mở bài học nào. Hãy vào một khóa học để bắt đầu."}
                </p>
                <div className="pt-2">
                  <Link to="/courses">
                    <Button size="sm">Khám phá Khóa học</Button>
                  </Link>
                </div>
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-3">
              {filteredLessons.map((item) => (
                <Card
                  key={item.lesson_id}
                  className="border-border/60 bg-card/60 backdrop-blur-xs transition hover:border-primary/40"
                >
                  <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <Link
                          to="/courses/$courseId/lessons/$lessonId"
                          params={{
                            courseId: item.course_id,
                            lessonId: item.lesson_id,
                          }}
                          className="text-sm font-semibold hover:underline text-foreground truncate"
                        >
                          {item.lesson_title}
                        </Link>
                        {item.is_completed ? (
                          <Badge
                            variant="outline"
                            className="bg-success/12 text-success border-success/30 text-[10px] gap-1 shrink-0"
                          >
                            <CheckCircle2
                              className="size-3"
                              aria-hidden="true"
                            />{" "}
                            Đã hoàn thành
                          </Badge>
                        ) : (
                          <Badge
                            variant="outline"
                            className="text-[10px] text-muted-foreground shrink-0"
                          >
                            Chưa hoàn thành
                          </Badge>
                        )}
                      </div>
                      <p className="text-xs text-muted-foreground">
                        Khóa học:{" "}
                        <span className="text-foreground font-medium">
                          {item.course_title}
                        </span>
                      </p>
                      <div className="flex items-center gap-4 text-[11px] text-muted-foreground pt-0.5">
                        {item.last_accessed_at && (
                          <span className="flex items-center gap-1">
                            <Calendar className="size-3" aria-hidden="true" />
                            Truy cập:{" "}
                            {new Date(
                              item.last_accessed_at,
                            ).toLocaleDateString()}
                          </span>
                        )}
                        {item.completed_at && (
                          <span className="flex items-center gap-1 text-success">
                            <CheckCircle2
                              className="size-3"
                              aria-hidden="true"
                            />
                            Hoàn thành:{" "}
                            {new Date(item.completed_at).toLocaleDateString()}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="shrink-0">
                      <Link
                        to="/courses/$courseId/lessons/$lessonId"
                        params={{
                          courseId: item.course_id,
                          lessonId: item.lesson_id,
                        }}
                      >
                        <Button
                          variant="secondary"
                          size="sm"
                          className="gap-1.5 text-xs"
                        >
                          Mở bài học
                          <ExternalLink className="size-3" />
                        </Button>
                      </Link>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        {/* Tab 2: Assessment Results */}
        <TabsContent value="assessments" className="space-y-4">
          {filteredAssessments.length === 0 ? (
            <Card className="border-dashed p-10 text-center">
              <CardContent className="space-y-3 pt-6">
                <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-secondary">
                  <FileCheck2 className="size-6 text-muted-foreground" />
                </div>
                <h3 className="text-base font-semibold">
                  Chưa có bài kiểm tra nào
                </h3>
                <p className="text-xs text-muted-foreground max-w-sm mx-auto">
                  {searchTerm
                    ? "Không có kết quả kiểm tra nào phù hợp với bộ lọc."
                    : "Bạn chưa nộp bài trắc nghiệm hay bài thi nào."}
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-3">
              {filteredAssessments.map((att) => (
                <Card
                  key={att.attempt_id}
                  className="border-border/60 bg-card/60 backdrop-blur-xs transition hover:border-border"
                >
                  <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold truncate text-foreground">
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
                        Lần thi #{att.attempt_number} • Điểm:{" "}
                        <span className="font-bold text-foreground">
                          {att.total_score} điểm
                        </span>{" "}
                        ({att.percentage ?? 0}%)
                      </p>
                      {att.submitted_at && (
                        <p className="text-[11px] text-muted-foreground">
                          Nộp lúc {new Date(att.submitted_at).toLocaleString()}
                        </p>
                      )}
                    </div>

                    <div className="shrink-0 flex items-center gap-2">
                      <Link
                        to="/assessments/$assessmentId/result/$attemptId"
                        params={{
                          assessmentId: att.assessment_id,
                          attemptId: att.attempt_id,
                        }}
                      >
                        <Button
                          variant="outline"
                          size="sm"
                          className="gap-1.5 text-xs"
                        >
                          <CheckCircle2
                            className="size-3.5 text-success"
                            aria-hidden="true"
                          />
                          Xem kết quả
                        </Button>
                      </Link>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  )
}
export default LearningHistoryPage
