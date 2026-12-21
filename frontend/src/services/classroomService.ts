/**
 * Online Classroom Sessions & WebRTC Signaling API client.
 */

import { client } from "@/client/client.gen"

export type ClassroomRoomMode = "WEBRTC_P2P_MESH"
export type ClassroomSessionStatus =
  | "SCHEDULED"
  | "LOBBY"
  | "LIVE"
  | "ENDED"
  | "CANCELLED"
export type ClassroomParticipantRole = "HOST" | "PARTICIPANT"
export type ClassroomParticipantStatus = "LOBBY" | "JOINED" | "LEFT"

export interface ClassroomMediaCapabilities {
  signaling_available: boolean
  transport_mode: string
  has_stun_turn: boolean
  has_turn?: boolean
  has_sfu: boolean
  signaling_transport?: "websocket" | "http_polling"
  recommended_max_participants: number
}

export type ClassroomSignalType =
  | "peer_online"
  | "peer_offline"
  | "peer_heartbeat"
  | "webrtc_offer"
  | "webrtc_answer"
  | "webrtc_ice_candidate"
  | "webrtc_request_offer"

export interface ClassroomSignalPayloadItem {
  signal_type: ClassroomSignalType
  target_user_id?: string | null
  payload?: unknown
}

export interface ClassroomSignalEventItem {
  id: number
  event: string
  session_id: string
  from_user_id: string
  from_user_name: string
  target_user_id?: string | null
  payload?: unknown
  created_at: string
}

export interface ClassroomSignalPollResponse {
  latest_id: number
  peer_user_ids: string[]
  signals: ClassroomSignalEventItem[]
}

export interface ClassroomSignalSendResponse {
  accepted: number
  latest_id: number
  peer_user_ids: string[]
}

export interface ClassroomParticipantItem {
  id: string
  session_id: string
  user_id: string
  full_name: string
  email: string
  room_role: ClassroomParticipantRole
  participant_status: ClassroomParticipantStatus
  mic_enabled: boolean
  camera_enabled: boolean
  screen_sharing: boolean
  joined_at: string | null
  left_at: string | null
}

export interface ClassroomChatMessageItem {
  id: string
  session_id: string
  sender_id: string
  sender_name: string
  sender_room_role: ClassroomParticipantRole
  message_text: string
  created_at: string
}

export interface ClassroomSessionItem {
  id: string
  class_id: string
  class_name: string
  course_id: string
  course_title: string
  host_id: string
  host_name: string
  title: string
  description: string | null
  room_code: string
  room_mode: ClassroomRoomMode
  status: ClassroomSessionStatus
  scheduled_start_at: string | null
  started_at: string | null
  ended_at: string | null
  allow_student_mic: boolean
  allow_student_camera: boolean
  allow_screen_share: boolean
  active_participants_count: number
  caller_can_manage: boolean
  ice_servers: RTCIceServer[]
  media_capabilities: ClassroomMediaCapabilities
  created_at: string
  updated_at: string
}

export interface ClassroomAttentionNoticeItem {
  alert_id: string
  classroom_session_id: string
  student_id: string
  student_name: string
  alert_type: string
  signal_type: string
  severity: string
  status: string
  title: string
  message: string
  occurred_at: string
  recovered?: boolean
  recovered_at?: string | null
  monitoring_session_id?: string | null
  duration_seconds?: number | null
  occurrence_count?: number | null
  window_start?: string | null
  window_end?: string | null
  evidence_summary?: string | null
  source_observation_ids?: string[]
}

export interface ClassroomMonitoringSummary {
  classroom_session_id: string
  monitored_students_count: number
  active_sessions_count: number
  total_signals: number
  attention_notices_count: number
  observation_status_breakdown: Record<string, number>
  disclaimer: string
}

export interface ClassroomSessionDetail extends ClassroomSessionItem {
  participants: ClassroomParticipantItem[]
  messages: ClassroomChatMessageItem[]
  caller_monitoring_session_id?: string | null
  attention_notices?: ClassroomAttentionNoticeItem[]
  monitoring_summary?: ClassroomMonitoringSummary | null
}

export interface ClassroomSessionListResponse {
  items: ClassroomSessionItem[]
  total: number
}

export interface ClassroomSessionCreatePayload {
  class_id: string
  title?: string | null
  description?: string | null
  room_mode?: ClassroomRoomMode
  scheduled_start_at?: string | null
  start_immediately?: boolean
  allow_student_mic?: boolean
  allow_student_camera?: boolean
  allow_screen_share?: boolean
}

export interface ClassroomSessionUpdatePayload {
  title?: string | null
  description?: string | null
  scheduled_start_at?: string | null
  allow_student_mic?: boolean | null
  allow_student_camera?: boolean | null
  allow_screen_share?: boolean | null
}

export interface ClassroomMediaStatePayload {
  mic_enabled: boolean
  camera_enabled: boolean
  screen_sharing: boolean
}

