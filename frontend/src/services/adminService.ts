/**
 * Administrative Governance frontend API client.
 * Provides typed methods for platform user directory queries, role permission governance,
 * and read-only AI policy inspection.
 */

import { client } from "@/client/client.gen"

export interface AdminUserItem {
  id: string
  email: string
  full_name: string | null
  roles: string[]
  permissions: string[]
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

export interface AdminUserCreateRequest {
  email: string
  password: string
  full_name?: string | null
  roles: string[]
  is_active?: boolean
}

export interface AdminUserUpdateRequest {
  full_name?: string | null
  email?: string
  new_password?: string
  roles?: string[]
  is_active?: boolean
}

export interface AdminRoleItem {
  name: string
  description: string | null
  permissions: string[]
}

export interface AdminRolesListResponse {
  roles: AdminRoleItem[]
  available_permissions: string[]
}

export interface AdminAiPolicyConfigResponse {
  mutable_at_runtime: boolean
  engine_mode: string
  gemini_enabled: boolean
  gemini_model: string
  gemini_analysis_enabled?: boolean
  gemini_request_timeout_seconds?: number
  gemini_analysis_interval_seconds?: number
  gemini_max_input_size_bytes?: number
  mediapipe_enabled?: boolean
  mediapipe_processing_fps?: number
  monitoring_retention_days: number
  monitoring_telemetry_throttle_seconds: number
  monitoring_face_absence_threshold_seconds: number
  monitoring_attention_diverted_threshold_seconds: number
  observational_only_invariant: boolean
}

export interface AdminAuditLogItem {
  id: string
  actor_user_id: string | null
  actor_email: string | null
  session_id: string | null
  action: string
  resource_type: string
  resource_id: string | null
  audit_metadata: Record<string, unknown> | null
  created_at: string
}

export interface AdminAuditLogsListResponse {
  items: AdminAuditLogItem[]
  total: number
  page: number
  page_size: number
}

export interface AdminRetentionPurgeResponse {
  audit_logs_purged: number
  expired_attempts_purged: number
  dropped_enrollments_purged: number
  monitoring_sessions_purged: number
  executed_at: string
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

  async createUser(payload: AdminUserCreateRequest): Promise<AdminUserItem> {
    const res = await client.instance.post<AdminUserItem>(
      "/api/v1/admin/users",
      payload,
    )
    return res.data
  },

  async updateUser(
    userId: string,
    payload: AdminUserUpdateRequest,
  ): Promise<AdminUserItem> {
    const res = await client.instance.patch<AdminUserItem>(
      `/api/v1/admin/users/${userId}`,
      payload,
    )
    return res.data
  },

  async deleteUser(userId: string): Promise<void> {
    await client.instance.delete(`/api/v1/admin/users/${userId}`)
  },

  async getRoles(): Promise<AdminRolesListResponse> {
    const res = await client.instance.get<AdminRolesListResponse>(
      "/api/v1/admin/roles",
    )
    return res.data
  },

  async updateRolePermissions(
    roleName: string,
    permissions: string[],
  ): Promise<AdminRoleItem> {
    const res = await client.instance.put<AdminRoleItem>(
      `/api/v1/admin/roles/${encodeURIComponent(roleName)}/permissions`,
      { permissions },
    )
    return res.data
  },

  async getAiConfig(): Promise<AdminAiPolicyConfigResponse> {
    const res = await client.instance.get<AdminAiPolicyConfigResponse>(
      "/api/v1/admin/ai/config",
    )
    return res.data
  },

  async getAuditLogs(params?: {
    page?: number
    pageSize?: number
    action?: string
    resourceType?: string
  }): Promise<AdminAuditLogsListResponse> {
    const query: Record<string, string | number> = {
      page: params?.page ?? 1,
      page_size: params?.pageSize ?? 20,
    }
    if (params?.action && params.action !== "ALL") {
      query.action = params.action
    }
    if (params?.resourceType && params.resourceType !== "ALL") {
      query.resource_type = params.resourceType
    }
    const res = await client.instance.get<AdminAuditLogsListResponse>(
      "/api/v1/admin/audit-logs",
      { params: query },
    )
    return res.data
  },

  async runRetentionPurge(): Promise<AdminRetentionPurgeResponse> {
    const res = await client.instance.post<AdminRetentionPurgeResponse>(
      "/api/v1/admin/retention/purge",
    )
    return res.data
  },
}
