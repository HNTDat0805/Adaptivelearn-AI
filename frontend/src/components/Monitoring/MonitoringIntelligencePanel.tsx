import { useQuery } from "@tanstack/react-query"
import {
  Activity,
  AlertCircle,
  Brain,
  Camera,
  Clock,
  Compass,
  Eye,
  ShieldAlert,
  Users,
} from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import {
  type MonitoringAggregateDTO,
  MonitoringService,
  type MonitoringSessionDetailDTO,
} from "@/services/monitoringService"

interface MonitoringIntelligencePanelProps {
  sessionId: string
  studentName?: string
  assessmentTitle?: string
}

const OBSERVATION_STATUS_MAP: Record<
  string,
  {
    label: string
    variant: "outline" | "secondary" | "destructive" | "default"
    className: string
  }
> = {
  NORMAL_OBSERVATION: {
    label: "Quan sát bình thường",
    variant: "outline",
    className: "border-success/40 bg-success/10 text-success",
  },
  OBSERVATION_REQUIRES_ATTENTION: {
    label: "Quan sát cần chú ý",
    variant: "outline",
    className: "border-warning/50 bg-warning/15 text-warning",
  },
  INSUFFICIENT_OBSERVATION_DATA: {
    label: "Thiếu dữ liệu quan sát",
    variant: "secondary",
    className: "",
  },
  MONITORING_UNAVAILABLE: {
    label: "Giám sát không khả dụng",
    variant: "destructive",
    className: "",
  },
}

const QUALITY_LABELS: Record<string, string> = {
  HIGH: "Cao",
  MEDIUM: "Trung bình",
  LOW: "Thấp",
  INSUFFICIENT: "Chưa đủ dữ liệu",
}

const SEGMENT_COLORS: Record<string, { bg: string; label: string }> = {
  FACE_PRESENT: { bg: "bg-success/80", label: "Có khuôn mặt" },
  NO_FACE_DETECTED: { bg: "bg-warning/80", label: "Không thấy khuôn mặt" },
  MULTIPLE_FACES_DETECTED: {
    bg: "bg-destructive/80",
    label: "Nhiều khuôn mặt",
  },
  LOW_VISIBILITY: {
    bg: "bg-amber-400/70",
    label: "Ánh sáng yếu / tương phản thấp",
  },
  CAMERA_IMAGE_UNUSABLE: {
    bg: "bg-orange-500/70",
    label: "Hình ảnh camera không dùng được",
  },
  CAMERA_DISABLED: { bg: "bg-muted-foreground/40", label: "Đã tắt camera" },
  CAMERA_STREAM_INTERRUPTED: {
    bg: "bg-warning/60",
    label: "Gián đoạn luồng camera",
  },
  CAMERA_UNAVAILABLE: { bg: "bg-muted-foreground/50", label: "Mất camera" },
}

const DIRECTION_LABELS: Record<string, string> = {
  forward: "Nhìn thẳng",
  left: "Quay trái",
  right: "Quay phải",
  up: "Ngửa đầu",
  down: "Cúi đầu",
}

