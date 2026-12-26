export const VIDEO_WATCH_THRESHOLD = 0.8
export const MAX_CONTIGUOUS_PLAYBACK_DELTA_SEC = 2.5
export const SHORT_VIDEO_DURATION_SEC = 3
export const EMBED_REQUIRED_STUDY_SEC = 30
export const VIDEO_FALLBACK_STUDY_SEC = 20
export const MIN_TEXT_STUDY_SEC = 10
export const MAX_TEXT_STUDY_SEC = 45
export const DEFAULT_STUDY_SEC = 10
export const READING_WORDS_PER_MINUTE = 200
export const READING_TIME_FACTOR = 0.4

export interface ResolvedExternalResource {
  mode: "video" | "embed" | "link" | "invalid"
  openUrl: string
  embedUrl?: string
  hostLabel?: string
}

export function normalizeHttpUrl(rawUrl: string): URL | null {
  const trimmed = rawUrl.trim()
  if (!trimmed) return null
  let candidate = trimmed
  if (
    !/^[a-z][a-z0-9+.-]*:/i.test(candidate) &&
    /^(?:www\.|youtu\.be\/|youtube\.com\/|m\.youtube\.com\/|drive\.google\.com\/|docs\.google\.com\/|vimeo\.com\/|loom\.com\/)/i.test(
      candidate,
    )
  ) {
    candidate = `https://${candidate}`
  }
  try {
    const parsed = new URL(candidate)
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null
    }
    return parsed
  } catch {
    return null
  }
}

