import { useEffect, useRef } from "react"

export function MediaStreamVideo({
  stream,
  muted = false,
  className = "",
}: {
  stream: MediaStream | null
  muted?: boolean
  className?: string
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null)

  useEffect(() => {
    const el = videoRef.current
    if (!el) return
    if (el.srcObject !== stream) {
      el.srcObject = stream
    }
    const tryPlay = () => {
      void el.play().catch(() => {})
    }
    el.addEventListener("loadedmetadata", tryPlay)
    if (stream) {
      tryPlay()
    }
    return () => {
      el.removeEventListener("loadedmetadata", tryPlay)
    }
  }, [stream])

  if (!stream) return null
  return (
    <video
      ref={videoRef}
      autoPlay
      playsInline
      muted={muted}
      className={className}
    />
  )
}

export function MediaStreamAudio({
  stream,
  unlockEpoch = 0,
  onAutoplayBlocked,
  testId,
}: {
  stream: MediaStream | null
  unlockEpoch?: number
  onAutoplayBlocked?: () => void
  testId?: string
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const onBlockedRef = useRef(onAutoplayBlocked)
  onBlockedRef.current = onAutoplayBlocked

  // biome-ignore lint/correctness/useExhaustiveDependencies: unlockEpoch intentionally triggers retry playback after user gesture
  useEffect(() => {
    const el = audioRef.current
    if (!el) return
    if (el.srcObject !== stream) {
      el.srcObject = stream
    }
    if (!stream) return

    const tryPlay = () => {
      const liveAudioTracks = stream
        .getAudioTracks()
        .filter((t) => t.readyState === "live")
      if (liveAudioTracks.length === 0) return
      void el.play().catch((err: unknown) => {
        const name =
          err && typeof err === "object" && "name" in err
            ? String((err as { name: string }).name)
            : ""
        if (name === "NotAllowedError") {
          onBlockedRef.current?.()
        }
      })
    }

    const trackedAudio = new Set<MediaStreamTrack>()
    const bindTrack = (track: MediaStreamTrack) => {
      if (track.kind !== "audio" || trackedAudio.has(track)) return
      trackedAudio.add(track)
      track.addEventListener("unmute", tryPlay)
    }

    for (const t of stream.getAudioTracks()) {
      bindTrack(t)
    }

    const handleAddTrack = (evt: MediaStreamTrackEvent) => {
      if (evt.track.kind === "audio") {
        bindTrack(evt.track)
        tryPlay()
      }
    }

    el.addEventListener("loadedmetadata", tryPlay)
    stream.addEventListener("addtrack", handleAddTrack)
    tryPlay()

    return () => {
      el.removeEventListener("loadedmetadata", tryPlay)
      stream.removeEventListener("addtrack", handleAddTrack)
      for (const t of trackedAudio) {
        t.removeEventListener("unmute", tryPlay)
      }
    }
  }, [stream, unlockEpoch])

  if (!stream || stream.getAudioTracks().length === 0) return null
  return (
    // biome-ignore lint/a11y/useMediaCaption: live WebRTC peer audio stream has no pre-recorded captions
    <audio
      ref={audioRef}
      autoPlay
      playsInline
      data-testid={testId}
      className="sr-only"
    />
  )
}
