const VIOLATION_REASON_LABELS: Record<string, string> = {
  WINDOW_BLUR: "rời khỏi cửa sổ bài thi",
  TAB_SWITCH: "chuyển tab trình duyệt",
  CAMERA_OFF: "tắt camera",
  CAMERA_INTERRUPTED: "gián đoạn luồng camera",
  CAMERA_PERMISSION_DENIED: "từ chối quyền camera",
  CAMERA_OCCLUDED: "che khuất ống kính camera",
  TIME_EXPIRED: "hết thời gian làm bài",
}

export function formatViolationTypeLabel(type?: string | null): string {
  if (!type) return "gián đoạn giám sát"
  const key = type.trim().toUpperCase()
  return VIOLATION_REASON_LABELS[key] || "vi phạm quy định làm bài"
}

export function formatAutoSubmittedReason(reason?: string | null): string {
  if (!reason) return "không xác định"
  const raw = reason.trim()
  if (raw.startsWith("MAX_VIOLATIONS_EXCEEDED:")) {
    const code = raw.slice("MAX_VIOLATIONS_EXCEEDED:".length).trim()
    return formatViolationTypeLabel(code)
  }
  const upper = raw.toUpperCase()
  if (VIOLATION_REASON_LABELS[upper]) {
    return VIOLATION_REASON_LABELS[upper]
  }
  if (/^[A-Z0-9_:]+$/.test(raw)) {
    return "đã vượt quá số lần cảnh báo cho phép"
  }
  return raw
}
