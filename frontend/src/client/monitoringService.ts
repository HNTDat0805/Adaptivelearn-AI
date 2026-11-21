/**
 * Frontend API client for Phase 9 AI Observational Monitoring (Aggregates,
 * Gemini AI Analysis, Configuration, and Audit Logs).
 */

import { client } from "./client.gen"
import type { ServerMonitoringConfigDTO } from "@/lib/monitoring/config"

export interface ObservationSignalDTO {
  id: string
  session_id: string
  attempt_id: string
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
  attempt_id: string
  student_id: string
  status: string
  camera_state: string
  started_at: string
  stopped_at: string | null
  paused_at?: string | null
  resumed_at?: string | null
  total_paused_seconds?: number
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

export interface MonitoringAggregateDTO {
  id: string
  session_id: string
  attempt_id: string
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

export const MonitoringService = {
  async getConfig(classId?: string): Promise<ServerMonitoringConfigDTO> {
    const res = await client.instance.get<ServerMonitoringConfigDTO>(
      "/api/v1/monitoring/config",
      { params: classId ? { class_id: classId } : undefined },
    )
    return res.data
  },

  async getSessionDetail(sessionId: string): Promise<MonitoringSessionDetailDTO> {
    const res = await client.instance.get<MonitoringSessionDetailDTO>(
      `/api/v1/monitoring/sessions/${sessionId}`,
    )
    return res.data
  },

  async getSessionAggregate(sessionId: string): Promise<MonitoringAggregateDTO> {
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
}

