import { AxiosError } from "axios"

export function extractErrorMessage(err: Error): string {
  if (err instanceof AxiosError) {
    const data = err.response?.data as
      | {
          error?: { message?: string }
          detail?: string | Array<{ msg?: string }>
        }
      | undefined
    if (typeof data?.error?.message === "string" && data.error.message.trim()) {
      return data.error.message
    }
    const errDetail = data?.detail
    if (Array.isArray(errDetail) && errDetail.length > 0 && errDetail[0]?.msg) {
      return errDetail[0].msg
    }
    if (typeof errDetail === "string" && errDetail.trim()) {
      return errDetail
    }
    return err.message
  }
  return "Đã xảy ra lỗi."
}

export function getApiErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof AxiosError) {
    return extractErrorMessage(err) || fallback
  }
  const maybeObj = err as {
    response?: {
      data?: {
        error?: { message?: string }
        detail?: string | Array<{ msg?: string }>
      }
    }
    message?: string
  }
  const envelopeMsg = maybeObj?.response?.data?.error?.message
  if (typeof envelopeMsg === "string" && envelopeMsg.trim()) {
    return envelopeMsg
  }
  const detail = maybeObj?.response?.data?.detail
  if (typeof detail === "string" && detail.trim()) {
    return detail
  }
  if (Array.isArray(detail) && detail.length > 0 && detail[0]?.msg) {
    return detail[0].msg
  }
  if (err instanceof Error && err.message.trim()) {
    return err.message
  }
  return fallback
}

export const handleError = function (this: (msg: string) => void, err: Error) {
  const errorMessage = extractErrorMessage(err)
  this(errorMessage)
}

/**
 * Safely closes a WebSocket without triggering Chrome's
 * "WebSocket is closed before the connection is established" console error
 * when tearing down mid-handshake (readyState === WebSocket.CONNECTING).
 */
export function safeCloseWebSocket(ws: WebSocket | null | undefined): void {
  if (!ws) return
  try {
    ws.onmessage = null
    if (ws.readyState === WebSocket.OPEN) {
      ws.close()
    } else if (ws.readyState === WebSocket.CONNECTING) {
      ws.onerror = null
      ws.onclose = null
      ws.onopen = () => {
        try {
          ws.close()
        } catch {
          // Ignore delayed socket teardown error
        }
      }
    }
  } catch {
    // Ignore socket teardown error
  }
}

export const getInitials = (name: string): string => {
  return name
    .split(" ")
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase()
}

/**
 * Serializes asynchronous operations (e.g. WebRTC PeerConnection SDP/ICE steps)
 * sharing the same key so concurrent events cannot race or clobber state.
 */
export function enqueueKeyedAsyncOp(
  queueMap: Map<string, Promise<void>>,
  key: string,
  op: () => Promise<void>,
): Promise<void> {
  const prev = queueMap.get(key) ?? Promise.resolve()
  const next = prev
    .then(op)
    .catch(() => undefined)
    .finally(() => {
      if (queueMap.get(key) === next) {
        queueMap.delete(key)
      }
    })
  queueMap.set(key, next)
  return next
}

/**
 * Returns true if at least one RTCIceServer entry exposes a turn: or turns: URL.
 */
export function iceServersHaveTurn(
  servers: RTCIceServer[] | null | undefined,
): boolean {
  if (!Array.isArray(servers) || servers.length === 0) return false
  for (const entry of servers) {
    if (!entry) continue
    const rawUrls = entry.urls
    const candidates = Array.isArray(rawUrls)
      ? rawUrls
      : typeof rawUrls === "string"
        ? [rawUrls]
        : []
    for (const url of candidates) {
      const lowered = String(url).trim().toLowerCase()
      if (lowered.startsWith("turn:") || lowered.startsWith("turns:")) {
        return true
      }
    }
  }
  return false
}

export * from "./roles"
