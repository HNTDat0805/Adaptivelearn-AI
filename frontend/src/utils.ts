import { AxiosError } from "axios"

function extractErrorMessage(err: Error): string {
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

export const getInitials = (name: string): string => {
  return name
    .split(" ")
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase()
}

export * from "./utils/roles"
