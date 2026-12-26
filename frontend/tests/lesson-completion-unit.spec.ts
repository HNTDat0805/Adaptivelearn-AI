import { expect, test } from "@playwright/test"

import {
  computeLessonContentProfile,
  createVideoWatchState,
  EMBED_REQUIRED_STUDY_SEC,
  evaluateLessonCompletion,
  type LessonEngagementState,
  MIN_TEXT_STUDY_SEC,
  recordVideoTimeSample,
  resolveExternalResource,
  VIDEO_FALLBACK_STUDY_SEC,
  VIDEO_WATCH_THRESHOLD,
} from "../src/lib/lessonCompletion"

function createBaseEngagementState(
  overrides: Partial<LessonEngagementState> = {},
): LessonEngagementState {
  return {
    activeStudySeconds: 0,
    hasReachedContentEnd: false,
    videoWatchRatios: {},
    videoEndedIds: new Set<string>(),
    videoDurations: {},
    videoErrorIds: new Set<string>(),
    openedLinkIds: new Set<string>(),
    openedDocIds: new Set<string>(),
    ...overrides,
  }
}

test.describe("Automatic Lesson Completion Evaluation", () => {
  test("text-only lesson requires proportional active study time and scroll to end", () => {
    const words = Array.from({ length: 250 }, (_, i) => `tu${i}`).join(" ")
    const profile = computeLessonContentProfile({
      description: words,
      videos: [],
      documents: [],
    })

    // 250 words / 200 wpm * 60 * 0.4 = 30s
    const onlyScrolled = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: MIN_TEXT_STUDY_SEC,
        hasReachedContentEnd: true,
      }),
    )
    expect(onlyScrolled.isEligibleForCompletion).toBe(false)
    expect(
      onlyScrolled.criteria.find((c) => c.id === "study-time")?.satisfied,
    ).toBe(false)

    const onlyTime = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: 30,
        hasReachedContentEnd: false,
      }),
    )
    expect(onlyTime.isEligibleForCompletion).toBe(false)
    expect(
      onlyTime.criteria.find((c) => c.id === "content-scroll")?.satisfied,
    ).toBe(false)

    const complete = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: 30,
        hasReachedContentEnd: true,
      }),
    )
    expect(complete.isEligibleForCompletion).toBe(true)
    expect(complete.overallPercent).toBe(100)
  })

  test("playable HTML5 video rejects seek jumps and completes at 80% contiguous playback + scroll", () => {
    const profile = computeLessonContentProfile({
      description: "Bài giảng video",
      videos: [{ id: "vid-1", storage_path: "uploads/lecture1.mp4" }],
      documents: [],
    })

    // Simulate seek jump from 0s straight to 95s on a 100s video
    let watchState = createVideoWatchState()
    watchState = recordVideoTimeSample(watchState, 0, 100, true)
    watchState = recordVideoTimeSample(watchState, 95, 100, true)
    expect(watchState.watchRatio).toBe(0)

    const afterSeek = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        hasReachedContentEnd: true,
        videoWatchRatios: { "vid-1": watchState.watchRatio },
        videoDurations: { "vid-1": 100 },
      }),
    )
    expect(afterSeek.isEligibleForCompletion).toBe(false)

    // Simulate contiguous 1-second playback from 0s to 80s
    let playedState = createVideoWatchState()
    playedState = recordVideoTimeSample(playedState, 0, 100, true)
    for (let sec = 1; sec <= 80; sec += 1) {
      playedState = recordVideoTimeSample(playedState, sec, 100, true)
    }
    expect(playedState.watchRatio).toBeGreaterThanOrEqual(VIDEO_WATCH_THRESHOLD)

    const afterPlay = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        hasReachedContentEnd: true,
        videoWatchRatios: { "vid-1": playedState.watchRatio },
        videoDurations: { "vid-1": 100 },
      }),
    )
    expect(afterPlay.isEligibleForCompletion).toBe(true)
    expect(afterPlay.overallPercent).toBe(100)
  })

  test("playable video error falls back to active study time so student is not blocked", () => {
    const profile = computeLessonContentProfile({
      description: "Bài giảng video bị lỗi",
      videos: [{ id: "vid-err", storage_path: "uploads/broken.mp4" }],
      documents: [],
    })

    const incomplete = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: VIDEO_FALLBACK_STUDY_SEC - 1,
        hasReachedContentEnd: true,
        videoErrorIds: new Set(["vid-err"]),
      }),
    )
    expect(incomplete.isEligibleForCompletion).toBe(false)

    const complete = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: VIDEO_FALLBACK_STUDY_SEC,
        hasReachedContentEnd: true,
        videoErrorIds: new Set(["vid-err"]),
      }),
    )
    expect(complete.isEligibleForCompletion).toBe(true)
  })

  test("embedded iframe lesson (YouTube / Google Drive) requires 30s active study time + scroll", () => {
    const yt = resolveExternalResource(
      "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    )
    expect(yt.mode).toBe("embed")

    const profile = computeLessonContentProfile({
      description: "Xem video nhúng",
      videos: [
        { id: "yt-1", storage_path: "https://youtu.be/dQw4w9WgXcQ" },
        {
          id: "gd-1",
          storage_path: "https://drive.google.com/file/d/abc123/view",
        },
      ],
      documents: [],
    })
    expect(profile.embedVideoIds).toEqual(["yt-1", "gd-1"])

    const before = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: EMBED_REQUIRED_STUDY_SEC - 1,
        hasReachedContentEnd: true,
      }),
    )
    expect(before.isEligibleForCompletion).toBe(false)

    const after = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: EMBED_REQUIRED_STUDY_SEC,
        hasReachedContentEnd: true,
      }),
    )
    expect(after.isEligibleForCompletion).toBe(true)
  })

  test("document-only lesson requires opening/downloading at least 1 document + study time + scroll", () => {
    const profile = computeLessonContentProfile({
      description: "Đọc tài liệu đính kèm",
      videos: [],
      documents: [{ id: "doc-1" }, { id: "doc-2" }],
    })

    const withoutDoc = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: MIN_TEXT_STUDY_SEC,
        hasReachedContentEnd: true,
      }),
    )
    expect(withoutDoc.isEligibleForCompletion).toBe(false)
    expect(
      withoutDoc.criteria.find((c) => c.id === "documents")?.satisfied,
    ).toBe(false)

    const withOneDoc = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: MIN_TEXT_STUDY_SEC,
        hasReachedContentEnd: true,
        openedDocIds: new Set(["doc-1"]),
      }),
    )
    expect(withOneDoc.isEligibleForCompletion).toBe(true)
  })

  test("external link lesson requires visiting all external links + study time + scroll", () => {
    const profile = computeLessonContentProfile({
      description: "Tham khảo tài nguyên ngoài",
      videos: [
        { id: "link-1", storage_path: "https://example.com/resource-1" },
        { id: "link-2", storage_path: "https://example.com/resource-2" },
      ],
      documents: [],
    })
    expect(profile.externalLinkIds).toEqual(["link-1", "link-2"])

    const partial = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: MIN_TEXT_STUDY_SEC,
        hasReachedContentEnd: true,
        openedLinkIds: new Set(["link-1"]),
      }),
    )
    expect(partial.isEligibleForCompletion).toBe(false)

    const complete = evaluateLessonCompletion(
      profile,
      createBaseEngagementState({
        activeStudySeconds: MIN_TEXT_STUDY_SEC,
        hasReachedContentEnd: true,
        openedLinkIds: new Set(["link-1", "link-2"]),
      }),
    )
    expect(complete.isEligibleForCompletion).toBe(true)
  })
})

