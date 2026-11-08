/**
 * Administrative Governance frontend API client.
 * Provides typed methods for platform user directory queries and read-only AI policy inspection.
 */

import { client } from "./client.gen"

export interface AdminUserItem {
  id: string
  email: string
  full_name: string | null
  roles: string[]
  is_active: boolean
  is_verified: boolean
  created_at: string
  updated_at: string
}

export interface AdminUserListResponse {
  items: AdminUserItem[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface AdminAiPolicyConfigResponse {
  mutable_at_runtime: boolean
  engine_mode: string
  gemini_enabled: boolean
  gemini_model: string
  mastery_advanced_threshold_percent: number
  mastery_intermediate_threshold_percent: number
  struggle_score_threshold_percent: number
  high_struggle_score_threshold_percent: number
  proficient_mastery_score: number
  developing_mastery_score: number
  struggling_mastery_score: number
  recency_half_life_days: number
  monitoring_retention_days: number
  monitoring_telemetry_throttle_seconds: number
  monitoring_face_absence_threshold_seconds: number
  monitoring_attention_diverted_threshold_seconds: number
  observational_only_invariant: boolean
}

export const AdminService = {
  async getUsers(params?: {
    page?: number
    pageSize?: number
    search?: string
    role?: string
  }): Promise<AdminUserListResponse> {
    const query: Record<string, string | number> = {
      page: params?.page ?? 1,
      page_size: params?.pageSize ?? 20,
    }
    if (params?.search && params.search.trim()) {
      query.search = params.search.trim()
    }
    if (params?.role && params.role !== "ALL") {
      query.role = params.role
    }
    const res = await client.instance.get<AdminUserListResponse>(
      "/api/v1/admin/users",
      { params: query },
    )
    return res.data
  },

  async getAiConfig(): Promise<AdminAiPolicyConfigResponse> {
    const res = await client.instance.get<AdminAiPolicyConfigResponse>(
      "/api/v1/admin/ai/config",
    )
    return res.data
  },
}

