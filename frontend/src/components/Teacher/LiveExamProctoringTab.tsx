import { useQuery } from "@tanstack/react-query"
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Eye,
  RefreshCw,
  ShieldAlert,
  Smile,
  Sparkles,
  Users,
  Wifi,
} from "lucide-react"
import { useState } from "react"
import {
  type ClassMonitoringSessionItem,
  type LiveSessionMonitoringItem,
  type TeacherAlertItem,
  TeacherService,
} from "@/client/teacherService"
import { LiveStudentInspectorSheet } from "@/components/Teacher/LiveStudentInspectorSheet"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

interface LiveExamProctoringTabProps {
  classId: string
  realtimeAlerts: TeacherAlertItem[]
  onAcknowledgeAlert?: (alertId: string) => void
  onResolveAlert?: (alertId: string) => void
  onOpenMonitoringReport: (
    sessionId: string,
    studentName: string,
    assessmentTitle: string,
  ) => void
}

const EXPRESSION_LABELS: Record<string, string> = {
  neutral_focused: "Tập trung bình thường",
  talking_or_whispering: "Cử động miệng / nói chuyện",
  anxious_tense: "Căng thẳng / lo âu",
  smiling_distracted: "Biểu cảm phân tâm",
}

export function LiveExamProctoringTab({
  classId,
  realtimeAlerts,
  onAcknowledgeAlert,
  onResolveAlert,
  onOpenMonitoringReport,
}: LiveExamProctoringTabProps) {
  const [inspectSession, setInspectSession] =
    useState<LiveSessionMonitoringItem | null>(null)
  const [inspectorOpen, setInspectorOpen] = useState(false)

  const {
    data: liveSessions = [],
    isLoading: isLiveLoading,
    refetch: refetchLive,
  } = useQuery({
    queryKey: ["teacherLiveMonitoring", classId],
    queryFn: () => TeacherService.getLiveMonitoring(classId),
    enabled: Boolean(classId),
    refetchInterval: 4000,
  })

  const { data: classSessions = [], isLoading: isHistoryLoading } = useQuery({
    queryKey: ["teacherClassMonitoringSessions", classId],
    queryFn: () => TeacherService.getClassMonitoringSessions(classId, 30),
    enabled: Boolean(classId),
    refetchInterval: 8000,
  })

  const { data: alertsData } = useQuery({
    queryKey: ["teacherProctoringAlerts", classId],
    queryFn: () =>
      TeacherService.getAlerts(classId, "ACTIVE", undefined, 1, 20),
    enabled: Boolean(classId),
    refetchInterval: 5000,
  })

  const activeAlerts = alertsData?.items ?? realtimeAlerts

  const flaggedCount = liveSessions.filter(
    (s) =>
      s.attention_status === "REVIEW_SUGGESTED" ||
      (s.violation_count ?? 0) > 0 ||
      s.recent_anomalies_count > 0,
  ).length

  const autoSubmittedSessions = classSessions.filter((s) =>
    Boolean(s.auto_submitted_reason),
  )

  return (
    <div data-testid="live-exam-proctoring-tab" className="space-y-6">
      {/* Header KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <Card className="p-4 flex items-center justify-between">
          <div>
            <p className="text-xs text-muted-foreground">Đang làm bài thi</p>
            <p className="text-2xl font-bold font-mono">
              {liveSessions.length}
            </p>
          </div>
          <Users
            className="size-7 text-primary opacity-80"
            aria-hidden="true"
          />
        </Card>

        <Card className="p-4 flex items-center justify-between">
          <div>
            <p className="text-xs text-muted-foreground">
              Cảnh báo AI / Vi phạm
            </p>
            <p className="text-2xl font-bold font-mono text-warning">
              {flaggedCount}
            </p>
          </div>
          <AlertTriangle
            className="size-7 text-warning opacity-80"
            aria-hidden="true"
          />
        </Card>

        <Card className="p-4 flex items-center justify-between">
          <div>
            <p className="text-xs text-muted-foreground">
              Tự động nộp bài (3/3)
            </p>
            <p className="text-2xl font-bold font-mono text-destructive">
              {autoSubmittedSessions.length}
            </p>
          </div>
          <ShieldAlert
            className="size-7 text-destructive opacity-80"
            aria-hidden="true"
          />
        </Card>
      </div>

      {/* Live Student Cards */}
      <div className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-foreground">
              Sinh viên đang thi trực tiếp ({liveSessions.length})
            </h3>
            <p className="text-xs text-muted-foreground">
              Chọn &ldquo;Kiểm tra trực tiếp&rdquo; để xem camera, ánh mắt, biểu
              cảm và gửi nhắc nhở theo thời gian thực.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="h-8 text-xs gap-1.5"
            onClick={() => void refetchLive()}
          >
            <RefreshCw className="size-3.5" aria-hidden="true" />
            Làm mới
          </Button>
        </div>

        {isLiveLoading ? (
          <div className="grid gap-3 md:grid-cols-2">
            <Skeleton className="h-44 w-full rounded-xl" />
            <Skeleton className="h-44 w-full rounded-xl" />
          </div>
        ) : liveSessions.length === 0 ? (
          <Card className="border-dashed p-8 text-center space-y-2">
            <Camera className="size-8 mx-auto text-muted-foreground" />
            <p className="text-sm font-semibold">
              Hiện chưa có sinh viên nào đang làm bài thi
            </p>
            <p className="text-xs text-muted-foreground">
              Khi sinh viên bắt đầu làm bài kiểm tra / bài thi có bật camera,
              thẻ giám sát từng sinh viên sẽ tự động hiển thị tại đây.
            </p>
          </Card>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {liveSessions.map((item) => {
              const violCount = item.violation_count ?? 0
              const maxViol = item.max_violations ?? 3
              const hasWarning =
                violCount > 0 ||
                item.recent_anomalies_count > 0 ||
                item.attention_status === "REVIEW_SUGGESTED"

              return (
                <Card
                  key={item.session_id}
                  data-testid="live-exam-student-card"
                  className={`p-4 space-y-3 ${
                    hasWarning ? "border-warning/60" : ""
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-bold text-sm text-foreground truncate">
                          {item.student_name}
                        </span>
                        {item.is_student_connected && (
                          <Badge
                            variant="outline"
                            className="text-[10px] border-success/40 bg-success/10 text-success gap-1"
                          >
                            <Wifi className="size-2.5" aria-hidden="true" />
                            Trực tuyến
                          </Badge>
                        )}
                      </div>
                      <p className="text-xs text-muted-foreground truncate">
                        {item.assessment_title}
                      </p>
                    </div>

                    <Badge
                      variant={violCount > 0 ? "destructive" : "outline"}
                      className="text-xs font-mono shrink-0"
                    >
                      Vi phạm: {violCount}/{maxViol}
                    </Badge>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <Badge variant="secondary" className="gap-1">
                      <Camera className="size-3" aria-hidden="true" />
                      {item.camera_state === "camera_stream_started"
                        ? "Camera đang bật"
                        : item.camera_state}
                    </Badge>

                    {item.latest_gaze_direction && (
                      <Badge
                        variant="outline"
                        className={`gap-1 ${
                          item.latest_gaze_direction !== "forward"
                            ? "border-warning/50 text-warning"
                            : ""
                        }`}
                      >
                        <Eye className="size-3" aria-hidden="true" />
                        Ánh mắt: {item.latest_gaze_direction}
                      </Badge>
                    )}

                    {item.latest_expression && (
                      <Badge
                        variant="outline"
                        className={`gap-1 ${
                          item.latest_expression !== "neutral_focused"
                            ? "border-warning/50 text-warning"
                            : ""
                        }`}
                      >
                        <Smile className="size-3" aria-hidden="true" />
                        {EXPRESSION_LABELS[item.latest_expression] ||
                          item.latest_expression}
                      </Badge>
                    )}

                    {item.recent_anomalies_count > 0 && (
                      <Badge
                        variant="outline"
                        className="border-warning/50 bg-warning/10 text-warning"
                      >
                        {item.recent_anomalies_count} tín hiệu AI
                      </Badge>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center justify-end gap-2 pt-1 border-t border-border/60">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="h-8 text-xs gap-1"
                      onClick={() =>
                        onOpenMonitoringReport(
                          item.session_id,
                          item.student_name,
                          item.assessment_title,
                        )
                      }
                    >
                      <Sparkles className="size-3.5" aria-hidden="true" />
                      Báo cáo AI
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      className="h-8 text-xs gap-1.5 font-semibold"
                      onClick={() => {
                        setInspectSession(item)
                        setInspectorOpen(true)
                      }}
                    >
                      <Eye className="size-3.5" aria-hidden="true" />
                      Kiểm tra trực tiếp
                    </Button>
                  </div>
                </Card>
              )
            })}
          </div>
        )}
      </div>

      {/* Active AI & Proctoring Alerts */}
      {activeAlerts.length > 0 && (
        <Card className="p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold flex items-center gap-1.5">
              <AlertTriangle
                className="size-4 text-warning"
                aria-hidden="true"
              />
              Cảnh báo AI &amp; Giám sát thi đang mở ({activeAlerts.length})
            </h3>
          </div>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {activeAlerts.map((alert) => {
              const monSessId =
                alert.signal_data?.monitoring_session_id ||
                alert.signal_data?.session_id
              return (
                <div
                  key={alert.id}
                  className="rounded-lg border p-3 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                >
                  <div className="space-y-0.5 min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <Badge
                        variant={
                          alert.severity === "CRITICAL" ||
                          alert.severity === "HIGH"
                            ? "destructive"
                            : "outline"
                        }
                        className="text-[10px]"
                      >
                        {alert.severity}
                      </Badge>
                      <span className="font-semibold text-foreground">
                        {alert.title}
                      </span>
                    </div>
                    <p className="text-muted-foreground">{alert.message}</p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {monSessId && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs gap-1"
                        onClick={() =>
                          onOpenMonitoringReport(
                            String(monSessId),
                            alert.student_name || "Sinh viên",
                            alert.signal_data?.assessment_title || "Bài thi",
                          )
                        }
                      >
                        <Sparkles className="size-3" aria-hidden="true" />
                        Xem chi tiết
                      </Button>
                    )}
                    {onAcknowledgeAlert && alert.status === "ACTIVE" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="h-7 text-xs"
                        onClick={() => onAcknowledgeAlert(alert.id)}
                      >
                        Đã xem
                      </Button>
                    )}
                    {onResolveAlert && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="h-7 text-xs gap-1 text-success"
                        onClick={() => onResolveAlert(alert.id)}
                      >
                        <CheckCircle2 className="size-3" aria-hidden="true" />
                        Đóng
                      </Button>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </Card>
      )}

      {/* Historical / Recent Exam Sessions */}
      {!isHistoryLoading && classSessions.length > 0 && (
        <Card className="p-4 space-y-3">
          <h3 className="text-sm font-bold text-foreground">
            Phiên giám sát gần đây ({classSessions.length})
          </h3>
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {classSessions.map((sess: ClassMonitoringSessionItem) => (
              <div
                key={sess.session_id}
                className="rounded-lg border px-3 py-2 text-xs flex flex-wrap items-center justify-between gap-2"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-foreground">
                      {sess.student_name}
                    </span>
                    <Badge variant="outline" className="text-[10px]">
                      {sess.status}
                    </Badge>
                    {(sess.violation_count ?? 0) > 0 && (
                      <Badge
                        variant="destructive"
                        className="text-[10px] font-mono"
                      >
                        Vi phạm: {sess.violation_count}/
                        {sess.max_violations ?? 3}
                      </Badge>
                    )}
                    {sess.auto_submitted_reason && (
                      <Badge variant="destructive" className="text-[10px]">
                        Tự động nộp bài
                      </Badge>
                    )}
                  </div>
                  <p className="text-muted-foreground">
                    {sess.assessment_title} • {sess.anomalies_count} tín hiệu AI
                    • Bắt đầu:{" "}
                    {new Date(sess.started_at).toLocaleString("vi-VN")}
                  </p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 text-xs gap-1 shrink-0"
                  onClick={() =>
                    onOpenMonitoringReport(
                      sess.session_id,
                      sess.student_name,
                      sess.assessment_title,
                    )
                  }
                >
                  <Sparkles className="size-3" aria-hidden="true" />
                  Báo cáo AI
                </Button>
              </div>
            ))}
          </div>
        </Card>
      )}

      <LiveStudentInspectorSheet
        open={inspectorOpen}
        onOpenChange={setInspectorOpen}
        session={inspectSession}
        onOpenFullReport={(sid, name, title) => {
          setInspectorOpen(false)
          onOpenMonitoringReport(sid, name, title)
        }}
      />
    </div>
  )
}
