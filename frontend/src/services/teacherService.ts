/**
 * Teacher Intelligence frontend API client.
 * Provides typed methods for class summaries, student status rosters,
 * class analytics, live exam telemetry, alert management, and interventions.
 */

import { client } from "@/client/client.gen"

export interface TeacherClassSessionBrief {
  id: string
  title: string
  room_code: string
  status: string
  scheduled_start_at?: string | null
  started_at?: string | null
  ended_at?: string | null
}

export interface TeacherClassItem {
  id: string
  name: string
  description?: string | null
  course_id: string
  course_title: string
  status: string
  student_count: number
  next_or_active_session?: TeacherClassSessionBrief | null
}

export interface TeacherDashboardSummary {
  class_id: string
  class_name: string
  course_id: string
  course_title: string
  total_students: number
  active_students: number
  currently_learning_students: number
  inactive_students: number
  students_requiring_attention: number
  average_progress_percent: number
  average_assessment_score: number
  average_accuracy_percent: number
  active_alerts_count: number
  critical_alerts_count: number
  mastery_distribution: Record<string, number>
}

export interface StudentStatusItem {
  student_id: string
  student_name: string
  student_email: string
  learning_status: "LEARNING" | "IDLE" | "INACTIVE"
  progress_percent: number
  completed_lessons_count: number
  total_lessons_count: number
  average_score: number | null
  accuracy_percent: number | null
  last_activity_at: string | null
  monitoring_signal_summary: string | null
  active_alerts_count: number
  has_critical_alert: boolean
}