export function isDirectVideoUrl(rawUrl: string): boolean {
  const clean = rawUrl.split(/[?#]/)[0].toLowerCase()
  return (
    clean.endsWith(".mp4") ||
    clean.endsWith(".webm") ||
    clean.endsWith(".mov") ||
    clean.endsWith(".ogg")
  )
}

export function resolveExternalResource(
  rawUrl: string,
): ResolvedExternalResource {
  const parsed = normalizeHttpUrl(rawUrl)
  if (!parsed) {
    return { mode: "invalid", openUrl: "" }
  }
  const openUrl = parsed.toString()
  const host = parsed.hostname.toLowerCase()
  const hostLabel = host.replace(/^www\./, "")

  if (isDirectVideoUrl(openUrl)) {
    return { mode: "video", openUrl, hostLabel }
  }

  // YouTube: watch?v=, youtu.be/, /shorts/, /live/, /embed/
  if (host.includes("youtube.com")) {
    const watchId = parsed.searchParams.get("v")
    if (parsed.pathname === "/watch" && watchId) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://www.youtube.com/embed/${watchId}`,
        hostLabel,
      }
    }
    const ytMatch = /^\/(?:shorts|live|embed)\/([^/?#]+)/i.exec(parsed.pathname)
    if (ytMatch?.[1]) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://www.youtube.com/embed/${ytMatch[1]}`,
        hostLabel,
      }
    }
  }
  if (host === "youtu.be" && parsed.pathname.length > 1) {
    const id = parsed.pathname.slice(1).split("/")[0]
    if (id) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://www.youtube.com/embed/${id}`,
        hostLabel,
      }
    }
  }

  // Vimeo
  const vimeoMatch =
    host === "player.vimeo.com"
      ? /^\/video\/(\d+)/.exec(parsed.pathname)
      : host.includes("vimeo.com")
        ? /^\/(\d+)/.exec(parsed.pathname)
        : null
  if (vimeoMatch?.[1]) {
    return {
      mode: "embed",
      openUrl,
      embedUrl: `https://player.vimeo.com/video/${vimeoMatch[1]}`,
      hostLabel,
    }
  }

  // Google Drive files
  if (host === "drive.google.com") {
    const driveFileMatch = /^\/file\/d\/([^/]+)/.exec(parsed.pathname)
    const driveId = driveFileMatch?.[1] || parsed.searchParams.get("id")
    if (driveId) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://drive.google.com/file/d/${driveId}/preview`,
        hostLabel,
      }
    }
  }

  // Google Docs / Slides / Sheets
  if (host === "docs.google.com") {
    const gdocMatch =
      /^\/(document|presentation|spreadsheets)\/d\/([^/]+)/.exec(
        parsed.pathname,
      )
    if (gdocMatch?.[1] && gdocMatch[2]) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://docs.google.com/${gdocMatch[1]}/d/${gdocMatch[2]}/preview`,
        hostLabel,
      }
    }
  }

  // Loom
  if (host.includes("loom.com")) {
    const loomMatch = /^\/(?:share|embed)\/([^/?#]+)/.exec(parsed.pathname)
    if (loomMatch?.[1]) {
      return {
        mode: "embed",
        openUrl,
        embedUrl: `https://www.loom.com/embed/${loomMatch[1]}`,
        hostLabel,
      }
    }
  }

  return { mode: "link", openUrl, hostLabel }
}

export interface VideoWatchSampleState {
  lastTime: number | null
  watchedSeconds: Set<number>
  watchRatio: number
}

export function createVideoWatchState(): VideoWatchSampleState {
  return {
    lastTime: null,
    watchedSeconds: new Set<number>(),
    watchRatio: 0,
  }
}

/**
 * Records contiguous playback coverage for a playable HTML5 <video>.
 * Seek jumps larger than MAX_CONTIGUOUS_PLAYBACK_DELTA_SEC do not add watched seconds.
 */
export function recordVideoTimeSample(
  prevState: VideoWatchSampleState,
  currentTime: number,
  duration: number,
  isPlaying: boolean,
): VideoWatchSampleState {
  if (
    !Number.isFinite(currentTime) ||
    currentTime < 0 ||
    !Number.isFinite(duration) ||
    duration <= 0
  ) {
    return prevState
  }

  const watchedSeconds = new Set(prevState.watchedSeconds)
  const prevTime = prevState.lastTime

  if (isPlaying && prevTime !== null) {
    const delta = currentTime - prevTime
    if (delta > 0 && delta <= MAX_CONTIGUOUS_PLAYBACK_DELTA_SEC) {
      const startBucket = Math.floor(prevTime)
      const endBucket = Math.min(
        Math.floor(currentTime),
        Math.max(0, Math.ceil(duration) - 1),
      )
      for (let sec = startBucket; sec <= endBucket; sec += 1) {
        watchedSeconds.add(sec)
      }
    }
  }

  const totalBuckets = Math.max(1, Math.ceil(duration))
  const watchRatio = Math.min(1, watchedSeconds.size / totalBuckets)

  return {
    lastTime: currentTime,
    watchedSeconds,
    watchRatio,
  }
}

export interface LessonVideoInput {
  id: string
  storage_path?: string | null
}

export interface LessonDocumentInput {
  id: string
}

export interface LessonContentInput {
  description?: string | null
  videos?: LessonVideoInput[] | null
  documents?: LessonDocumentInput[] | null
}

export interface LessonContentProfile {
  playableVideoIds: string[]
  embedVideoIds: string[]
  externalLinkIds: string[]
  documentIds: string[]
  wordCount: number
}

export function computeLessonContentProfile(
  lesson: LessonContentInput,
): LessonContentProfile {
  const playableVideoIds: string[] = []
  const embedVideoIds: string[] = []
  const externalLinkIds: string[] = []

  for (const vid of lesson.videos ?? []) {
    const rawPath = (vid.storage_path || "").trim()
    const resolved = resolveExternalResource(rawPath)
    if (resolved.mode === "link") {
      externalLinkIds.push(vid.id)
    } else if (resolved.mode === "embed") {
      embedVideoIds.push(vid.id)
    } else if (resolved.mode === "video" || rawPath.length > 0) {
      playableVideoIds.push(vid.id)
    }
  }

  const documentIds = (lesson.documents ?? []).map((doc) => doc.id)
  const trimmedDesc = (lesson.description || "").trim()
  const wordCount = trimmedDesc ? trimmedDesc.split(/\s+/).length : 0

  return {
    playableVideoIds,
    embedVideoIds,
    externalLinkIds,
    documentIds,
    wordCount,
  }
}

function computeTextStudySeconds(wordCount: number): number {
  if (wordCount <= 0) return 0
  const estimated = Math.round(
    (wordCount / READING_WORDS_PER_MINUTE) * 60 * READING_TIME_FACTOR,
  )
  return Math.min(MAX_TEXT_STUDY_SEC, Math.max(MIN_TEXT_STUDY_SEC, estimated))
}

export function computeRequiredStudySeconds(
  profile: LessonContentProfile,
  erroredVideoCount: number,
): number {
  const textSec = computeTextStudySeconds(profile.wordCount)

  if (profile.playableVideoIds.length > 0 && erroredVideoCount === 0) {
    return 0
  }
  if (profile.embedVideoIds.length > 0) {
    return Math.min(
      MAX_TEXT_STUDY_SEC,
      Math.max(EMBED_REQUIRED_STUDY_SEC, textSec),
    )
  }
  if (erroredVideoCount > 0) {
    return Math.max(VIDEO_FALLBACK_STUDY_SEC, textSec)
  }
  if (profile.wordCount > 0) {
    return textSec
  }
  return DEFAULT_STUDY_SEC
}

export interface LessonEngagementState {
  activeStudySeconds: number
  hasReachedContentEnd: boolean
  videoWatchRatios: Record<string, number>
  videoEndedIds: Set<string>
  videoDurations: Record<string, number>
  videoErrorIds: Set<string>
  openedLinkIds: Set<string>
  openedDocIds: Set<string>
}

export interface CompletionCriterion {
  id: string
  label: string
  detail: string
  satisfied: boolean
  progress: number
}

export interface LessonCompletionEvaluation {
  criteria: CompletionCriterion[]
  overallPercent: number
  isEligibleForCompletion: boolean
}

export function evaluateLessonCompletion(
  profile: LessonContentProfile,
  state: LessonEngagementState,
): LessonCompletionEvaluation {
  const criteria: CompletionCriterion[] = []

  const nonErroredPlayableIds = profile.playableVideoIds.filter(
    (id) => !state.videoErrorIds.has(id),
  )
  const erroredVideoCount =
    profile.playableVideoIds.length - nonErroredPlayableIds.length

  // 1. Playable HTML5 video watch coverage
  if (nonErroredPlayableIds.length > 0) {
    let satisfiedCount = 0
    let ratioSum = 0

    for (const vidId of nonErroredPlayableIds) {
      const ratio = state.videoWatchRatios[vidId] ?? 0
      const duration = state.videoDurations[vidId] ?? 0
      const isShortEnded =
        state.videoEndedIds.has(vidId) &&
        duration > 0 &&
        duration <= SHORT_VIDEO_DURATION_SEC
      const satisfied = ratio >= VIDEO_WATCH_THRESHOLD || isShortEnded
      if (satisfied) {
        satisfiedCount += 1
        ratioSum += 1
      } else {
        ratioSum += Math.min(1, ratio / VIDEO_WATCH_THRESHOLD)
      }
    }

    const avgProgress = ratioSum / nonErroredPlayableIds.length
    const detail =
      nonErroredPlayableIds.length === 1
        ? `${Math.round((state.videoWatchRatios[nonErroredPlayableIds[0]] ?? 0) * 100)}% / ${Math.round(VIDEO_WATCH_THRESHOLD * 100)}%`
        : `${satisfiedCount}/${nonErroredPlayableIds.length} video đạt ≥${Math.round(VIDEO_WATCH_THRESHOLD * 100)}%`

    criteria.push({
      id: "video-watch",
      label:
        nonErroredPlayableIds.length === 1
          ? "Xem video bài giảng"
          : "Xem các video bài giảng",
      detail,
      satisfied: satisfiedCount === nonErroredPlayableIds.length,
      progress: avgProgress,
    })
  }

  // 2. Active visible study time (embeds, errored video fallback, or text/doc lessons)
  const requiredStudySeconds = computeRequiredStudySeconds(
    profile,
    erroredVideoCount,
  )
  if (requiredStudySeconds > 0) {
    const clampedStudy = Math.min(
      requiredStudySeconds,
      Math.max(0, Math.floor(state.activeStudySeconds)),
    )
    criteria.push({
      id: "study-time",
      label: "Thời gian học chủ động",
      detail: `${clampedStudy}s / ${requiredStudySeconds}s`,
      satisfied: state.activeStudySeconds >= requiredStudySeconds,
      progress: Math.min(1, clampedStudy / requiredStudySeconds),
    })
  }

  // 3. Scroll-to-end reading coverage
  const hasAnyContent =
    profile.wordCount > 0 ||
    profile.playableVideoIds.length > 0 ||
    profile.embedVideoIds.length > 0 ||
    profile.externalLinkIds.length > 0 ||
    profile.documentIds.length > 0
  if (hasAnyContent) {
    criteria.push({
      id: "content-scroll",
      label: "Xem hết nội dung bài học",
      detail: state.hasReachedContentEnd
        ? "Đã xem hết nội dung"
        : "Cuộn xuống cuối bài",
      satisfied: state.hasReachedContentEnd,
      progress: state.hasReachedContentEnd ? 1 : 0,
    })
  }

  // 4. External link visits
  if (profile.externalLinkIds.length > 0) {
    const openedCount = profile.externalLinkIds.filter((id) =>
      state.openedLinkIds.has(id),
    ).length
    criteria.push({
      id: "external-links",
      label: "Mở liên kết ngoài",
      detail: `${openedCount}/${profile.externalLinkIds.length} liên kết`,
      satisfied: openedCount >= profile.externalLinkIds.length,
      progress: Math.min(1, openedCount / profile.externalLinkIds.length),
    })
  }

  // 5. Attached documents (when there are no playable or embedded videos)
  if (
    profile.documentIds.length > 0 &&
    profile.playableVideoIds.length === 0 &&
    profile.embedVideoIds.length === 0
  ) {
    const openedCount = profile.documentIds.filter((id) =>
      state.openedDocIds.has(id),
    ).length
    const satisfied = openedCount >= 1
    criteria.push({
      id: "documents",
      label: "Mở hoặc tải tài liệu đính kèm",
      detail: `${Math.min(1, openedCount)}/1 tài liệu`,
      satisfied,
      progress: satisfied ? 1 : 0,
    })
  }

  if (criteria.length === 0) {
    return {
      criteria: [],
      overallPercent: 100,
      isEligibleForCompletion: true,
    }
  }

  const overallPercent = Math.round(
    (criteria.reduce((sum, item) => sum + item.progress, 0) / criteria.length) *
      100,
  )
  const isEligibleForCompletion = criteria.every((item) => item.satisfied)

  return {
    criteria,
    overallPercent,
    isEligibleForCompletion,
  }
}

