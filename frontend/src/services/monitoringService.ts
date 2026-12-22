/**
 * Frontend API client for Phase 9 AI Observational Monitoring (Aggregates,
 * Gemini AI Analysis, Configuration, and Audit Logs).
 */

import { client } from "@/client/client.gen"
import type {
  AssessmentResultResponse,
  AttemptStatus,
  SubmitAnswerItem,
} from "@/client/types.gen"
import type { ServerMonitoringConfigDTO } from "@/lib/monitoring/config"

export interface ObservationSignalDTO {
  id: string
  session_id: string
  attempt_id: string | null
  student_id: string
  signal_type: string
  signal_value: string | null
  confidence: number
  timestamp: string
  source: string
  client_event_id?: string | null
  signal_metadata: Record<string, unknown> | null
}

export interface MonitoringSessionDetailDTO {
  id: string
  attempt_id: string | null
  classroom_session_id?: string | null
  student_id: string
  status: string
  camera_state: string
  started_at: string
  stopped_at: string | null
  paused_at?: string | null
  resumed_at?: string | null
  total_paused_seconds?: number
  proctoring_transport?: "websocket" | "http_polling"
  signals_count: number
  anomalies_count: number
  recent_signals: ObservationSignalDTO[]
}

export interface TimelineSegmentDTO {
  status: string
  start: string
  end: string
  duration_seconds: number
  events_count: number
}

export interface IntervalAccountingDTO {
  active_observed_seconds: number
  face_presence_seconds: number
  no_face_seconds: number
  off_screen_gaze_seconds: number
  head_down_seconds: number
  eye_closure_seconds: number
  low_visibility_seconds: number
  camera_inactive_seconds: number
  missing_gap_seconds: number
  credit_cap_trimmed_seconds: number
  excluded_signal_count: number
}

export interface LongWindowTrendsDTO {
  window_seconds: number
  window_start: string
  window_end: string
  alerts_generated: number
  observed_seconds: number
  channel_seconds: Record<string, number>
  channel_ratios: Record<string, number>
  disclaimer: string
}

export interface MonitoringAggregateDTO {
  id: string
  session_id: string
  attempt_id: string | null
  student_id: string
  window_start: string
  window_end: string
  total_monitoring_duration_seconds: number
  face_presence_duration_seconds: number
  no_face_duration_seconds: number
  multiple_face_occurrences: number
  head_direction_changes: number
  possible_off_screen_gaze_duration_seconds: number
  average_detection_confidence: number
  camera_availability_ratio: number
  low_confidence_count: number
  total_events_count: number
  observation_data_quality: "HIGH" | "MEDIUM" | "LOW" | "INSUFFICIENT" | string
  observation_status:
    | "NORMAL_OBSERVATION"
    | "OBSERVATION_REQUIRES_ATTENTION"
    | "INSUFFICIENT_OBSERVATION_DATA"
    | "MONITORING_UNAVAILABLE"
    | string
  event_counts: Record<string, number>
  head_direction_distribution: Record<string, number>
  timeline_segments: TimelineSegmentDTO[]
  interval_accounting?: IntervalAccountingDTO | null
  long_window_trends?: LongWindowTrendsDTO | null
  created_at: string
  updated_at: string
}

export interface GeminiObservationItemDTO {
  event_type: string
  frequency: number
  time_range: { start: string; end: string }
  confidence: number
  interpretation: string
}

export interface GeminiRecommendationItemDTO {
  action: string
  reason: string
  priority: "low" | "medium" | "high" | string
}

export interface GeminiStructuredOutputDTO {
  session_id: string
  analysis_summary: string
  observations: GeminiObservationItemDTO[]
  engagement_signals: {
    face_presence: string
    head_direction: string
    possible_off_screen_gaze: string
    data_quality: string
  }
  recommendations: GeminiRecommendationItemDTO[]
  limitations: string[]
}

export interface GeminiAnalysisDTO {
  id: string
  session_id: string
  aggregate_id: string | null
  student_id: string
  requested_by_user_id: string | null
  status:
    | "PENDING"
    | "COMPLETED"
    | "FAILED"
    | "SKIPPED_DISABLED"
    | "CIRCUIT_OPEN"
    | string
  model_name: string
  prompt_version: string
  input_payload_bytes: number
  analysis_summary: string | null
  structured_output: GeminiStructuredOutputDTO | null
  observation_status: string | null
  error_code: string | null
  error_message: string | null
  retry_count: number
  latency_ms: number | null
  analyzed_at: string | null
  created_at: string
  updated_at: string
}

export interface MonitoringSessionAnalysesDTO {
  session_id: string
  aggregate: MonitoringAggregateDTO | null
  analyses: GeminiAnalysisDTO[]
}

export interface MonitoringVersionInfoDTO {
  default_schema_version: string
  supported_schema_versions: string[]
  default_model_version: string
  supported_model_versions: string[]
  default_client_processing_version: string
  supported_client_processing_versions: string[]
}