const EVENT_TYPE_LABELS: Record<string, string> = {
  FACE_PRESENT: "Phát hiện khuôn mặt",
  NO_FACE_DETECTED: "Không phát hiện khuôn mặt",
  FACE_ABSENT: "Vắng mặt trong khung hình",
  MULTIPLE_FACES_DETECTED: "Nhiều khuôn mặt cùng lúc",
  MULTIPLE_FACES: "Nhiều khuôn mặt",
  HEAD_DIRECTION_CHANGED: "Thay đổi hướng đầu",
  HEAD_AWAY: "Quay đầu lệch màn hình",
  HEAD_DOWN: "Cúi đầu xuống",
  HEAD_FORWARD: "Đầu hướng về màn hình",
  POSSIBLE_OFF_SCREEN_GAZE: "Ước lượng hướng nhìn lệch màn hình",
  GAZE_AWAY_FROM_SCREEN: "Hướng nhìn ước lượng ngoài màn hình",
  GAZE_FORWARD: "Hướng nhìn ước lượng về màn hình",
  ATTENTION_DIVERTED: "Tín hiệu đầu/mắt lệch màn hình ước lượng",
  FACIAL_EXPRESSION_DETECTED: "Biểu cảm gương mặt cần chú ý",
  MOUTH_ACTIVITY_DETECTED: "Cử động miệng / trao đổi kéo dài",
  CAMERA_DISABLED: "Người học chủ động tắt camera",
  CAMERA_UNAVAILABLE: "Camera không khả dụng",
  CAMERA_OCCLUDED: "Nghi ngờ che ống kính camera (heuristic)",
  LOW_VISIBILITY: "Ánh sáng yếu / tương phản thấp",
  CAMERA_IMAGE_UNUSABLE: "Hình ảnh camera không sử dụng được",
  CAMERA_STREAM_INTERRUPTED: "Luồng camera bị gián đoạn",
  CAMERA_STATE_CHANGED: "Trạng thái Camera thay đổi",
  EYES_CLOSED: "Nhắm mắt ngắn",
  PROLONGED_EYE_CLOSURE: "Nhắm mắt kéo dài",
  LOW_DETECTION_CONFIDENCE: "Độ tin cậy nhận diện thấp",
  FACE_DETECTION_UNCERTAIN: "Nhận diện khuôn mặt chưa chắc chắn",
  WINDOW_BLUR: "Rời tiêu điểm cửa sổ",
  WINDOW_FOCUS: "Quay lại cửa sổ buổi học",
  TAB_SWITCH: "Chuyển tab trình duyệt",
  EXAM_VIOLATION_WARNING: "Cảnh báo rời màn hình / tắt camera khi thi",
  EXAM_AUTO_SUBMITTED: "Hệ thống tự động nộp bài khi chạm giới hạn cảnh báo",
  ANOMALY_SUSTAINED_ABSENCE: "Tín hiệu tổng hợp: vắng mặt kéo dài",
  ANOMALY_MULTIPLE_PERSONS: "Tín hiệu tổng hợp: nhiều khuôn mặt",
  ANOMALY_CAMERA_DROPOUT: "Tín hiệu tổng hợp: gián đoạn/chất lượng camera",
  ANOMALY_STREAM_INTERRUPTED: "Tín hiệu tổng hợp: ngắt luồng camera",
  ANOMALY_REPEATED_STATE: "Tín hiệu tổng hợp: lặp trạng thái quan sát",
}

function renderStatusBadge(statusKey?: string | null) {
  const cfg = OBSERVATION_STATUS_MAP[statusKey || ""] ?? {
    label: statusKey || "Thiếu dữ liệu quan sát",
    variant: "secondary" as const,
    className: "",
  }
  return (
    <Badge variant={cfg.variant} className={`text-xs ${cfg.className}`}>
      {cfg.label}
    </Badge>
  )
}

function buildRealtimeDeterministicReport(
  aggregate: MonitoringAggregateDTO | null,
  detail: MonitoringSessionDetailDTO | undefined,
): string | null {
  if (!aggregate && !detail) return null
  const anomalyCount = detail?.anomalies_count ?? 0
  const requiresAttention =
    aggregate?.observation_status === "OBSERVATION_REQUIRES_ATTENTION" ||
    anomalyCount > 0
  if (!requiresAttention && (detail?.signals_count ?? 0) === 0) {
    return null
  }
  const parts: string[] = []
  if (requiresAttention) {
    parts.push(
      `Hệ thống phát hiện ${anomalyCount > 0 ? `${anomalyCount} tín hiệu bất thường` : "dấu hiệu cần chú ý"} trong thời gian thực.`,
    )
  } else {
    parts.push("Phiên quan sát đang hoạt động ổn định trong thời gian thực.")
  }
  if (aggregate) {
    if (aggregate.multiple_face_occurrences > 0) {
      parts.push(
        `Ghi nhận ${aggregate.multiple_face_occurrences} lần xuất hiện nhiều khuôn mặt trong khung hình.`,
      )
    }
    if (aggregate.no_face_duration_seconds > 0) {
      parts.push(
        `Tổng thời gian vắng mặt khỏi khung hình: ${aggregate.no_face_duration_seconds}s (hiện diện: ${aggregate.face_presence_duration_seconds}s).`,
      )
    }
    if (aggregate.possible_off_screen_gaze_duration_seconds > 0) {
      parts.push(
        `Thời lượng hướng nhìn/hướng đầu lệch màn hình (ước lượng): ${aggregate.possible_off_screen_gaze_duration_seconds}s.`,
      )
    }
  }
  return parts.join(" ")
}