export interface StudentStatusListResponse {
  items: StudentStatusItem[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface TeacherAlertItem {
  id: string
  class_id: string
  student_id: string
  student_name: string | null
  student_email: string | null
  alert_type: string
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL"
  status: "ACTIVE" | "ACKNOWLEDGED" | "RESOLVED"
  title: string
  message: string
  signal_data: Record<string, any> | null
  acknowledged_at: string | null
  acknowledged_by: string | null
  resolved_at: string | null
  resolved_by: string | null
  resolution_notes: string | null
  created_at: string
  updated_at: string
}

export interface TeacherAlertsListResponse {
  items: TeacherAlertItem[]
  total: number
  page: number
  page_size: number
}

export interface TeacherInterventionItem {
  id: string
  teacher_id: string
  teacher_name: string | null
  student_id: string
  student_name: string | null
  class_id: string
  alert_id: string | null
  intervention_type: string
  notes: string
  action_taken: string | null
  created_at: string
  updated_at: string
}

export interface LiveSessionMonitoringItem {
  attempt_id: string
  session_id: string
  student_id: string
  student_name: string
  assessment_id: string
  assessment_title: string
  status: string
  camera_state: string
  started_at: string
  recent_anomalies_count: number
  latest_signal_type: string | null
  attention_status: "NORMAL" | "REVIEW_SUGGESTED"
  observation_status?: string
  average_confidence?: number | null
  multiple_faces_count?: number
  head_direction_changes?: number
  off_screen_gaze_seconds?: number
  latest_gemini_status?: string | null
  latest_gemini_summary?: string | null
  violation_count?: number
  max_violations?: number
  violation_events?: Array<{
    violation_number: number
    violation_type: string
    detail?: string
    occurred_at: string
  }>
  auto_submitted_reason?: string | null
  require_camera?: boolean
  prevent_tab_switch?: boolean
  expires_at?: string | null
  latest_expression?: string | null
  latest_gaze_direction?: string | null
  latest_head_direction?: string | null
  is_student_connected?: boolean
  proctoring_transport?: "websocket" | "http_polling"
}

export interface ClassMonitoringSessionItem {
  session_id: string
  attempt_id: string
  student_id: string
  student_name: string
  student_email: string
  assessment_id: string
  assessment_title: string
  status: string
  camera_state: string
  started_at: string
  stopped_at: string | null
  total_signals: number
  anomalies_count: number
  observation_status: string
  observation_data_quality: string
  average_confidence: number | null
  multiple_faces_count: number
  head_direction_changes: number
  off_screen_gaze_seconds: number
  latest_gemini_status: string | null
  latest_gemini_summary: string | null
  latest_gemini_analyzed_at: string | null
  violation_count?: number
  max_violations?: number
  auto_submitted_reason?: string | null
}

export interface ClassAnalyticsResponse {
  class_id: string
  course_id: string
  performance: {
    average_score: number | null
    average_accuracy: number | null
    total_attempts: number
    pass_rate: number | null
    score_distribution: Record<string, number>
  }
  mastery: {
    average_mastery: number
    strong_topics: Array<{
      topic_id: string
      title: string
      average_mastery: number
      struggling_students_count: number
    }>
    weak_topics: Array<{
      topic_id: string
      title: string
      average_mastery: number
      struggling_students_count: number
    }>
    all_topics: Array<{
      topic_id: string
      title: string
      average_mastery: number
      struggling_students_count: number
    }>
    students_below_threshold: number
  }
  engagement: {
    active_learning_days_avg: number
    lesson_completion_rate: number
    average_response_time_seconds: number | null
    inactivity_distribution: Record<string, number>
  }
  progression: {
    progress_distribution: Record<string, number>
    struggling_students: Array<{
      student_id: string
      name: string
      progress_percent: number
    }>
    advanced_students: Array<{
      student_id: string
      name: string
      progress_percent: number
    }>
  }
}

export interface TeacherStudentDetailResponse {
  student_id: string
  student_name: string
  student_email: string
  class_id: string
  class_name: string
  course_id: string
  course_title: string
  progress_percent: number
  completed_lessons: number
  total_lessons: number
  average_score: number | null
  accuracy_percent: number | null
  learning_status: string
  last_activity_at: string | null
  weak_topics: string[]
  strong_topics: string[]
  attempts: Array<{
    attempt_id: string
    assessment_id: string
    assessment_title: string
    score: number
    max_score: number
    percentage: number
    passed: boolean
    submitted_at: string | null
  }>
  recent_monitoring_sessions: Array<{
    session_id: string
    attempt_id: string
    status: string
    camera_state: string
    started_at: string | null
    ended_at: string | null
    total_signals: number
    anomalies_detected: string[]
    observation_status?: string | null
    average_confidence?: number | null
    latest_gemini_status?: string | null
    latest_gemini_summary?: string | null
  }>
  active_alerts: TeacherAlertItem[]
  interventions: TeacherInterventionItem[]
}

export interface AvailableClassItem {
  id: string
  course_id: string
  course_title: string
  course_slug: string
  course_description: string | null
  teacher_id: string
  teacher_name: string | null
  name: string
  description: string | null
  status: string
  student_count: number
  is_enrolled: boolean
  created_at: string
  updated_at: string
}

export interface AvailableClassListResponse {
  items: AvailableClassItem[]
  pagination: {
    page: number
    page_size: number
    total: number
    pages: number
  }
}

export interface ScannedQuestionOptionPreview {
  option_text: string
  position: number
  is_correct: boolean
}

export interface ScannedQuestionItem {
  index: number
  question_text: string
  question_type: "SINGLE_CHOICE" | "MULTIPLE_CHOICE" | "TRUE_FALSE"
  difficulty: "EASY" | "MEDIUM" | "HARD"
  explanation: string | null
  points: number
  options: ScannedQuestionOptionPreview[]
  warnings: string[]
}

export interface QuestionScanResponse {
  filename: string
  extracted_chars: number
  questions: ScannedQuestionItem[]
  warnings: string[]
}

export interface QuestionBulkItemInput {
  question_text: string
  question_type: "SINGLE_CHOICE" | "MULTIPLE_CHOICE" | "TRUE_FALSE"
  difficulty: "EASY" | "MEDIUM" | "HARD"
  explanation?: string | null
  points: number
  options: ScannedQuestionOptionPreview[]
}

export interface QuestionBulkCreateItemResponse {
  id: string
  question_text: string
  question_type: string
  difficulty: string
  points: number
  options: Array<{
    id: string
    option_text: string
    position: number
    is_correct: boolean
  }>
}

export interface QuestionBulkCreateResponse {
  created_count: number
  items: QuestionBulkCreateItemResponse[]
}

export const TeacherService = {
  async getClasses(): Promise<TeacherClassItem[]> {
    const res = await client.instance.get("/api/v1/teacher/classes")
    return Array.isArray(res.data) ? res.data : []
  },

  async listAvailableClasses(params?: {
    courseId?: string
    search?: string
    page?: number
    pageSize?: number
  }): Promise<AvailableClassListResponse> {
    const query: Record<string, string | number> = {
      page: params?.page ?? 1,
      page_size: params?.pageSize ?? 50,
    }
    if (params?.courseId) query.course_id = params.courseId
    if (params?.search && params.search.trim())
      query.search = params.search.trim()
    const res = await client.instance.get<AvailableClassListResponse>(
      "/api/v1/classes",
      { params: query },
    )
    return res.data
  },

  async getClassDashboard(classId: string): Promise<TeacherDashboardSummary> {
    const res = await client.instance.get(
      `/api/v1/teacher/classes/${classId}/dashboard`,
    )
    return res.data
  },

  async getClassStudents(
    classId: string,
    page = 1,
    pageSize = 20,
    search?: string,
  ): Promise<StudentStatusListResponse> {
    const params: Record<string, any> = { page, page_size: pageSize }
    if (search) params.search = search
    const res = await client.instance.get(
      `/api/v1/teacher/classes/${classId}/students`,
      {
        params,
      },
    )
    return res.data
  },

  async getStudentDetail(
    classId: string,
    studentId: string,
  ): Promise<TeacherStudentDetailResponse> {
    const res = await client.instance.get(
      `/api/v1/teacher/classes/${classId}/students/${studentId}`,
    )
    return res.data
  },

  async getClassAnalytics(classId: string): Promise<ClassAnalyticsResponse> {
    const res = await client.instance.get(
      `/api/v1/teacher/classes/${classId}/analytics`,
    )
    return res.data
  },

  async getLiveMonitoring(
    classId: string,
  ): Promise<LiveSessionMonitoringItem[]> {
    const res = await client.instance.get(
      `/api/v1/teacher/classes/${classId}/live`,
    )
    return res.data
  },

  async getClassMonitoringSessions(
    classId: string,
    limit = 50,
  ): Promise<ClassMonitoringSessionItem[]> {
    const res = await client.instance.get<ClassMonitoringSessionItem[]>(
      `/api/v1/teacher/classes/${classId}/monitoring-sessions`,
      { params: { limit } },
    )
    return Array.isArray(res.data) ? res.data : []
  },

  async getAlerts(
    classId?: string,
    status?: string,
    severity?: string,
    page = 1,
    pageSize = 20,
  ): Promise<TeacherAlertsListResponse> {
    const params: Record<string, any> = { page, page_size: pageSize }
    if (classId) params.class_id = classId
    if (status) params.status = status
    if (severity) params.severity = severity
    const res = await client.instance.get("/api/v1/teacher/alerts", { params })
    return res.data
  },

  async evaluateAlerts(classId: string): Promise<TeacherAlertItem[]> {
    const res = await client.instance.post(
      `/api/v1/teacher/classes/${classId}/alerts/evaluate`,
    )
    return res.data
  },

  async acknowledgeAlert(
    alertId: string,
    notes?: string,
  ): Promise<TeacherAlertItem> {
    const res = await client.instance.post(
      `/api/v1/teacher/alerts/${alertId}/acknowledge`,
      notes ? { notes } : {},
    )
    return res.data
  },

  async resolveAlert(
    alertId: string,
    resolutionNotes?: string,
  ): Promise<TeacherAlertItem> {
    const res = await client.instance.post(
      `/api/v1/teacher/alerts/${alertId}/resolve`,
      { resolution_notes: resolutionNotes || "Resolved by teacher" },
    )
    return res.data
  },

  async createIntervention(payload: {
    student_id: string
    class_id: string
    intervention_type: string
    notes: string
    alert_id?: string | null
    action_taken?: string | null
  }): Promise<TeacherInterventionItem> {
    const res = await client.instance.post(
      "/api/v1/teacher/interventions",
      payload,
    )
    return res.data
  },

  async getInterventions(
    classId: string,
    studentId?: string,
  ): Promise<TeacherInterventionItem[]> {
    const params: Record<string, any> = {}
    if (studentId) params.student_id = studentId
    const res = await client.instance.get(
      `/api/v1/teacher/classes/${classId}/interventions`,
      { params },
    )
    return res.data
  },

  async scanCourseQuestionsFile(
    courseId: string,
    file: File,
  ): Promise<QuestionScanResponse> {
    const formData = new FormData()
    formData.append("file", file)
    const res = await client.instance.post<QuestionScanResponse>(
      `/api/v1/questions/course/${courseId}/scan`,
      formData,
      { headers: { "Content-Type": "multipart/form-data" } },
    )
    return res.data
  },

  async bulkImportCourseQuestions(
    courseId: string,
    questions: QuestionBulkItemInput[],
  ): Promise<QuestionBulkCreateResponse> {
    const res = await client.instance.post<QuestionBulkCreateResponse>(
      `/api/v1/questions/course/${courseId}/bulk`,
      { questions },
    )
    return res.data
  },

  async bulkAddQuestionsToAssessment(
    assessmentId: string,
    items: Array<{ question_id: string; position?: number; points?: number }>,
  ): Promise<{ added_count: number }> {
    const res = await client.instance.post<{ added_count: number }>(
      `/api/v1/assessments/${assessmentId}/questions/bulk`,
      { items },
    )
    return res.data
  },

  async getAssessmentSubmissions(assessmentId: string): Promise<{
    items: Array<{
      attempt_id: string
      student_id: string
      student_name: string
      student_email: string
      attempt_number: number
      status: string
      submitted_at: string | null
      total_score: number | null
      max_score: number | null
      percentage: number | null
      passed: boolean | null
      correct_count: number | null
      incorrect_count: number | null
      violation_count: number
      max_violations: number
      auto_submitted_reason: string | null
    }>
  }> {
    const res = await client.instance.get(
      `/api/v1/assessments/${assessmentId}/submissions`,
    )
    return res.data
  },

  async getAttemptReview(attemptId: string): Promise<{
    attempt_id: string
    assessment_id: string
    assessment_title: string
    assessment_type: string
    student_id: string
    student_name: string
    student_email: string
    status: string
    attempt_number: number
    started_at: string
    submitted_at: string | null
    total_score: number
    max_score: number
    percentage: number
    passed: boolean
    correct_count: number
    incorrect_count: number
    violation_count: number
    max_violations: number
    auto_submitted_reason: string | null
    questions: Array<{
      question_id: string
      position: number
      question_text: string
      question_type: string
      points: number
      score_awarded: number
      is_correct: boolean
      options: Array<{
        id: string
        option_text: string
        position: number
        is_correct: boolean
        is_selected: boolean
      }>
    }>
  }> {
    const res = await client.instance.get(
      `/api/v1/attempts/${attemptId}/review`,
    )
    return res.data
  },

  getWebSocketUrl(classId: string): string {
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
    const wsBase = baseUrl.replace(/^http/, "ws")
    const token =
      typeof localStorage !== "undefined"
        ? localStorage.getItem("access_token")
        : ""
    return `${wsBase}/api/v1/teacher/ws/classes/${classId}?token=${encodeURIComponent(token || "")}`
  },
}