export interface MonitoringEventDTO {
  event_id: string
  session_id: string
  type:
    | "NORMAL_OBSERVATION"
    | "POSSIBLE_ATTENTION_DROP"
    | "PROLONGED_ABSENCE_SIGNAL"
    | "MULTIPLE_PERSON_SIGNAL"
    | "CAMERA_QUALITY_WARNING"
    | "INSUFFICIENT_EVIDENCE"
    | string
  event_type: string
  legacy_signal_type?: string | null
  occurred_at: string
  confidence: number
  evidence_summary: string
  source_observation_ids: string[]
  schema_version: string
  model_version: string
}

export interface MonitoringEventListDTO {
  session_id: string
  items: MonitoringEventDTO[]
  total: number
  limit: number
  offset: number
}

export type AttemptViolationType =
  | "TAB_SWITCH"
  | "WINDOW_BLUR"
  | "CAMERA_OFF"
  | "CAMERA_INTERRUPTED"
  | "CAMERA_PERMISSION_DENIED"
  | "CAMERA_OCCLUDED"

export interface AttemptViolationEventDTO {
  violation_number: number
  violation_type: AttemptViolationType | string
  detail?: string
  occurred_at: string
}

export interface AttemptViolationResponseDTO {
  attempt_id: string
  violation_count: number
  max_violations: number
  remaining_warnings: number
  limit_reached: boolean
  auto_submitted: boolean
  attempt_status: AttemptStatus
  auto_submitted_reason?: string | null
  violation_events: AttemptViolationEventDTO[]
  result?: AssessmentResultResponse | null
}

export const MonitoringService = {
  async getVersions(): Promise<MonitoringVersionInfoDTO> {
    const res = await client.instance.get<MonitoringVersionInfoDTO>(
      "/api/v1/monitoring/versions",
    )
    return res.data
  },

  async listSessionEvents(
    sessionId: string,
    limit = 50,
    offset = 0,
  ): Promise<MonitoringEventListDTO> {
    const res = await client.instance.get<MonitoringEventListDTO>(
      `/api/v1/monitoring/sessions/${sessionId}/events`,
      { params: { limit, offset } },
    )
    return res.data
  },

  async getConfig(classId?: string): Promise<ServerMonitoringConfigDTO> {
    const res = await client.instance.get<ServerMonitoringConfigDTO>(
      "/api/v1/monitoring/config",
      { params: classId ? { class_id: classId } : undefined },
    )
    return res.data
  },

  async updateConfig(
    payload: Partial<{
      class_id: string | null
      mediapipe_enabled: boolean
      processing_fps: number
      face_absence_threshold_seconds: number
      off_screen_gaze_threshold_seconds: number
      head_yaw_threshold_degrees: number
      head_pitch_threshold_degrees: number
      confidence_threshold: number
      gemini_analysis_enabled: boolean
      gemini_analysis_interval_seconds: number
      retention_days: number
    }>,
  ): Promise<ServerMonitoringConfigDTO> {
    const res = await client.instance.put<ServerMonitoringConfigDTO>(
      "/api/v1/monitoring/config",
      payload,
    )
    return res.data
  },

  async getSessionDetail(
    sessionId: string,
  ): Promise<MonitoringSessionDetailDTO> {
    const res = await client.instance.get<MonitoringSessionDetailDTO>(
      `/api/v1/monitoring/sessions/${sessionId}`,
    )
    return res.data
  },

  async getSessionAggregate(
    sessionId: string,
  ): Promise<MonitoringAggregateDTO> {
    const res = await client.instance.get<MonitoringAggregateDTO>(
      `/api/v1/monitoring/sessions/${sessionId}/aggregate`,
    )
    return res.data
  },

  async analyzeSessionWithGemini(
    sessionId: string,
    force = false,
  ): Promise<GeminiAnalysisDTO> {
    const res = await client.instance.post<GeminiAnalysisDTO>(
      `/api/v1/monitoring/sessions/${sessionId}/analyze`,
      { force },
    )
    return res.data
  },

  async listSessionAnalyses(
    sessionId: string,
  ): Promise<MonitoringSessionAnalysesDTO> {
    const res = await client.instance.get<MonitoringSessionAnalysesDTO>(
      `/api/v1/monitoring/sessions/${sessionId}/analyses`,
    )
    return res.data
  },

  async recordAttemptViolation(
    attemptId: string,
    payload: {
      violation_type: AttemptViolationType
      detail?: string
      answers?: SubmitAnswerItem[]
    },
  ): Promise<AttemptViolationResponseDTO> {
    const res = await client.instance.post<AttemptViolationResponseDTO>(
      `/api/v1/attempts/${attemptId}/violations`,
      payload,
    )
    return res.data
  },

  getProctorInspectWsUrl(sessionId: string): string {
    const apiBase =
      (client.instance.defaults.baseURL || "").trim() ||
      (typeof window !== "undefined"
        ? window.location.origin
        : "http://localhost:8000")
    const wsBase = apiBase.startsWith("http")
      ? apiBase.replace(/^http/, "ws")
      : (typeof window !== "undefined"
          ? window.location.origin
          : "http://localhost:8000"
        ).replace(/^http/, "ws")
    const token =
      typeof localStorage !== "undefined"
        ? localStorage.getItem("access_token") || ""
        : ""
    return `${wsBase.replace(/\/$/, "")}/api/v1/monitoring/ws/${sessionId}/inspect?token=${encodeURIComponent(token)}`
  },

  async sendStudentProctorSignals(
    sessionId: string,
    signals: StudentProctorSignalPayloadItem[],
    options?: { includeIce?: boolean },
  ): Promise<StudentProctorSignalSendResponse> {
    const params: Record<string, boolean> = {}
    if (typeof options?.includeIce === "boolean") {
      params.include_ice = options.includeIce
    }
    const res = await client.instance.post<StudentProctorSignalSendResponse>(
      `/api/v1/monitoring/sessions/${sessionId}/proctor-signals/student`,
      { signals },
      Object.keys(params).length > 0 ? { params } : undefined,
    )
    return res.data
  },

  async pollStudentProctorSignals(
    sessionId: string,
    afterId?: number,
    options?: { includeIce?: boolean },
  ): Promise<StudentProctorSignalPollResponse> {
    const params: Record<string, number | boolean> = {}
    if (typeof afterId === "number") {
      params.after_id = afterId
    }
    if (typeof options?.includeIce === "boolean") {
      params.include_ice = options.includeIce
    }
    const res = await client.instance.get<StudentProctorSignalPollResponse>(
      `/api/v1/monitoring/sessions/${sessionId}/proctor-signals/student`,
      { params },
    )
    return res.data
  },

  async sendInspectorProctorSignals(
    sessionId: string,
    watcherId: string,
    signals: WatcherProctorSignalPayloadItem[],
    options?: { includeIce?: boolean },
  ): Promise<WatcherProctorSignalSendResponse> {
    const params: Record<string, boolean> = {}
    if (typeof options?.includeIce === "boolean") {
      params.include_ice = options.includeIce
    }
    const res = await client.instance.post<WatcherProctorSignalSendResponse>(
      `/api/v1/monitoring/sessions/${sessionId}/proctor-signals/inspect`,
      { watcher_id: watcherId, signals },
      Object.keys(params).length > 0 ? { params } : undefined,
    )
    return res.data
  },

  async pollInspectorProctorSignals(
    sessionId: string,
    watcherId: string,
    afterId?: number,
    options?: { includeIce?: boolean },
  ): Promise<WatcherProctorSignalPollResponse> {
    const params: Record<string, string | number | boolean> = {
      watcher_id: watcherId,
    }
    if (typeof afterId === "number") {
      params.after_id = afterId
    }
    if (typeof options?.includeIce === "boolean") {
      params.include_ice = options.includeIce
    }
    const res = await client.instance.get<WatcherProctorSignalPollResponse>(
      `/api/v1/monitoring/sessions/${sessionId}/proctor-signals/inspect`,
      { params },
    )
    return res.data
  },
}

