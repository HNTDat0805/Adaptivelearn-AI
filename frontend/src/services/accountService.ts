/**
 * Self-service account API client (profile update, password change/recovery/reset,
 * and account deletion).
 */

import type { UserResponse } from "@/client"
import { client } from "@/client/client.gen"

export interface UpdateProfilePayload {
  full_name?: string | null
  email?: string
}

export interface ChangePasswordPayload {
  current_password: string
  new_password: string
}

export interface ResetPasswordPayload {
  token: string
  new_password: string
}

export interface ActionMessageResponse {
  message: string
}

export const AccountService = {
  async updateProfile(payload: UpdateProfilePayload): Promise<UserResponse> {
    const res = await client.instance.patch<UserResponse>(
      "/api/v1/auth/me",
      payload,
    )
    return res.data
  },

  async changePassword(
    payload: ChangePasswordPayload,
  ): Promise<ActionMessageResponse> {
    const res = await client.instance.post<ActionMessageResponse>(
      "/api/v1/auth/change-password",
      payload,
    )
    return res.data
  },

  async deleteAccount(password: string): Promise<ActionMessageResponse> {
    const res = await client.instance.delete<ActionMessageResponse>(
      "/api/v1/auth/me",
      { data: { password } },
    )
    return res.data
  },

  async requestPasswordRecovery(email: string): Promise<ActionMessageResponse> {
    const res = await client.instance.post<ActionMessageResponse>(
      "/api/v1/auth/password-recovery",
      { email },
    )
    return res.data
  },

  async resetPassword(
    payload: ResetPasswordPayload,
  ): Promise<ActionMessageResponse> {
    const res = await client.instance.post<ActionMessageResponse>(
      "/api/v1/auth/reset-password",
      payload,
    )
    return res.data
  },
}