export const ClassroomService = {
  async listSessions(params?: {
    classId?: string
    status?: ClassroomSessionStatus
    scope?: "all" | "teacher" | "student"
  }): Promise<ClassroomSessionListResponse> {
    const query: Record<string, string> = {}
    if (params?.classId) query.class_id = params.classId
    if (params?.status) query.status = params.status
    if (params?.scope) query.scope = params.scope
    const res = await client.instance.get<ClassroomSessionListResponse>(
      "/api/v1/classrooms/sessions",
      { params: query },
    )
    return res.data
  },

  async createSession(
    payload: ClassroomSessionCreatePayload,
  ): Promise<ClassroomSessionItem> {
    const res = await client.instance.post<ClassroomSessionItem>(
      "/api/v1/classrooms/sessions",
      payload,
    )
    return res.data
  },

  async getSessionDetail(sessionId: string): Promise<ClassroomSessionDetail> {
    const res = await client.instance.get<ClassroomSessionDetail>(
      `/api/v1/classrooms/sessions/${sessionId}`,
    )
    return res.data
  },

  async getSessionByCode(roomCode: string): Promise<ClassroomSessionDetail> {
    const res = await client.instance.get<ClassroomSessionDetail>(
      `/api/v1/classrooms/sessions/by-code/${encodeURIComponent(roomCode)}`,
    )
    return res.data
  },

  async updateSession(
    sessionId: string,
    payload: ClassroomSessionUpdatePayload,
  ): Promise<ClassroomSessionItem> {
    const res = await client.instance.patch<ClassroomSessionItem>(
      `/api/v1/classrooms/sessions/${sessionId}`,
      payload,
    )
    return res.data
  },

  async enterLobby(sessionId: string): Promise<ClassroomSessionDetail> {
    const res = await client.instance.post<ClassroomSessionDetail>(
      `/api/v1/classrooms/sessions/${sessionId}/lobby`,
    )
    return res.data
  },

  async startSession(sessionId: string): Promise<ClassroomSessionDetail> {
    const res = await client.instance.post<ClassroomSessionDetail>(
      `/api/v1/classrooms/sessions/${sessionId}/start`,
    )
    return res.data
  },

  async joinSession(
    sessionId: string,
    mediaState?: ClassroomMediaStatePayload,
  ): Promise<ClassroomSessionDetail> {
    const res = await client.instance.post<ClassroomSessionDetail>(
      `/api/v1/classrooms/sessions/${sessionId}/join`,
      mediaState ?? null,
    )
    return res.data
  },

  async updateMediaState(
    sessionId: string,
    payload: ClassroomMediaStatePayload,
  ): Promise<ClassroomParticipantItem> {
    const res = await client.instance.patch<ClassroomParticipantItem>(
      `/api/v1/classrooms/sessions/${sessionId}/media-state`,
      payload,
    )
    return res.data
  },

  async leaveSession(sessionId: string): Promise<ClassroomSessionDetail> {
    const res = await client.instance.post<ClassroomSessionDetail>(
      `/api/v1/classrooms/sessions/${sessionId}/leave`,
    )
    return res.data
  },

  async endSession(sessionId: string): Promise<ClassroomSessionDetail> {
    const res = await client.instance.post<ClassroomSessionDetail>(
      `/api/v1/classrooms/sessions/${sessionId}/end`,
    )
    return res.data
  },

  async cancelSession(sessionId: string): Promise<ClassroomSessionItem> {
    const res = await client.instance.post<ClassroomSessionItem>(
      `/api/v1/classrooms/sessions/${sessionId}/cancel`,
    )
    return res.data
  },

  async deleteSession(sessionId: string): Promise<void> {
    await client.instance.delete(`/api/v1/classrooms/sessions/${sessionId}`)
  },

  async sendMessage(
    sessionId: string,
    messageText: string,
  ): Promise<ClassroomChatMessageItem> {
    const res = await client.instance.post<ClassroomChatMessageItem>(
      `/api/v1/classrooms/sessions/${sessionId}/messages`,
      { message_text: messageText },
    )
    return res.data
  },

  async sendSignals(
    sessionId: string,
    signals: ClassroomSignalPayloadItem[],
  ): Promise<ClassroomSignalSendResponse> {
    const res = await client.instance.post<ClassroomSignalSendResponse>(
      `/api/v1/classrooms/sessions/${sessionId}/signals`,
      { signals },
    )
    return res.data
  },

  async pollSignals(
    sessionId: string,
    afterId?: number,
  ): Promise<ClassroomSignalPollResponse> {
    const params: Record<string, number> = {}
    if (typeof afterId === "number") {
      params.after_id = afterId
    }
    const res = await client.instance.get<ClassroomSignalPollResponse>(
      `/api/v1/classrooms/sessions/${sessionId}/signals`,
      { params },
    )
    return res.data
  },

  getSignalingWebSocketUrl(sessionId: string): string {
    const rawEnvUrl = (import.meta.env.VITE_API_URL ?? "").trim()
    const isRemoteHost =
      typeof window !== "undefined" &&
      window.location.hostname !== "localhost" &&
      window.location.hostname !== "127.0.0.1"
    const isLocalEnvUrl =
      /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(rawEnvUrl)
    const baseUrl =
      (!isRemoteHost || !isLocalEnvUrl ? rawEnvUrl : "") ||
      (typeof window !== "undefined"
        ? window.location.origin
        : "http://localhost:8000")
    const wsBase = baseUrl.replace(/\/+$/, "").replace(/^http/, "ws")
    const token =
      typeof localStorage !== "undefined"
        ? localStorage.getItem("access_token")
        : ""
    return `${wsBase}/api/v1/classrooms/ws/${sessionId}?token=${encodeURIComponent(token || "")}`
  },
}
