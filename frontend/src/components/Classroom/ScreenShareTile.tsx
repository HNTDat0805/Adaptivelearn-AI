import {
  Maximize2,
  Minimize2,
  MonitorUp,
  Pin,
  PinOff,
  RotateCcw,
  ZoomIn,
  ZoomOut,
} from "lucide-react"
import {
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react"
import { MediaStreamVideo } from "@/components/Classroom/MediaStreamElements"
import { Button } from "@/components/ui/button"

const ZOOM_STEPS = [1, 1.25, 1.5, 2, 2.5, 3] as const
const MIN_ZOOM = 1
const MAX_ZOOM = 3

interface PanOffset {
  x: number
  y: number
}

export interface ScreenShareTileProps {
  stream: MediaStream | null
  hasLiveVideo: boolean
  label: string
  testId: string
  isPinned: boolean
  isFullscreen: boolean
  isPeerFailed?: boolean
  pcState?: RTCPeerConnectionState
  hasTurn?: boolean
  onRetryPeer?: () => void
  onTogglePin: () => void
  onToggleFullscreen: () => void
  onExitFullscreen: () => void
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function clampPanForRect(
  pan: PanOffset,
  zoom: number,
  width: number,
  height: number,
): PanOffset {
  if (zoom <= MIN_ZOOM || width <= 0 || height <= 0) {
    return { x: 0, y: 0 }
  }
  const maxX = (width * (zoom - 1)) / 2
  const maxY = (height * (zoom - 1)) / 2
  return {
    x: clamp(pan.x, -maxX, maxX),
    y: clamp(pan.y, -maxY, maxY),
  }
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target.isContentEditable
  )
}

export function ScreenShareTile({
  stream,
  hasLiveVideo,
  label,
  testId,
  isPinned,
  isFullscreen,
  isPeerFailed = false,
  pcState,
  hasTurn = false,
  onRetryPeer,
  onTogglePin,
  onToggleFullscreen,
  onExitFullscreen,
}: ScreenShareTileProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const viewportRef = useRef<HTMLDivElement | null>(null)
  const enteredNativeFullscreenRef = useRef(false)
  const onExitFullscreenRef = useRef(onExitFullscreen)
  onExitFullscreenRef.current = onExitFullscreen

  const [zoom, setZoom] = useState(MIN_ZOOM)
  const [pan, setPan] = useState<PanOffset>({ x: 0, y: 0 })
  const [isDragging, setIsDragging] = useState(false)

  const zoomRef = useRef(zoom)
  zoomRef.current = zoom
  const panRef = useRef(pan)
  panRef.current = pan
  const dragStateRef = useRef<{
    pointerId: number
    startX: number
    startY: number
    originX: number
    originY: number
  } | null>(null)

  const resetView = useCallback(() => {
    setZoom(MIN_ZOOM)
    setPan({ x: 0, y: 0 })
    dragStateRef.current = null
    setIsDragging(false)
  }, [])

  const applyZoom = useCallback(
    (nextZoomRaw: number, nextPanRaw?: PanOffset) => {
      const nextZoom = clamp(Number(nextZoomRaw.toFixed(2)), MIN_ZOOM, MAX_ZOOM)
      if (nextZoom <= MIN_ZOOM) {
        setZoom(MIN_ZOOM)
        setPan({ x: 0, y: 0 })
        return
      }
      const rect = viewportRef.current?.getBoundingClientRect()
      const basePan = nextPanRaw ?? panRef.current
      const clamped = rect
        ? clampPanForRect(basePan, nextZoom, rect.width, rect.height)
        : basePan
      setZoom(nextZoom)
      setPan(clamped)
    },
    [],
  )

  const stepZoomIn = useCallback(() => {
    const current = zoomRef.current
    const next = ZOOM_STEPS.find((s) => s > current + 0.001) ?? MAX_ZOOM
    applyZoom(next)
  }, [applyZoom])

  const stepZoomOut = useCallback(() => {
    const current = zoomRef.current
    let next: number = MIN_ZOOM
    for (const s of ZOOM_STEPS) {
      if (s < current - 0.001) {
        next = s
      }
    }
    applyZoom(next)
  }, [applyZoom])

  // Reset zoom/pan when live video disappears
  useEffect(() => {
    if (
      !hasLiveVideo &&
      (zoomRef.current !== MIN_ZOOM ||
        panRef.current.x !== 0 ||
        panRef.current.y !== 0)
    ) {
      resetView()
    }
  }, [hasLiveVideo, resetView])

  // Re-clamp pan when viewport resizes (e.g., entering/exiting fullscreen or sidebar toggle)
  useEffect(() => {
    const el = viewportRef.current
    if (!el || typeof ResizeObserver === "undefined") return
    const observer = new ResizeObserver(() => {
      const currentZoom = zoomRef.current
      if (currentZoom <= MIN_ZOOM) return
      const rect = el.getBoundingClientRect()
      const nextPan = clampPanForRect(
        panRef.current,
        currentZoom,
        rect.width,
        rect.height,
      )
      if (nextPan.x !== panRef.current.x || nextPan.y !== panRef.current.y) {
        setPan(nextPan)
      }
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  // Fullscreen overlay body scroll lock + best-effort native Fullscreen API
  useEffect(() => {
    if (!isFullscreen) {
      if (document.fullscreenElement && enteredNativeFullscreenRef.current) {
        enteredNativeFullscreenRef.current = false
        void document.exitFullscreen?.().catch(() => {})
      }
      return
    }

    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = "hidden"

    const el = containerRef.current
    if (el && !document.fullscreenElement && el.requestFullscreen) {
      void el
        .requestFullscreen()
        .then(() => {
          enteredNativeFullscreenRef.current = true
        })
        .catch(() => {
          // CSS fixed overlay remains active in headless/sandboxed environments
        })
    }

    return () => {
      document.body.style.overflow = prevOverflow
      if (document.fullscreenElement && enteredNativeFullscreenRef.current) {
        enteredNativeFullscreenRef.current = false
        void document.exitFullscreen?.().catch(() => {})
      }
    }
  }, [isFullscreen])

  // Listen to OS/browser fullscreen exit
  useEffect(() => {
    const handleFullscreenChange = () => {
      if (!document.fullscreenElement && enteredNativeFullscreenRef.current) {
        enteredNativeFullscreenRef.current = false
        onExitFullscreenRef.current()
      }
    }
    document.addEventListener("fullscreenchange", handleFullscreenChange)
    return () => {
      document.removeEventListener("fullscreenchange", handleFullscreenChange)
    }
  }, [])

  // Keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (isEditableTarget(e.target)) return
      if (e.key === "Escape") {
        if (isFullscreen) {
          e.preventDefault()
          if (
            document.fullscreenElement &&
            enteredNativeFullscreenRef.current
          ) {
            enteredNativeFullscreenRef.current = false
            void document.exitFullscreen?.().catch(() => {})
          }
          onExitFullscreenRef.current()
        } else if (zoomRef.current > MIN_ZOOM) {
          e.preventDefault()
          resetView()
        }
        return
      }

      if (!isFullscreen || !hasLiveVideo) return

      if (e.key === "+" || e.key === "=") {
        e.preventDefault()
        stepZoomIn()
      } else if (e.key === "-") {
        e.preventDefault()
        stepZoomOut()
      } else if (e.key === "0") {
        e.preventDefault()
        resetView()
      }
    }
    window.addEventListener("keydown", handleKeyDown)
    return () => window.removeEventListener("keydown", handleKeyDown)
  }, [hasLiveVideo, isFullscreen, resetView, stepZoomIn, stepZoomOut])

  // Non-passive wheel zoom listener
  useEffect(() => {
    const el = viewportRef.current
    if (!el) return
    const handleWheel = (e: WheelEvent) => {
      if (!hasLiveVideo) return
      const shouldZoom =
        isFullscreen || e.ctrlKey || e.metaKey || zoomRef.current > MIN_ZOOM
      if (!shouldZoom) return
      e.preventDefault()
      const delta = e.deltaY < 0 ? 0.25 : -0.25
      const currentZoom = zoomRef.current
      const nextZoom = clamp(currentZoom + delta, MIN_ZOOM, MAX_ZOOM)
      if (Math.abs(nextZoom - currentZoom) < 0.001) return

      if (nextZoom <= MIN_ZOOM) {
        applyZoom(MIN_ZOOM)
        return
      }

      const rect = el.getBoundingClientRect()
      const cursorX = e.clientX - rect.left - rect.width / 2
      const cursorY = e.clientY - rect.top - rect.height / 2
      const ratio = nextZoom / currentZoom
      const nextPan = {
        x: cursorX - (cursorX - panRef.current.x) * ratio,
        y: cursorY - (cursorY - panRef.current.y) * ratio,
      }
      applyZoom(nextZoom, nextPan)
    }
    el.addEventListener("wheel", handleWheel, { passive: false })
    return () => el.removeEventListener("wheel", handleWheel)
  }, [applyZoom, hasLiveVideo, isFullscreen])

  const handlePointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!hasLiveVideo || zoomRef.current <= MIN_ZOOM || e.button !== 0) return
    e.currentTarget.setPointerCapture?.(e.pointerId)
    dragStateRef.current = {
      pointerId: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      originX: panRef.current.x,
      originY: panRef.current.y,
    }
    setIsDragging(true)
  }

  const handlePointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragStateRef.current
    if (!drag || drag.pointerId !== e.pointerId) return
    const el = viewportRef.current
    if (!el) return
    const rect = el.getBoundingClientRect()
    const rawPan = {
      x: drag.originX + (e.clientX - drag.startX),
      y: drag.originY + (e.clientY - drag.startY),
    }
    setPan(clampPanForRect(rawPan, zoomRef.current, rect.width, rect.height))
  }

  const endDrag = (e: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragStateRef.current
    if (!drag || drag.pointerId !== e.pointerId) return
    try {
      e.currentTarget.releasePointerCapture?.(e.pointerId)
    } catch {
      // Ignore if pointer capture was already released
    }
    dragStateRef.current = null
    setIsDragging(false)
  }

  const handleDoubleClick = (e: ReactMouseEvent<HTMLDivElement>) => {
    if (!isPinned && !isFullscreen) {
      onTogglePin()
      return
    }
    if (!hasLiveVideo) return
    if (zoomRef.current > MIN_ZOOM) {
      resetView()
      return
    }
    const el = viewportRef.current
    if (!el) {
      applyZoom(2)
      return
    }
    const rect = el.getBoundingClientRect()
    const offsetX = e.clientX - rect.left - rect.width / 2
    const offsetY = e.clientY - rect.top - rect.height / 2
    const targetZoom = 2
    applyZoom(targetZoom, {
      x: -offsetX * (targetZoom - 1),
      y: -offsetY * (targetZoom - 1),
    })
  }

  const showZoomToolbar = hasLiveVideo && (isPinned || isFullscreen)
  const zoomPercent = Math.round(zoom * 100)

  const rootClassName = isFullscreen
    ? "fixed inset-0 z-50 bg-black flex flex-col select-none"
    : isPinned
      ? "relative w-full aspect-video max-h-[70vh] rounded-xl overflow-hidden bg-black border border-primary/50 flex flex-col select-none"
      : "relative aspect-video rounded-xl overflow-hidden bg-black border border-primary/50 flex items-center justify-center group select-none"

  const cursorClass =
    hasLiveVideo && zoom > MIN_ZOOM
      ? isDragging
        ? "cursor-grabbing"
        : "cursor-grab"
      : ""

  const stopProp = (e: { stopPropagation: () => void }) => {
    e.stopPropagation()
  }

  return (
    <div
      ref={containerRef}
      data-testid={testId}
      data-pinned={isPinned ? "true" : "false"}
      data-fullscreen={isFullscreen ? "true" : "false"}
      data-zoom={zoomPercent}
      className={rootClassName}
    >
      {/* Fullscreen Top Overlay Bar */}
      {isFullscreen && (
        <div className="absolute top-0 inset-x-0 z-20 flex items-center justify-between gap-3 px-4 py-3 bg-gradient-to-b from-black/80 via-black/45 to-transparent text-white">
          <div className="flex items-center gap-2 min-w-0">
            <MonitorUp
              className="size-4 text-primary shrink-0"
              aria-hidden="true"
            />
            <span className="text-sm font-medium truncate">{label}</span>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <span className="hidden md:inline text-[11px] text-white/75">
              Cuộn hoặc +/- để thu phóng • Kéo để di chuyển • Esc để thoát
            </span>
            <button
              type="button"
              onClick={onExitFullscreen}
              onPointerDown={stopProp}
              onDoubleClick={stopProp}
              aria-label="Thu nhỏ"
              className="inline-flex items-center gap-1.5 rounded-full bg-white/15 hover:bg-white/25 border border-white/20 px-3 py-1.5 text-xs font-medium text-white transition-colors cursor-pointer"
            >
              <Minimize2 className="size-3.5" aria-hidden="true" />
              Thu nhỏ
            </button>
          </div>
        </div>
      )}

      {/* Video / Placeholder Viewport */}
      <div
        ref={viewportRef}
        role="application"
        aria-label={label}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onDoubleClick={handleDoubleClick}
        className={`relative size-full flex items-center justify-center overflow-hidden touch-none ${cursorClass}`}
      >
        {hasLiveVideo ? (
          <div
            data-testid="screen-zoom-transform"
            style={{
              transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
              transformOrigin: "center center",
            }}
            className={`size-full flex items-center justify-center will-change-transform ${
              isDragging ? "" : "transition-transform duration-150 ease-out"
            }`}
          >
            <MediaStreamVideo
              stream={stream}
              muted
              className="size-full object-contain bg-black pointer-events-none select-none"
            />
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2 px-3 text-center text-white/80">
            <MonitorUp className="size-8 text-primary" aria-hidden="true" />
            <span className="text-xs">
              {isPeerFailed
                ? "Không thể kết nối trực tiếp (NAT/Firewall)"
                : pcState === "connected"
                  ? "Đang nhận màn hình chia sẻ..."
                  : "Đang kết nối..."}
            </span>
            {isPeerFailed && (
              <>
                {!hasTurn && (
                  <span className="text-[10px] text-white/60">
                    Chưa cấu hình máy chủ TURN
                  </span>
                )}
                {onRetryPeer && (
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    className="h-7 px-3 text-xs mt-0.5"
                    onClick={onRetryPeer}
                  >
                    Thử lại
                  </Button>
                )}
              </>
            )}
          </div>
        )}
      </div>

      {/* Bottom-left Presenter Label (Non-fullscreen) */}
      {!isFullscreen && (
        <div className="absolute bottom-2.5 left-2.5 z-10 max-w-[60%] rounded-md bg-black/70 px-2.5 py-1 text-xs font-medium text-white flex items-center gap-1.5 pointer-events-none">
          <MonitorUp
            className="size-3.5 text-primary shrink-0"
            aria-hidden="true"
          />
          <span className="truncate">{label}</span>
        </div>
      )}

      {/* Bottom-right Floating Google Meet-style Controls */}
      <div
        role="toolbar"
        aria-label="Điều khiển màn hình chia sẻ"
        onPointerDown={stopProp}
        onDoubleClick={stopProp}
        className={`absolute ${
          isFullscreen ? "bottom-5 right-5" : "bottom-2.5 right-2.5"
        } z-20 flex items-center gap-0.5 rounded-full bg-black/75 backdrop-blur-md border border-white/15 px-1.5 py-1 text-white shadow-lg`}
      >
        {showZoomToolbar && (
          <>
            <button
              type="button"
              data-testid="screen-zoom-out"
              aria-label="Thu nhỏ màn hình chia sẻ"
              title="Thu nhỏ (-)"
              disabled={zoom <= MIN_ZOOM}
              onClick={stepZoomOut}
              className="inline-flex size-7 items-center justify-center rounded-full hover:bg-white/15 disabled:opacity-40 disabled:hover:bg-transparent transition-colors cursor-pointer disabled:cursor-not-allowed"
            >
              <ZoomOut className="size-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              data-testid="screen-zoom-level"
              aria-label="Đặt lại mức thu phóng"
              title="Nhấn để đặt lại 100%"
              onClick={resetView}
              className="inline-flex h-7 min-w-[3rem] items-center justify-center rounded-full px-1.5 text-[11px] font-medium tabular-nums hover:bg-white/15 transition-colors cursor-pointer"
            >
              {zoomPercent}%
            </button>
            <button
              type="button"
              data-testid="screen-zoom-in"
              aria-label="Phóng to màn hình chia sẻ"
              title="Phóng to (+)"
              disabled={zoom >= MAX_ZOOM}
              onClick={stepZoomIn}
              className="inline-flex size-7 items-center justify-center rounded-full hover:bg-white/15 disabled:opacity-40 disabled:hover:bg-transparent transition-colors cursor-pointer disabled:cursor-not-allowed"
            >
              <ZoomIn className="size-3.5" aria-hidden="true" />
            </button>
            {zoom > MIN_ZOOM && (
              <button
                type="button"
                data-testid="screen-zoom-reset"
                aria-label="Đặt lại kích thước màn hình chia sẻ"
                title="Đặt lại vị trí & kích thước (0)"
                onClick={resetView}
                className="inline-flex size-7 items-center justify-center rounded-full hover:bg-white/15 transition-colors cursor-pointer"
              >
                <RotateCcw className="size-3.5" aria-hidden="true" />
              </button>
            )}
            <span aria-hidden="true" className="mx-0.5 h-4 w-px bg-white/20" />
          </>
        )}

        {!isFullscreen && (
          <button
            type="button"
            data-testid="screen-pin-toggle"
            aria-label={
              isPinned ? "Bỏ ghim màn hình chia sẻ" : "Ghim màn hình chia sẻ"
            }
            title={isPinned ? "Bỏ ghim" : "Ghim lên chính"}
            onClick={onTogglePin}
            className={`inline-flex size-7 items-center justify-center rounded-full hover:bg-white/15 transition-colors cursor-pointer ${
              isPinned ? "text-primary" : "text-white"
            }`}
          >
            {isPinned ? (
              <PinOff className="size-3.5" aria-hidden="true" />
            ) : (
              <Pin className="size-3.5" aria-hidden="true" />
            )}
          </button>
        )}

        <button
          type="button"
          data-testid="screen-fullscreen-toggle"
          aria-label={isFullscreen ? "Thoát toàn màn hình" : "Toàn màn hình"}
          title={isFullscreen ? "Thoát toàn màn hình (Esc)" : "Toàn màn hình"}
          onClick={onToggleFullscreen}
          className="inline-flex size-7 items-center justify-center rounded-full hover:bg-white/15 transition-colors cursor-pointer"
        >
          {isFullscreen ? (
            <Minimize2 className="size-3.5" aria-hidden="true" />
          ) : (
            <Maximize2 className="size-3.5" aria-hidden="true" />
          )}
        </button>
      </div>
    </div>
  )
}