function RealtimeSummaryCard({
  aggregate,
  detail,
}: {
  aggregate: MonitoringAggregateDTO | null
  detail: MonitoringSessionDetailDTO | undefined
}) {
  const autoReportText = buildRealtimeDeterministicReport(aggregate, detail)
  return (
    <Card className="p-4 space-y-4 border-primary/25 bg-card">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <Brain className="size-4 text-primary" aria-hidden="true" />
          <h3 className="font-semibold text-sm text-foreground">
            Tóm tắt Quan sát Thời gian thực
          </h3>
          <Badge variant="outline" className="text-xs">
            Tự động theo quy tắc
          </Badge>
        </div>
      </div>

      {autoReportText ? (
        <div className="rounded-lg bg-muted/50 border p-3.5 text-sm leading-relaxed text-foreground space-y-1.5">
          <div className="font-semibold text-xs text-primary flex items-center gap-1.5">
            <Brain className="size-3.5 shrink-0" aria-hidden="true" />
            <span>Báo cáo phân tích thời gian thực tự động</span>
          </div>
          <p className="max-w-[50ch]">{autoReportText}</p>
        </div>
      ) : (
        <div className="rounded-lg border border-dashed p-4 text-xs text-muted-foreground flex items-center gap-2">
          <Brain
            className="size-4 shrink-0 text-primary/70"
            aria-hidden="true"
          />
          <span>
            Hệ thống đang theo dõi thời gian thực và sẽ tự động tổng hợp báo cáo
            khi có dữ liệu quan sát.
          </span>
        </div>
      )}
    </Card>
  )
}

