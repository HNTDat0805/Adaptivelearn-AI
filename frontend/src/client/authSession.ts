import axios, {
  type AxiosError,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from "axios"

import type { TokenResponse } from "./types.gen"

const ACCESS_TOKEN_KEY = "access_token"
const REFRESH_TOKEN_KEY = "refresh_token"

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
  _skipAuthRefresh?: boolean
}

interface RefreshTokenResponse extends TokenResponse {
  refresh_token?: string
}

let inFlightRefresh: Promise<string | null> | null = null
let interceptorRegistered = false

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null
  return window.localStorage.getItem(ACCESS_TOKEN_KEY)
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null
  return window.localStorage.getItem(REFRESH_TOKEN_KEY)
}

export function hasActiveSession(): boolean {
  return Boolean(getAccessToken() || getRefreshToken())
}

export function setSessionTokens(
  accessToken: string,
  refreshToken?: string | null,
): void {
  if (typeof window === "undefined") return
  window.localStorage.setItem(ACCESS_TOKEN_KEY, accessToken)
  if (refreshToken) {
    window.localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken)
  }
}

export function clearSessionTokens(): void {
  if (typeof window === "undefined") return
  window.localStorage.removeItem(ACCESS_TOKEN_KEY)
  window.localStorage.removeItem(REFRESH_TOKEN_KEY)
}

function isPublicAuthPath(url: string | undefined): boolean {
  if (!url) return false
  return (
    url.includes("/auth/login") ||
    url.includes("/auth/register") ||
    url.includes("/auth/refresh") ||
    url.includes("/auth/logout")
  )
}

/**
 * Single-flight refresh token rotation helper.
 * Ensures concurrent 401 responses share one /api/v1/auth/refresh call so the
 * rotated single-use refresh token is never double-spent.
 */
export async function refreshAccessToken(
  apiBaseUrl: string,
): Promise<string | null> {
  const currentRefreshToken = getRefreshToken()
  if (!currentRefreshToken) {
    clearSessionTokens()
    return null
  }

  if (inFlightRefresh) {
    return inFlightRefresh
  }

  inFlightRefresh = (async () => {
    try {
      const response = await axios.post<RefreshTokenResponse>(
        `${apiBaseUrl}/api/v1/auth/refresh`,
        { refresh_token: currentRefreshToken },
        {
          headers: {
            "Content-Type": "application/json",
          },
        },
      )
      const { access_token, refresh_token } = response.data
      if (!access_token || !refresh_token) {
        clearSessionTokens()
        return null
      }
      setSessionTokens(access_token, refresh_token)
      return access_token
    } catch {
      clearSessionTokens()
      return null
    } finally {
      inFlightRefresh = null
    }
  })()

  return inFlightRefresh
}

export function installAuthInterceptors(
  instance: AxiosInstance,
  apiBaseUrl: string,
): void {
  if (interceptorRegistered) return
  interceptorRegistered = true

  instance.interceptors.request.use((config) => {
    if (apiBaseUrl && !config.baseURL && !config.url?.startsWith("http")) {
      config.baseURL = apiBaseUrl
    }
    const url = config.url ?? ""
    if (
      !url.includes("/auth/login") &&
      !url.includes("/auth/register") &&
      !url.includes("/auth/refresh")
    ) {
      const token = getAccessToken()
      if (token) {
        config.headers = config.headers || {}
        config.headers.Authorization = `Bearer ${token}`
      }
    }
    return config
  })

  instance.interceptors.response.use(
    (response) => response,
    async (error: AxiosError) => {
      const originalRequest = error.config as
        | RetryableRequestConfig
        | undefined
      if (
        error.response?.status !== 401 ||
        !originalRequest ||
        originalRequest._retry ||
        originalRequest._skipAuthRefresh ||
        isPublicAuthPath(originalRequest.url)
      ) {
        return Promise.reject(error)
      }

      if (!getRefreshToken()) {
        clearSessionTokens()
        return Promise.reject(error)
      }

      originalRequest._retry = true
      const newAccessToken = await refreshAccessToken(apiBaseUrl)
      if (!newAccessToken) {
        return Promise.reject(error)
      }

      originalRequest.headers = originalRequest.headers || {}
      originalRequest.headers.Authorization = `Bearer ${newAccessToken}`
      return instance.request(originalRequest)
    },
  )
}