export type StudentProctorSignalType =
  | "student_online"
  | "student_heartbeat"
  | "student_offline"
  | "proctor_webrtc_offer"
  | "proctor_webrtc_ice"
  | "live_telemetry"

export type WatcherProctorSignalType =
  | "watcher_online"
  | "watcher_heartbeat"
  | "watcher_offline"
  | "proctor_webrtc_request"
  | "proctor_webrtc_answer"
  | "proctor_webrtc_ice"
  | "proctor_message"

export interface StudentProctorSignalPayloadItem {
  signal_type: StudentProctorSignalType
  watcher_id?: string | null
  payload?: unknown
}

export interface WatcherProctorSignalPayloadItem {
  signal_type: WatcherProctorSignalType
  payload?: unknown
}

export interface ProctorSignalEventItem {
  id: number
  type: string
  session_id: string
  watcher_id?: string | null
  payload?: unknown
  created_at: string
}

export interface StudentProctorSignalSendResponse {
  accepted: number
  latest_id: number
  watching: boolean
  watcher_ids: string[]
  ice_servers: RTCIceServer[]
}

export interface StudentProctorSignalPollResponse {
  latest_id: number
  watching: boolean
  watcher_ids: string[]
  ice_servers: RTCIceServer[]
  signals: ProctorSignalEventItem[]
}

export interface WatcherProctorSignalSendResponse {
  accepted: number
  latest_id: number
  student_online: boolean
  delivered: boolean
  ice_servers: RTCIceServer[]
}

export interface WatcherProctorSignalPollResponse {
  latest_id: number
  student_online: boolean
  ice_servers: RTCIceServer[]
  signals: ProctorSignalEventItem[]
}
