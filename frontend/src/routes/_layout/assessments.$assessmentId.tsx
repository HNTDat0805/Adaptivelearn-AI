import { useMutation, useQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  Outlet,
  useChildMatches,
  useNavigate,
  useParams,
} from "@tanstack/react-router"
import {
  AlertCircle,
  ArrowLeft,
  Award,
  Camera,
  CheckCircle2,
  Clock,
  PlayCircle,
  RotateCcw,
  ShieldAlert,
} from "lucide-react"

import { AssessmentsService } from "@/client"
import { BACK_NAV_CLASSNAME } from "@/components/DesignSystem/AdaptivePrimitives"
import { getAssessmentTypeLabel } from "@/components/Student/StudentAssessmentCard"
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
import useCustomToast from "@/hooks/useCustomToast"

function AssessmentRouteShell() {
  const childMatches = useChildMatches()
  if (childMatches.length > 0) {
    return <Outlet />
  }
  return <AssessmentLaunchPage />
}

export const Route = createFileRoute("/_layout/assessments/$assessmentId")({
  component: AssessmentRouteShell,
  head: () => ({
    meta: [
      {
        title: "Bài kiểm tra - eduFocus",
      },
    ],
  }),
})

export function AssessmentLaunchPage() {
  const { assessmentId = "" } = useParams({ strict: false }) as {
    assessmentId?: string
  }
  const navigate = useNavigate()
  const { showErrorToast } = useCustomToast()
  const { isAdmin, isTeacher, isStudent } = useAuth()
  const isPureTeacher = isTeacher && !isStudent && !isAdmin
  const roleBackTarget: {
    to: string
    params?: Record<string, string>
    search?: Record<string, string>
    label: string
  } | null =
    isTeacher && !isStudent
      ? {
          to: "/teacher",
          search: { tab: "assessments" },
          label: "Quay lại Quản lý Đánh giá",
        }
      : isAdmin && !isStudent
        ? {
            to: "/admin/$section",
            params: { section: "courses" },
            label: "Quay lại quản lý khóa học",
          }
        : null

  // 1. Fetch Assessment Details
  const {
    data: assessment,
    isLoading: isLoadingAssessment,
    isError: isAssessmentError,
  } = useQuery({
    queryKey: ["assessment", assessmentId],
    queryFn: async () => {
      const res =
        await AssessmentsService.getAssessmentApiV1AssessmentsAssessmentIdGet({
          path: { assessment_id: assessmentId },
        })
      return res.data
    },
  })

  // 2. Fetch Prior Student Attempts
  const { data: attemptsData, isLoading: isLoadingAttempts } = useQuery({
    queryKey: ["assessmentAttempts", assessmentId],
    queryFn: async () => {
      const res =
        await AssessmentsService.listAssessmentAttemptsApiV1AssessmentsAssessmentIdAttemptsGet(
          {
            path: { assessment_id: assessmentId },
          },
        )
      return res.data
    },
  })

  // Start Attempt Mutation
  const startAttemptMutation = useMutation({
    mutationFn: async () => {
      const res =
        await AssessmentsService.startAttemptApiV1AssessmentsAssessmentIdAttemptsPost(
          {
            path: { assessment_id: assessmentId },
          },
        )
      return res.data
    },
    onSuccess: (data) => {
      navigate({
        to: "/assessments/$assessmentId/attempt/$attemptId",
        params: {
          assessmentId,
          attemptId: data.id,
        },
      })
    },
    onError: (err: any) => {
      showErrorToast(
        err?.response?.data?.detail ||
          "Không thể bắt đầu bài kiểm tra. Có thể bạn đã hết lượt làm bài.",
      )
    },
  })

  if (isLoadingAssessment || isLoadingAttempts) {
    return (
      <div className="space-y-6 max-w-3xl mx-auto animate-pulse">
        <Skeleton className="h-6 w-36" />
        <Skeleton className="h-48 w-full rounded-xl" />
        <Skeleton className="h-40 w-full rounded-xl" />
      </div>
    )
  }

  if (isAssessmentError || !assessment) {
    return (
      <div className="max-w-md mx-auto space-y-4 py-8">
        <div>
          <Link
            to={(roleBackTarget?.to ?? "/user/assessments") as never}
            params={roleBackTarget?.params as never}
            search={roleBackTarget?.search as never}
            className={BACK_NAV_CLASSNAME}
          >
            <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
            {roleBackTarget?.label ?? "Quay lại Trung tâm Kiểm tra"}
          </Link>
        </div>
        <div className="text-center py-10 space-y-4">
          <div className="rounded-full bg-destructive/10 p-4 inline-block text-destructive">
            <AlertCircle className="size-8" />
          </div>
          <h2 className="text-xl font-bold">Không tìm thấy bài kiểm tra</h2>
          <p className="text-sm text-muted-foreground">
            Bài kiểm tra này không khả dụng hoặc bạn không có quyền truy cập.
          </p>
        </div>
      </div>
    )
  }

  const attempts = attemptsData?.items || []
  const maxAttempts = assessment.max_attempts ?? 1
  const usedAttempts = attempts.length
  const canAttempt = usedAttempts < maxAttempts

  // Check if there is an in-progress attempt to resume
  const inProgressAttempt = attempts.find((a) => a.status === "IN_PROGRESS")

  return (
    <div className="max-w-3xl mx-auto space-y-8">
      {/* Navigation Breadcrumb */}
      <div className="flex flex-wrap items-center gap-4">
        {roleBackTarget ? (
          <Link
            to={roleBackTarget.to as never}
            params={roleBackTarget.params as never}
            search={roleBackTarget.search as never}
            className={BACK_NAV_CLASSNAME}
          >
            <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
            {roleBackTarget.label}
          </Link>
        ) : (
          <>
            <Link to="/user/assessments" className={BACK_NAV_CLASSNAME}>
              <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
              Trung tâm Kiểm tra
            </Link>
            <Link
              to="/courses/$courseId"
              params={{ courseId: assessment.course_id }}
              className={BACK_NAV_CLASSNAME}
            >
              <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
              Quay lại lớp học
            </Link>
          </>
        )}
      </div>

      {/* Assessment Header Card */}
      <Card>
        <CardHeader className="space-y-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline" className="text-xs font-semibold">
              {getAssessmentTypeLabel(assessment.assessment_type)}
            </Badge>
            {assessment.status === "DRAFT" && (
              <Badge
                variant="outline"
                className="text-xs border-warning/35 text-warning bg-warning/10"
              >
                Bản nháp
              </Badge>
            )}
          </div>
          <CardTitle className="text-2xl font-bold tracking-tight">
            {assessment.title}
          </CardTitle>
          {assessment.description && (
            <CardDescription className="text-sm leading-relaxed">
              {assessment.description}
            </CardDescription>
          )}
        </CardHeader>

        <CardContent className="grid gap-4 sm:grid-cols-3 border-y border-border/40 py-4 my-2">
          <div className="flex items-center gap-3">
            <Clock className="size-5 text-primary" />
            <div>
              <p className="text-xs text-muted-foreground">Thời gian làm bài</p>
              <p className="text-sm font-bold">
                {assessment.time_limit_minutes
                  ? `${assessment.time_limit_minutes} phút`
                  : "Không giới hạn"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <RotateCcw className="size-5 text-warning" aria-hidden="true" />
            <div>
              <p className="text-xs text-muted-foreground">Số lượt cho phép</p>
              <p className="text-sm font-bold">
                Đã dùng {usedAttempts} / {maxAttempts}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Award className="size-5 text-success" aria-hidden="true" />
            <div>
              <p className="text-xs text-muted-foreground">Điểm đạt yêu cầu</p>
              <p className="text-sm font-bold">
                {assessment.passing_score_percentage
                  ? `${assessment.passing_score_percentage}%`
                  : "Không yêu cầu"}
              </p>
            </div>
          </div>
        </CardContent>

        {(assessment.require_camera ||
          assessment.prevent_tab_switch ||
          assessment.assessment_type === "EXAM") && (
          <div className="mx-6 mb-2 rounded-lg border border-warning/40 bg-warning/10 p-3.5 text-xs space-y-1.5">
            <div className="font-semibold text-foreground flex items-center gap-1.5">
              <ShieldAlert
                className="size-4 text-warning shrink-0"
                aria-hidden="true"
              />
              Quy chế Giám sát Bài thi Nghiêm ngặt
            </div>
            <ul className="list-disc pl-5 space-y-1 text-muted-foreground">
              {(assessment.require_camera ||
                assessment.assessment_type === "EXAM") && (
                <li className="flex items-center gap-1.5">
                  <Camera
                    className="size-3.5 text-primary shrink-0"
                    aria-hidden="true"
                  />
                  <span>
                    <strong className="text-foreground">
                      Bắt buộc mở camera
                    </strong>{" "}
                    trong suốt quá trình làm bài thi.
                  </span>
                </li>
              )}
              {(assessment.prevent_tab_switch ||
                assessment.assessment_type === "EXAM") && (
                <li>
                  <strong className="text-foreground">
                    Không được chuyển tab
                  </strong>{" "}
                  hoặc rời khỏi cửa sổ bài thi. Tối đa{" "}
                  <strong className="text-destructive">
                    {assessment.max_violations ?? 3} lần cảnh báo
                  </strong>{" "}
                  — chạm giới hạn hệ thống sẽ{" "}
                  <strong className="text-foreground">
                    lập tức tự động nộp bài
                  </strong>
                  .
                </li>
              )}
              <li>
                Hệ thống AI nhận diện khuôn mặt, ánh mắt và biểu cảm hoạt động
                liên tục và có thể được giảng viên kiểm tra trực tiếp.
              </li>
            </ul>
          </div>
        )}

        <CardFooter className="pt-4 flex flex-col sm:flex-row items-center justify-between gap-3">
          <p className="text-xs text-muted-foreground">
            {inProgressAttempt
              ? "Bạn đang có một lượt làm bài chưa hoàn tất."
              : canAttempt
                ? "Hãy đảm bảo kết nối mạng ổn định trước khi bắt đầu. Nếu bật camera, hình ảnh chỉ được xử lý ngay trên thiết bị của bạn khi bạn cho phép và không lưu video."
                : "Bạn đã sử dụng hết số lượt làm bài tối đa."}
          </p>

          {isPureTeacher ? (
            <Badge
              variant="outline"
              className="w-full sm:w-auto justify-center py-2 px-3 text-xs font-medium"
            >
              Chế độ xem giảng viên (chỉ xem trước)
            </Badge>
          ) : inProgressAttempt ? (
            <Link
              to="/assessments/$assessmentId/attempt/$attemptId"
              params={{
                assessmentId: assessment.id,
                attemptId: inProgressAttempt.id,
              }}
              className="w-full sm:w-auto"
            >
              <Button className="w-full sm:w-auto gap-2 font-semibold">
                <PlayCircle className="size-4" />
                Làm tiếp bài đang dở
              </Button>
            </Link>
          ) : (
            <Button
              onClick={() => startAttemptMutation.mutate()}
              disabled={!canAttempt || startAttemptMutation.isPending}
              className="w-full sm:w-auto gap-2 font-semibold"
            >
              <PlayCircle className="size-4" />
              {startAttemptMutation.isPending
                ? "Đang khởi tạo..."
                : "Bắt đầu Làm bài"}
            </Button>
          )}
        </CardFooter>
      </Card>

      {/* Prior Attempts List */}
      <div className="space-y-4">
        <h2 className="text-lg font-bold tracking-tight">
          Lịch sử Làm bài của bạn
        </h2>

        {attempts.length === 0 ? (
          <Card className="border-dashed p-6 text-center text-muted-foreground text-xs">
            Chưa có lượt làm bài nào cho bài kiểm tra này.
          </Card>
        ) : (
          <div className="space-y-3">
            {attempts.map((att) => (
              <Card
                key={att.id}
                className="flex flex-row items-center justify-between p-4 gap-3"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold">
                      Lần #{att.attempt_number}
                    </span>
                    <Badge
                      variant="secondary"
                      className={
                        att.status === "GRADED"
                          ? "text-[10px] text-success bg-success/12 border-success/25"
                          : "text-[10px]"
                      }
                    >
                      {att.status}
                    </Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Bắt đầu: {new Date(att.started_at).toLocaleString()}
                    {att.result?.total_score !== null &&
                      att.result?.total_score !== undefined && (
                        <>
                          {" "}
                          • Điểm:{" "}
                          <span className="font-bold text-foreground">
                            {att.result.total_score} điểm
                          </span>
                        </>
                      )}
                  </p>
                </div>

                <div className="shrink-0">
                  {att.status === "GRADED" || att.status === "SUBMITTED" ? (
                    <Link
                      to="/assessments/$assessmentId/result/$attemptId"
                      params={{
                        assessmentId: assessment.id,
                        attemptId: att.id,
                      }}
                    >
                      <Button
                        variant="outline"
                        size="sm"
                        className="text-xs gap-1.5"
                      >
                        <CheckCircle2
                          className="size-3.5 text-success"
                          aria-hidden="true"
                        />
                        Xem Kết quả
                      </Button>
                    </Link>
                  ) : (
                    <Link
                      to="/assessments/$assessmentId/attempt/$attemptId"
                      params={{
                        assessmentId: assessment.id,
                        attemptId: att.id,
                      }}
                    >
                      <Button size="sm" className="text-xs gap-1.5">
                        <PlayCircle className="size-3.5" />
                        Tiếp tục
                      </Button>
                    </Link>
                  )}
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
export default AssessmentLaunchPage
