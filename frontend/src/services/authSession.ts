import axios, {
  type AxiosError,
  type AxiosInstance,
  type InternalAxiosRequestConfig,
} from "axios"

import type { TokenResponse } from "@/client/types.gen"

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
let lastRefreshWasTransientFailure = false
let interceptorRegistered = false

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null
  return window.localStorage.getItem(ACCESS_TOKEN_KEY)
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null
  return window.localStorage.getItem(REFRESH_TOKEN_KEY)
}

/**
 * Inspect a JWT string's `exp` claim client-side to detect expired or
 * about-to-expire tokens before firing network requests that would log 401s.
 * Non-JWT/mock tokens without a 3-part structure or numeric `exp` are treated
 * as non-expired so unit/E2E mocks continue to work transparently.
 */
export function isJwtTokenExpired(
  token: string | null | undefined,
  skewSeconds = 15,
): boolean {
  if (!token) return true
  const parts = token.split(".")
  if (parts.length !== 3) {
    return false
  }
  try {
    const base64Url = parts[1]
    const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/")
    const padded = base64.padEnd(
      base64.length + ((4 - (base64.length % 4)) % 4),
      "=",
    )
    const decodeBase64 =
      typeof window !== "undefined" && typeof window.atob === "function"
        ? window.atob.bind(window)
        : typeof globalThis.atob === "function"
          ? globalThis.atob.bind(globalThis)
          : null
    if (!decodeBase64) return false
    const payload = JSON.parse(decodeBase64(padded)) as { exp?: unknown }
    if (typeof payload.exp !== "number") {
      return false
    }
    const nowSeconds = Math.floor(Date.now() / 1000)
    return payload.exp <= nowSeconds + skewSeconds
  } catch {
    return false
  }
}

export function hasActiveSession(): boolean {
  const accessToken = getAccessToken()
  const refreshToken = getRefreshToken()
  const hasValidAccess = Boolean(
    accessToken && !isJwtTokenExpired(accessToken, 0),
  )
  const hasValidRefresh = Boolean(
    refreshToken && !isJwtTokenExpired(refreshToken, 0),
  )
  if (!hasValidAccess && !hasValidRefresh && (accessToken || refreshToken)) {
    clearSessionTokens()
    return false
  }
  return hasValidAccess || hasValidRefresh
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

export function isTransientAuthError(err: unknown): boolean {
  if (
    err &&
    typeof err === "object" &&
    (err as { _transientRefreshFailure?: boolean })._transientRefreshFailure ===
      true
  ) {
    return true
  }
  return (
    axios.isAxiosError(err) &&
    (!err.response || [429, 502, 503, 504].includes(err.response.status))
  )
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
    lastRefreshWasTransientFailure = false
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
    } catch (err: unknown) {
      const isTransientOutage =
        axios.isAxiosError(err) &&
        (!err.response || [429, 502, 503, 504].includes(err.response.status))
      lastRefreshWasTransientFailure = isTransientOutage
      if (!isTransientOutage) {
        clearSessionTokens()
      }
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

  instance.interceptors.request.use(async (config) => {
    if (apiBaseUrl && !config.baseURL && !config.url?.startsWith("http")) {
      config.baseURL = apiBaseUrl
    }
    const url = config.url ?? ""
    if (
      !url.includes("/auth/login") &&
      !url.includes("/auth/register") &&
      !url.includes("/auth/refresh")
    ) {
      let token = getAccessToken()
      const refreshToken = getRefreshToken()
      const tokenExpired = token ? isJwtTokenExpired(token, 15) : true

      if (tokenExpired && !url.includes("/auth/logout")) {
        if (refreshToken && !isJwtTokenExpired(refreshToken, 0)) {
          token = await refreshAccessToken(apiBaseUrl)
        } else if (token) {
          clearSessionTokens()
          token = null
        }
      }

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
      const originalRequest = error.config as RetryableRequestConfig | undefined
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
        if (lastRefreshWasTransientFailure) {
          ;(
            error as AxiosError & { _transientRefreshFailure?: boolean }
          )._transientRefreshFailure = true
        }
        return Promise.reject(error)
      }

      originalRequest.headers = originalRequest.headers || {}
      originalRequest.headers.Authorization = `Bearer ${newAccessToken}`
      return instance.request(originalRequest)
    },
  )
}
