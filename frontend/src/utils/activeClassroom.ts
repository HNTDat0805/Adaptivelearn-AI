export interface ActiveClassroomState {
  sessionId: string
  title: string
  className: string
}

const STORAGE_KEY = "adaptivelearn_active_classroom"
const CHANGE_EVENT = "adaptivelearn:active-classroom-changed"

export function getActiveClassroom(): ActiveClassroomState | null {
  if (typeof window === "undefined") return null
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<ActiveClassroomState>
    if (
      typeof parsed.sessionId === "string" &&
      parsed.sessionId.trim().length > 0
    ) {
      return {
        sessionId: parsed.sessionId,
        title: typeof parsed.title === "string" ? parsed.title : "Phòng học",
        className:
          typeof parsed.className === "string" && parsed.className.trim()
            ? parsed.className
            : typeof parsed.title === "string" && parsed.title.trim()
              ? parsed.title
              : "Phòng học trực tuyến",
      }
    }
    return null
  } catch {
    return null
  }
}

export function setActiveClassroom(state: ActiveClassroomState | null): void {
  if (typeof window === "undefined") return
  try {
    if (state) {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state))
    } else {
      window.sessionStorage.removeItem(STORAGE_KEY)
    }
    window.dispatchEvent(new CustomEvent(CHANGE_EVENT, { detail: state }))
  } catch {
    // Ignore storage access errors in restricted browsers
  }
}

export function subscribeActiveClassroom(
  onChange: (state: ActiveClassroomState | null) => void,
): () => void {
  if (typeof window === "undefined") return () => {}
  const handler = () => {
    onChange(getActiveClassroom())
  }
  window.addEventListener(CHANGE_EVENT, handler)
  window.addEventListener("storage", handler)
  return () => {
    window.removeEventListener(CHANGE_EVENT, handler)
    window.removeEventListener("storage", handler)
  }
}