export function MonitoringIntelligencePanel({
  sessionId,
  studentName,
  assessmentTitle,
}: MonitoringIntelligencePanelProps) {
  const {
    data: detail,
    isLoading: loadingDetail,
    isError: errorDetail,
    error: detailErrObj,
  } = useQuery({
    queryKey: ["monitoringSessionDetail", sessionId],
    queryFn: () => MonitoringService.getSessionDetail(sessionId),
    enabled: Boolean(sessionId),
    refetchInterval: (query) =>
      query.state.data?.status === "ACTIVE" ? 4000 : false,
  })

  const { data: eventsData } = useQuery({
    queryKey: ["monitoringSessionEvents", sessionId],
    queryFn: () => MonitoringService.listSessionEvents(sessionId, 30, 0),
    enabled: Boolean(sessionId),
    refetchInterval: () => (detail?.status === "ACTIVE" ? 5000 : false),
  })

  const {
    data: analysesData,
    isLoading: loadingAnalyses,
    isError: errorAnalyses,
  } = useQuery({
    queryKey: ["monitoringSessionAnalyses", sessionId],
    queryFn: () => MonitoringService.listSessionAnalyses(sessionId),
    enabled: Boolean(sessionId),
    refetchInterval: () => (detail?.status === "ACTIVE" ? 4000 : false),
  })

  if (loadingDetail || loadingAnalyses) {
    return (
      <div className="space-y-4 py-2">
        <Skeleton className="h-20 w-full rounded-lg" />
        <Skeleton className="h-32 w-full rounded-lg" />
        <Skeleton className="h-48 w-full rounded-lg" />
      </div>
    )
  }

  if (errorDetail || errorAnalyses) {
    const errMsg =
      detailErrObj instanceof Error
        ? detailErrObj.message
        : "Không thể tải dữ liệu quan sát từ máy chủ."
    return (
      <div
        data-testid="monitoring-intelligence-error"
        className="rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-xs text-destructive space-y-1"
      >
        <div className="font-semibold flex items-center gap-1.5">
          <AlertCircle className="size-4 shrink-0" aria-hidden="true" />
          Lỗi tải thông tin quan sát phiên
        </div>
        <p>{errMsg}</p>
      </div>
    )
  }

  const aggregate: MonitoringAggregateDTO | null =
    analysesData?.aggregate ?? null
  const totalSegDur = Math.max(
    1,
    (aggregate?.timeline_segments ?? []).reduce(
      (sum, seg) => sum + Math.max(0.5, seg.duration_seconds),
      0,
    ),
  )

  return (
    <div
      data-testid="monitoring-intelligence-panel"
      className="space-y-5 text-sm"
    >
      {/* Ethical Guardrail Reminder */}
      <div className="rounded-lg border border-warning/35 bg-warning/10 p-3 text-xs space-y-1">
        <div className="font-semibold flex items-center gap-1.5 text-foreground">
          <ShieldAlert className="size-4 text-warning" aria-hidden="true" />
          Nguyên tắc Đạo đức Giám sát: Tín hiệu Quan sát ≠ Kết luận Gian lận
        </div>
        <p className="text-xs text-muted-foreground leading-relaxed">
          Mọi thông số quan sát qua camera (khuôn mặt, hướng đầu, hướng nhìn) và
          báo cáo tổng hợp chỉ phục vụ giảng viên xem xét hỗ trợ người học. Hệ
          thống không tự động trừ điểm hay kết luận vi phạm.
        </p>
      </div>

      {/* Header Status Summary */}
      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="font-bold text-base text-foreground">
              {studentName || "Người học"}
            </div>
            <div className="text-xs text-muted-foreground">
              {assessmentTitle ? `${assessmentTitle} • ` : ""}
              Phiên:{" "}
              <span className="font-mono">{sessionId.slice(0, 8)}...</span> •
              Trạng thái phiên:{" "}
              <strong className="text-foreground">
                {detail?.status || "N/A"}
              </strong>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {renderStatusBadge(aggregate?.observation_status)}
            <Badge variant="outline" className="text-xs">
              Chất lượng:{" "}
              {QUALITY_LABELS[aggregate?.observation_data_quality || ""] ||
                aggregate?.observation_data_quality ||
                "N/A"}
            </Badge>
          </div>
        </div>

        {/* Core Observational KPIs */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-1 text-xs">
          <div className="rounded-lg border p-2.5">
            <div className="text-muted-foreground flex items-center gap-1">
              <Clock className="size-3" aria-hidden="true" /> Có / Vắng mặt
            </div>
            <div className="font-bold mt-1 font-mono text-foreground">
              {aggregate?.face_presence_duration_seconds ?? 0}s /{" "}
              {aggregate?.no_face_duration_seconds ?? 0}s
            </div>
          </div>
          <div className="rounded-lg border p-2.5">
            <div className="text-muted-foreground flex items-center gap-1">
              <Users className="size-3" aria-hidden="true" /> Nhiều khuôn mặt
            </div>
            <div className="font-bold mt-1 font-mono text-foreground">
              {aggregate?.multiple_face_occurrences ?? 0} lần
            </div>
          </div>
          <div className="rounded-lg border p-2.5">
            <div className="text-muted-foreground flex items-center gap-1">
              <Eye className="size-3" aria-hidden="true" /> Nhìn lệch (ước
              lượng)
            </div>
            <div className="font-bold mt-1 font-mono text-foreground">
              {aggregate?.possible_off_screen_gaze_duration_seconds ?? 0}s
            </div>
          </div>
          <div className="rounded-lg border p-2.5">
            <div className="text-muted-foreground flex items-center gap-1">
              <Camera className="size-3" aria-hidden="true" /> Độ tin cậy TB
            </div>
            <div className="font-bold mt-1 font-mono text-foreground">
              {aggregate
                ? `${Math.round(aggregate.average_detection_confidence * 100)}%`
                : "N/A"}
            </div>
          </div>
        </div>
      </Card>

      {/* Face Presence Timeline */}
      <Card className="p-4 space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <h3 className="font-semibold text-sm flex items-center gap-1.5">
            <Activity className="size-4 text-primary" aria-hidden="true" />
            Dòng thời gian Hiện diện Khuôn mặt &amp; Hướng đầu
          </h3>
          <span className="text-xs text-muted-foreground">
            Đổi hướng đầu: {aggregate?.head_direction_changes ?? 0} lần
          </span>
        </div>

        {aggregate && aggregate.timeline_segments.length > 0 ? (
          <div className="space-y-2">
            <div className="h-4 w-full rounded-full overflow-hidden flex bg-muted border">
              {aggregate.timeline_segments.map((seg, idx) => {
                const style = SEGMENT_COLORS[seg.status] ?? {
                  bg: "bg-secondary",
                  label: seg.status,
                }
                const pct = Math.max(
                  2,
                  (Math.max(0.5, seg.duration_seconds) / totalSegDur) * 100,
                )
                return (
                  <div
                    key={`${seg.status}-${idx}`}
                    className={`${style.bg} h-full transition-[width] duration-300`}
                    style={{ width: `${pct}%` }}
                    title={`${style.label}: ${seg.duration_seconds}s (${seg.events_count} tín hiệu)`}
                  />
                )
              })}
            </div>
            <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
              {Object.entries(SEGMENT_COLORS).map(([key, item]) => (
                <span key={key} className="inline-flex items-center gap-1.5">
                  <span className={`size-2.5 rounded-sm ${item.bg}`} />
                  {item.label}
                </span>
              ))}
            </div>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            Chưa đủ phân đoạn hiện diện để dựng dòng thời gian.
          </p>
        )}

        {/* Head Direction Distribution */}
        {aggregate &&
          Object.keys(aggregate.head_direction_distribution).length > 0 && (
            <div className="pt-2 border-t flex flex-wrap items-center gap-2 text-xs">
              <span className="text-muted-foreground flex items-center gap-1">
                <Compass className="size-3.5" aria-hidden="true" />
                Phân bố hướng đầu:
              </span>
              {Object.entries(aggregate.head_direction_distribution).map(
                ([dir, cnt]) => (
                  <Badge key={dir} variant="secondary" className="text-xs">
                    {DIRECTION_LABELS[dir] || dir}: {cnt}
                  </Badge>
                ),
              )}
            </div>
          )}
      </Card>

      {/* Realtime Deterministic Summary Card */}
      <RealtimeSummaryCard aggregate={aggregate} detail={detail} />

      {/* Chronological Canonical Monitoring Events */}
      {eventsData && eventsData.items.length > 0 && (
        <Card className="p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-semibold text-sm">
              Sự kiện Chuẩn hóa ({eventsData.total})
            </h3>
            <span className="text-xs text-muted-foreground">
              Tóm tắt bằng chứng thời gian (chỉ tham khảo)
            </span>
          </div>
          <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1">
            {eventsData.items.map((ev) => (
              <div
                key={ev.event_id}
                className="rounded border px-2.5 py-2 text-xs space-y-1 bg-muted/20"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-foreground">
                    {EVENT_TYPE_LABELS[ev.legacy_signal_type || ev.type] ||
                      ev.type}
                  </span>
                  <span className="text-xs text-muted-foreground font-mono">
                    {Math.round(ev.confidence * 100)}% ·{" "}
                    {new Date(ev.occurred_at).toLocaleTimeString("vi-VN")}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground">
                  {ev.evidence_summary}
                </p>
                {ev.source_observation_ids.length > 0 && (
                  <p className="text-xs font-mono text-muted-foreground">
                    Bằng chứng ({ev.source_observation_ids.length}):{" "}
                    {ev.source_observation_ids.slice(0, 3).join(", ")}
                  </p>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Chronological Observation Events Timeline */}
      <Card className="p-4 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="font-semibold text-sm">
            Nhật ký Tín hiệu Quan sát Gần đây ({detail?.signals_count ?? 0})
          </h3>
          <span className="text-xs text-muted-foreground">
            Không lưu hình ảnh hay dữ liệu sinh trắc học
          </span>
        </div>

        {detail && detail.recent_signals.length > 0 ? (
          <div className="max-h-56 overflow-y-auto space-y-1.5 pr-1">
            {detail.recent_signals.map((sig) => (
              <div
                key={sig.id}
                className="flex items-center justify-between gap-2 rounded border px-2.5 py-1.5 text-xs"
              >
                <div className="min-w-0">
                  <span className="font-medium text-foreground">
                    {EVENT_TYPE_LABELS[sig.signal_type] || sig.signal_type}
                  </span>
                  {sig.signal_value && (
                    <span className="text-muted-foreground ml-1.5 font-mono text-xs">
                      ({sig.signal_value})
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2 shrink-0 text-xs text-muted-foreground font-mono">
                  <span>{Math.round(sig.confidence * 100)}%</span>
                  <span>
                    {new Date(sig.timestamp).toLocaleTimeString("vi-VN")}
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            Chưa có tín hiệu quan sát nào được ghi nhận cho phiên này.
          </p>
        )}
      </Card>
    </div>
  )
}
