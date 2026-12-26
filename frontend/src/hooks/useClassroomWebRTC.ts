import { useCallback, useEffect, useRef, useState } from "react"
import {
  type ClassroomAttentionNoticeItem,
  type ClassroomChatMessageItem,
  type ClassroomParticipantItem,
  ClassroomService,
  type ClassroomSignalPayloadItem,
  type ClassroomSignalType,
} from "@/services/classroomService"
import { enqueueKeyedAsyncOp, safeCloseWebSocket } from "@/utils"

export type SignalingStatus =
  | "disconnected"
  | "connecting"
  | "connected"
  | "error"

export type SignalingTransport = "websocket" | "http_polling"

interface OutgoingSignalMessage {
  type: ClassroomSignalType | "ping" | "sync_peers"
  target_user_id?: string
  payload?: unknown
}

interface IncomingSignalingEvent {
  event?: string
  user_id?: string
  peer_user_ids?: string[]
  from_user_id?: string
  payload?: unknown
  participant?: ClassroomParticipantItem
  message?: ClassroomChatMessageItem
  notice?: ClassroomAttentionNoticeItem
}

interface UseClassroomWebRTCOptions {
  sessionId: string
  selfUserId: string
  enabled: boolean
  iceServers: RTCIceServer[]
  preferredSignalingTransport?: SignalingTransport
  onParticipantUpdate?: (participant: ClassroomParticipantItem) => void
  onChatMessage?: (message: ClassroomChatMessageItem) => void
  onSessionStateChange?: (event: string) => void
  onAttentionNotice?: (notice: ClassroomAttentionNoticeItem) => void
}

function formatMediaError(
  err: unknown,
  fallback: string,
  deviceLabel = "Micro/Camera",
): string {
  if (err && typeof err === "object" && "name" in err) {
    const name = String((err as { name: string }).name)
    if (name === "NotAllowedError" || name === "PermissionDeniedError") {
      return `Trình duyệt từ chối quyền truy cập ${deviceLabel}.`
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError") {
      return `Không tìm thấy thiết bị ${deviceLabel} trên máy tính này.`
    }
    if (name === "NotReadableError" || name === "TrackStartError") {
      if (deviceLabel === "Camera") {
        return "Camera đang được sử dụng bởi ứng dụng hoặc tab/trình duyệt khác. Vui lòng tắt camera ở tab/ứng dụng khác rồi thử lại."
      }
      return `${deviceLabel} đang được sử dụng bởi ứng dụng hoặc tab/trình duyệt khác.`
    }
    if (name === "AbortError") {
      return "Người dùng đã hủy chọn chia sẻ màn hình."
    }
  }
  return fallback
}

function extractSdpOriginSessionId(sdp?: string): string | null {
  if (!sdp) return null
  const match = sdp.match(/^o=\S+\s+(\S+)/m)
  return match?.[1] ?? null
}

function extractSdpFingerprint(sdp?: string): string | null {
  if (!sdp) return null
  const match = sdp.match(/^a=fingerprint:(.+)$/m)
  return match?.[1]?.trim() ?? null
}

function isNewRemotePeerSession(
  pc: RTCPeerConnection,
  incomingSdp?: string,
): boolean {
  const existingSdp = pc.remoteDescription?.sdp
  if (!existingSdp || !incomingSdp) return false

  const prevSessionId = extractSdpOriginSessionId(existingSdp)
  const nextSessionId = extractSdpOriginSessionId(incomingSdp)
  if (prevSessionId && nextSessionId && prevSessionId !== nextSessionId) {
    return true
  }

  const prevFp = extractSdpFingerprint(existingSdp)
  const nextFp = extractSdpFingerprint(incomingSdp)
  if (prevFp && nextFp && prevFp !== nextFp) {
    return true
  }

  return false
}

const MAX_ICE_RESTART_ATTEMPTS = 2
const WS_RECONNECT_DELAYS_MS = [1000, 2000, 4000, 8000]
const WS_INITIAL_HANDSHAKE_TIMEOUT_MS = 5000
const WS_MAX_INITIAL_FAILURES_BEFORE_HTTP_FALLBACK = 2
const HTTP_ICE_FLUSH_DELAY_MS = 100
const HTTP_ICE_MAX_BATCH = 20
const HTTP_POLL_FAST_MS = 500
const HTTP_POLL_STEADY_MS = 1800
const HTTP_HEARTBEAT_INTERVAL_MS = 20000

/**
 * Native Browser WebRTC P2P Mesh + dual-transport Signaling hook (WebSocket with
 * automatic HTTP DB-relay fallback for multi-instance serverless environments).
 * Uses a 3-transceiver Unified Plan layout per peer:
 *   - audio (microphone)
 *   - video slot 0 (camera)
 *   - video slot 1 (screen share)
 * Never simulates fake media streams; acquires real tracks from navigator.mediaDevices.
 */
export function useClassroomWebRTC({
  sessionId,
  selfUserId,
  enabled,
  iceServers,
  preferredSignalingTransport = "websocket",
  onParticipantUpdate,
  onChatMessage,
  onSessionStateChange,
  onAttentionNotice,
}: UseClassroomWebRTCOptions) {
  const [signalingStatus, setSignalingStatus] =
    useState<SignalingStatus>("disconnected")
  const [activeSignalingTransport, setActiveSignalingTransport] =
    useState<SignalingTransport>(preferredSignalingTransport)
  const [localMediaStream, setLocalMediaStream] = useState<MediaStream | null>(
    null,
  )
  const [screenStream, setScreenStream] = useState<MediaStream | null>(null)
  const [remoteStreams, setRemoteStreams] = useState<
    Record<string, MediaStream>
  >({})
  const [remoteScreenStreams, setRemoteScreenStreams] = useState<
    Record<string, MediaStream>
  >({})
  const [peerConnectionStates, setPeerConnectionStates] = useState<
    Record<string, RTCPeerConnectionState>
  >({})
  const [failedPeers, setFailedPeers] = useState<Record<string, boolean>>({})
  const [micEnabled, setMicEnabled] = useState(false)
  const [cameraEnabled, setCameraEnabled] = useState(false)
  const [screenSharing, setScreenSharing] = useState(false)
  const [mediaError, setMediaError] = useState<string | null>(null)

  const wsRef = useRef<WebSocket | null>(null)
  const sendSignalRef = useRef<(msg: OutgoingSignalMessage) => void>(() => {})
  const syncHttpPeersRef = useRef<(() => void) | null>(null)
  const pcsRef = useRef<Map<string, RTCPeerConnection>>(new Map())
  const pcStatesMapRef = useRef<Map<string, RTCPeerConnectionState>>(new Map())
  const failedPeersRef = useRef<Set<string>>(new Set())
  const pendingIceRef = useRef<Map<string, RTCIceCandidateInit[]>>(new Map())
  const peerQueuesRef = useRef<Map<string, Promise<void>>>(new Map())
  const iceRestartCountRef = useRef<Map<string, number>>(new Map())
  const pcCreatedAtRef = useRef<Map<string, number>>(new Map())
  const remoteStreamsMapRef = useRef<Map<string, MediaStream>>(new Map())
  const remoteScreenStreamsMapRef = useRef<Map<string, MediaStream>>(new Map())
  const localStreamRef = useRef<MediaStream | null>(null)
  const screenStreamRef = useRef<MediaStream | null>(null)
  const micEnabledRef = useRef(false)
  const cameraEnabledRef = useRef(false)
  const screenSharingRef = useRef(false)
  const micToggleInFlightRef = useRef(false)
  const cameraToggleInFlightRef = useRef(false)
  const isMountedRef = useRef(true)
  micEnabledRef.current = micEnabled
  cameraEnabledRef.current = cameraEnabled
  screenSharingRef.current = screenSharing

  const iceServersKey = JSON.stringify(iceServers ?? [])
  const iceServersRef = useRef<RTCIceServer[]>(iceServers)
  const iceServersKeyRef = useRef<string>(iceServersKey)
  if (iceServersKeyRef.current !== iceServersKey) {
    iceServersKeyRef.current = iceServersKey
    iceServersRef.current = iceServers
  }
  const callbacksRef = useRef({
    onParticipantUpdate,
    onChatMessage,
    onSessionStateChange,
    onAttentionNotice,
  })
  callbacksRef.current = {
    onParticipantUpdate,
    onChatMessage,
    onSessionStateChange,
    onAttentionNotice,
  }

  const enqueuePeerOp = useCallback(
    (peerId: string, op: () => Promise<void>): Promise<void> => {
      return enqueueKeyedAsyncOp(peerQueuesRef.current, peerId, op)
    },
    [],
  )

  const syncRemoteStream = useCallback(
    (peerId: string, stream: MediaStream) => {
      remoteStreamsMapRef.current.set(peerId, stream)
      setRemoteStreams((prev) => ({
        ...prev,
        [peerId]: new MediaStream(stream.getTracks()),
      }))
    },
    [],
  )

  const syncRemoteScreenStream = useCallback(
    (peerId: string, stream: MediaStream) => {
      remoteScreenStreamsMapRef.current.set(peerId, stream)
      setRemoteScreenStreams((prev) => ({
        ...prev,
        [peerId]: new MediaStream(stream.getTracks()),
      }))
    },
    [],
  )

  const removePeer = useCallback((peerId: string) => {
    const pc = pcsRef.current.get(peerId)
    if (pc) {
      pc.onicecandidate = null
      pc.ontrack = null
      pc.onconnectionstatechange = null
      pc.oniceconnectionstatechange = null
      pc.close()
      pcsRef.current.delete(peerId)
    }
    pendingIceRef.current.delete(peerId)
    iceRestartCountRef.current.delete(peerId)
    pcCreatedAtRef.current.delete(peerId)
    pcStatesMapRef.current.delete(peerId)
    remoteStreamsMapRef.current.delete(peerId)
    remoteScreenStreamsMapRef.current.delete(peerId)
    setRemoteStreams((prev) => {
      if (!(peerId in prev)) return prev
      const next = { ...prev }
      delete next[peerId]
      return next
    })
    setRemoteScreenStreams((prev) => {
      if (!(peerId in prev)) return prev
      const next = { ...prev }
      delete next[peerId]
      return next
    })
    setPeerConnectionStates((prev) => {
      if (!(peerId in prev)) return prev
      const next = { ...prev }
      delete next[peerId]
      return next
    })
    setFailedPeers((prev) => {
      if (!(peerId in prev)) return prev
      const next = { ...prev }
      delete next[peerId]
      return next
    })
    failedPeersRef.current.delete(peerId)
  }, [])

  const findAudioTransceiver = useCallback(
    (pc: RTCPeerConnection): RTCRtpTransceiver | null => {
      const transceivers = (pc.getTransceivers?.() ?? []).filter(
        (t) => t.direction !== "stopped" && t.currentDirection !== "stopped",
      )
      const matchesAudio = (t: RTCRtpTransceiver) =>
        t.receiver?.track?.kind === "audio" || t.sender?.track?.kind === "audio"

      const negotiated = transceivers.find(
        (t) => t.mid !== null && matchesAudio(t),
      )
      if (negotiated) return negotiated
      return transceivers.find(matchesAudio) ?? null
    },
    [],
  )

  const getVideoTransceivers = useCallback(
    (pc: RTCPeerConnection): RTCRtpTransceiver[] => {
      const raw = (pc.getTransceivers?.() ?? []).filter(
        (t) =>
          t.direction !== "stopped" &&
          t.currentDirection !== "stopped" &&
          (t.receiver?.track?.kind === "video" ||
            t.sender?.track?.kind === "video"),
      )
      return raw
        .map((t, index) => ({ t, index }))
        .sort((a, b) => {
          const aHasMid = a.t.mid !== null && a.t.mid !== undefined
          const bHasMid = b.t.mid !== null && b.t.mid !== undefined
          if (aHasMid && bHasMid) {
            const aNum = Number(a.t.mid)
            const bNum = Number(b.t.mid)
            if (!Number.isNaN(aNum) && !Number.isNaN(bNum)) {
              return aNum - bNum
            }
            return String(a.t.mid).localeCompare(String(b.t.mid))
          }
          if (aHasMid !== bHasMid) return aHasMid ? -1 : 1
          return a.index - b.index
        })
        .map((entry) => entry.t)
    },
    [],
  )

  const syncLocalTracksToPeer = useCallback(
    async (
      pc: RTCPeerConnection,
      ensureTransceivers = false,
    ): Promise<boolean> => {
      const camOrMicStream = localStreamRef.current
      const activeScreen = screenStreamRef.current
      const activeAudioTrack =
        camOrMicStream?.getAudioTracks().find((t) => t.readyState === "live") ??
        null
      const activeCameraTrack =
        camOrMicStream?.getVideoTracks().find((t) => t.readyState === "live") ??
        null
      const activeScreenTrack =
        activeScreen?.getVideoTracks().find((t) => t.readyState === "live") ??
        null

      let needsRenegotiation = false

      const syncTransceiver = async (
        transceiver: RTCRtpTransceiver,
        desiredTrack: MediaStreamTrack | null,
      ) => {
        if (transceiver.direction !== "sendrecv") {
          try {
            transceiver.direction = "sendrecv"
            needsRenegotiation = true
          } catch {
            // Some browsers restrict direction changes outside stable state
          }
        }
        if (transceiver.sender.track !== desiredTrack) {
          await transceiver.sender
            .replaceTrack(desiredTrack)
            .catch(() => undefined)
        }
        if (
          desiredTrack &&
          transceiver.currentDirection &&
          transceiver.currentDirection !== "sendrecv" &&
          transceiver.currentDirection !== "sendonly"
        ) {
          needsRenegotiation = true
        }
      }

      const addSlot = (
        kind: "audio" | "video",
        desiredTrack: MediaStreamTrack | null,
        targetStream: MediaStream | null,
      ) => {
        if (typeof pc.addTransceiver === "function") {
          if (desiredTrack && targetStream) {
            pc.addTransceiver(desiredTrack, {
              direction: "sendrecv",
              streams: [targetStream],
            })
          } else {
            pc.addTransceiver(kind, { direction: "sendrecv" })
          }
          needsRenegotiation = true
          return
        }
        if (desiredTrack && targetStream) {
          pc.addTrack(desiredTrack, targetStream)
          needsRenegotiation = true
        }
      }

      // Slot 0: Audio
      const audioTransceiver = findAudioTransceiver(pc)
      if (audioTransceiver) {
        await syncTransceiver(audioTransceiver, activeAudioTrack)
      } else if (ensureTransceivers || activeAudioTrack) {
        addSlot("audio", activeAudioTrack, camOrMicStream)
      }

      // Video slot 0: Camera, Video slot 1: Screen Share
      const videoTransceivers = getVideoTransceivers(pc)
      const cameraTransceiver = videoTransceivers[0] ?? null
      const screenTransceiver = videoTransceivers[1] ?? null

      if (cameraTransceiver) {
        await syncTransceiver(cameraTransceiver, activeCameraTrack)
      } else if (ensureTransceivers || activeCameraTrack || activeScreenTrack) {
        addSlot("video", activeCameraTrack, camOrMicStream)
      }

      if (screenTransceiver) {
        await syncTransceiver(screenTransceiver, activeScreenTrack)
      } else if (ensureTransceivers || activeScreenTrack) {
        addSlot("video", activeScreenTrack, activeScreen)
      }

      return needsRenegotiation
    },
    [findAudioTransceiver, getVideoTransceivers],
  )

  const syncAllPeersTracks = useCallback(async (): Promise<string[]> => {
    const peersNeedingRenegotiation: string[] = []
    for (const [peerId, pc] of pcsRef.current.entries()) {
      const needsReneg = await syncLocalTracksToPeer(pc, false)
      if (needsReneg) {
        peersNeedingRenegotiation.push(peerId)
      }
    }
    return peersNeedingRenegotiation
  }, [syncLocalTracksToPeer])

  const initiateOfferRef = useRef<
    (peerUserId: string, options?: { iceRestart?: boolean }) => Promise<void>
  >(async () => undefined)

  const getOrCreatePeerConnection = useCallback(
    (peerUserId: string) => {
      const existing = pcsRef.current.get(peerUserId)
      if (existing) return existing

      const pc = new RTCPeerConnection({ iceServers: iceServersRef.current })
      pcsRef.current.set(peerUserId, pc)
      pcCreatedAtRef.current.set(peerUserId, Date.now())

      pc.onicecandidate = (evt) => {
        if (pcsRef.current.get(peerUserId) !== pc) return
        if (evt.candidate) {
          sendSignalRef.current({
            type: "webrtc_ice_candidate",
            target_user_id: peerUserId,
            payload: evt.candidate.toJSON(),
          })
        }
      }

      pc.ontrack = (evt) => {
        const incomingTrack = evt.track
        if (incomingTrack.kind === "audio") {
          const aggregated =
            remoteStreamsMapRef.current.get(peerUserId) ?? new MediaStream()
          for (const existingTrack of aggregated.getTracks()) {
            if (
              existingTrack.id !== incomingTrack.id &&
              existingTrack.kind === "audio"
            ) {
              aggregated.removeTrack(existingTrack)
            }
          }
          if (!aggregated.getTracks().some((t) => t.id === incomingTrack.id)) {
            aggregated.addTrack(incomingTrack)
          }
          const republish = () => {
            syncRemoteStream(peerUserId, aggregated)
          }
          incomingTrack.onunmute = republish
          incomingTrack.onmute = republish
          incomingTrack.onended = republish
          syncRemoteStream(peerUserId, aggregated)
          return
        }

        const videoTransceivers = getVideoTransceivers(pc)
        const slotIndex = videoTransceivers.findIndex(
          (t) =>
            t === evt.transceiver || t.receiver?.track?.id === incomingTrack.id,
        )

        if (slotIndex === 1) {
          const screenAgg =
            remoteScreenStreamsMapRef.current.get(peerUserId) ??
            new MediaStream()
          for (const existingTrack of screenAgg.getTracks()) {
            if (
              existingTrack.id !== incomingTrack.id &&
              existingTrack.kind === "video"
            ) {
              screenAgg.removeTrack(existingTrack)
            }
          }
          if (!screenAgg.getTracks().some((t) => t.id === incomingTrack.id)) {
            screenAgg.addTrack(incomingTrack)
          }
          const republishScreen = () => {
            syncRemoteScreenStream(peerUserId, screenAgg)
          }
          incomingTrack.onunmute = republishScreen
          incomingTrack.onmute = republishScreen
          incomingTrack.onended = republishScreen
          syncRemoteScreenStream(peerUserId, screenAgg)
          return
        }

        const camAgg =
          remoteStreamsMapRef.current.get(peerUserId) ?? new MediaStream()
        for (const existingTrack of camAgg.getTracks()) {
          if (
            existingTrack.id !== incomingTrack.id &&
            existingTrack.kind === "video"
          ) {
            camAgg.removeTrack(existingTrack)
          }
        }
        if (!camAgg.getTracks().some((t) => t.id === incomingTrack.id)) {
          camAgg.addTrack(incomingTrack)
        }
        const republishCam = () => {
          syncRemoteStream(peerUserId, camAgg)
        }
        incomingTrack.onunmute = republishCam
        incomingTrack.onmute = republishCam
        incomingTrack.onended = republishCam
        syncRemoteStream(peerUserId, camAgg)
      }

      const handleStateChange = () => {
        if (pcsRef.current.get(peerUserId) !== pc) return
        pcStatesMapRef.current.set(peerUserId, pc.connectionState)
        setPeerConnectionStates((prev) => ({
          ...prev,
          [peerUserId]: pc.connectionState,
        }))

        if (
          pc.connectionState === "connected" ||
          pc.iceConnectionState === "connected" ||
          pc.iceConnectionState === "completed"
        ) {
          iceRestartCountRef.current.set(peerUserId, 0)
          failedPeersRef.current.delete(peerUserId)
          setFailedPeers((prev) => {
            if (!(peerUserId in prev)) return prev
            const next = { ...prev }
            delete next[peerUserId]
            return next
          })
          return
        }

        if (
          pc.connectionState === "failed" ||
          pc.iceConnectionState === "failed"
        ) {
          const attempts = iceRestartCountRef.current.get(peerUserId) ?? 0
          if (selfUserId < peerUserId && attempts < MAX_ICE_RESTART_ATTEMPTS) {
            iceRestartCountRef.current.set(peerUserId, attempts + 1)
            void initiateOfferRef.current(peerUserId, { iceRestart: true })
            return
          }
          if (pc.connectionState === "failed") {
            failedPeersRef.current.add(peerUserId)
            setFailedPeers((prev) => ({ ...prev, [peerUserId]: true }))
          }
          return
        }

        if (pc.connectionState === "closed") {
          removePeer(peerUserId)
        }
      }

      pc.onconnectionstatechange = handleStateChange
      pc.oniceconnectionstatechange = handleStateChange

      return pc
    },
    [
      getVideoTransceivers,
      removePeer,
      selfUserId,
      syncRemoteScreenStream,
      syncRemoteStream,
    ],
  )

  const createAndSendOfferUnqueued = useCallback(
    async (peerUserId: string, options?: { iceRestart?: boolean }) => {
      const pc = getOrCreatePeerConnection(peerUserId)
      await syncLocalTracksToPeer(pc, true)
      if (!options?.iceRestart && pc.signalingState !== "stable") {
        return
      }
      const offer = await pc.createOffer(
        options?.iceRestart ? { iceRestart: true } : undefined,
      )
      await pc.setLocalDescription(offer)
      sendSignalRef.current({
        type: "webrtc_offer",
        target_user_id: peerUserId,
        payload: offer,
      })
    },
    [getOrCreatePeerConnection, syncLocalTracksToPeer],
  )

  const initiateOffer = useCallback(
    async (peerUserId: string, options?: { iceRestart?: boolean }) => {
      await enqueuePeerOp(peerUserId, () =>
        createAndSendOfferUnqueued(peerUserId, options),
      )
    },
    [createAndSendOfferUnqueued, enqueuePeerOp],
  )
  initiateOfferRef.current = initiateOffer

  const renegotiatePeers = useCallback(
    async (peerIds: string[]) => {
      for (const peerId of peerIds) {
        await enqueuePeerOp(peerId, async () => {
          const pc = pcsRef.current.get(peerId)
          if (pc?.signalingState !== "stable") return
          const offer = await pc.createOffer()
          await pc.setLocalDescription(offer)
          sendSignalRef.current({
            type: "webrtc_offer",
            target_user_id: peerId,
            payload: offer,
          })
        })
      }
    },
    [enqueuePeerOp],
  )

  const retryPeerConnection = useCallback(
    (peerUserId: string) => {
      failedPeersRef.current.delete(peerUserId)
      setFailedPeers((prev) => {
        if (!(peerUserId in prev)) return prev
        const next = { ...prev }
        delete next[peerUserId]
        return next
      })
      iceRestartCountRef.current.set(peerUserId, 0)
      void enqueuePeerOp(peerUserId, async () => {
        removePeer(peerUserId)
        if (selfUserId < peerUserId) {
          await createAndSendOfferUnqueued(peerUserId)
        } else {
          sendSignalRef.current({
            type: "webrtc_request_offer",
            target_user_id: peerUserId,
          })
        }
      })
    },
    [createAndSendOfferUnqueued, enqueuePeerOp, removePeer, selfUserId],
  )

  const syncPeers = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "sync_peers" }))
      return
    }
    if (syncHttpPeersRef.current) {
      syncHttpPeersRef.current()
    }
  }, [])

  // Dual-transport signaling lifecycle: WebSocket primary, HTTP DB-relay fallback
  useEffect(() => {
    if (!enabled || !sessionId || !selfUserId) {
      setSignalingStatus("disconnected")
      setActiveSignalingTransport(preferredSignalingTransport)
      return
    }

    let disposed = false
    let activeWs: WebSocket | null = null
    let pingTimer: ReturnType<typeof setInterval> | null = null
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null
    let wsHandshakeTimer: ReturnType<typeof setTimeout> | null = null
    let httpPollTimer: ReturnType<typeof setTimeout> | null = null
    let httpHeartbeatTimer: ReturnType<typeof setInterval> | null = null
    let httpIceFlushTimer: ReturnType<typeof setTimeout> | null = null
    let usingHttpFallback = false
    let everOpenedWs = false
    let initialWsFailures = 0
    let reconnectAttempt = 0
    let httpCursorId: number | undefined
    let httpKnownPeers: string[] = []
    let httpPollCount = 0
    const httpIceQueue: ClassroomSignalPayloadItem[] = []
    let httpSendInFlight: Promise<void> = Promise.resolve()

    const clearPingTimer = () => {
      if (pingTimer) {
        clearInterval(pingTimer)
        pingTimer = null
      }
    }

    const clearWsHandshakeTimer = () => {
      if (wsHandshakeTimer) {
        clearTimeout(wsHandshakeTimer)
        wsHandshakeTimer = null
      }
    }

    const clearHttpTimers = () => {
      if (httpPollTimer) {
        clearTimeout(httpPollTimer)
        httpPollTimer = null
      }
      if (httpHeartbeatTimer) {
        clearInterval(httpHeartbeatTimer)
        httpHeartbeatTimer = null
      }
      if (httpIceFlushTimer) {
        clearTimeout(httpIceFlushTimer)
        httpIceFlushTimer = null
      }
      syncHttpPeersRef.current = null
    }

    const queueHttpSendBatch = (items: ClassroomSignalPayloadItem[]) => {
      if (disposed || items.length === 0) return
      httpSendInFlight = httpSendInFlight
        .then(async () => {
          if (disposed) return
          const res = await ClassroomService.sendSignals(sessionId, items)
          if (Array.isArray(res.peer_user_ids)) {
            httpKnownPeers = res.peer_user_ids
          }
        })
        .catch(() => undefined)
    }

    const flushHttpIceQueue = (
      extraItem?: ClassroomSignalPayloadItem,
    ): void => {
      if (httpIceFlushTimer) {
        clearTimeout(httpIceFlushTimer)
        httpIceFlushTimer = null
      }
      const batch = httpIceQueue.splice(0, httpIceQueue.length)
      if (extraItem) {
        batch.push(extraItem)
      }
      if (batch.length > 0) {
        queueHttpSendBatch(batch)
      }
    }

    const sendHttpSignal = (msg: OutgoingSignalMessage) => {
      if (msg.type === "ping" || msg.type === "sync_peers") return
      const item: ClassroomSignalPayloadItem = {
        signal_type: msg.type,
        target_user_id: msg.target_user_id ?? null,
        payload: msg.payload,
      }
      if (msg.type === "webrtc_ice_candidate") {
        httpIceQueue.push(item)
        if (httpIceQueue.length >= HTTP_ICE_MAX_BATCH) {
          flushHttpIceQueue()
        } else if (!httpIceFlushTimer) {
          httpIceFlushTimer = setTimeout(() => {
            flushHttpIceQueue()
          }, HTTP_ICE_FLUSH_DELAY_MS)
        }
        return
      }
      flushHttpIceQueue(item)
    }

    sendSignalRef.current = (msg: OutgoingSignalMessage) => {
      if (usingHttpFallback) {
        sendHttpSignal(msg)
        return
      }
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify(msg))
      }
    }

    const handleSignalingEvent = async (data: IncomingSignalingEvent) => {
      if (disposed) return
      try {
        const evtType = data.event
        if (!evtType) return

        if (
          (evtType === "connected" || evtType === "peers_synced") &&
          Array.isArray(data.peer_user_ids)
        ) {
          for (const peerId of data.peer_user_ids) {
            if (peerId === selfUserId) continue
            if (
              evtType === "peers_synced" &&
              failedPeersRef.current.has(peerId)
            ) {
              continue
            }
            const existingPc = pcsRef.current.get(peerId)
            const isMissingOrDead =
              !existingPc ||
              existingPc.connectionState === "failed" ||
              existingPc.connectionState === "closed"
            if (!isMissingOrDead) continue

            if (selfUserId < peerId) {
              void enqueuePeerOp(peerId, async () => {
                const current = pcsRef.current.get(peerId)
                if (
                  current &&
                  current.connectionState !== "failed" &&
                  current.connectionState !== "closed"
                ) {
                  return
                }
                if (current) {
                  removePeer(peerId)
                }
                await createAndSendOfferUnqueued(peerId)
              })
            } else if (evtType === "peers_synced") {
              sendSignalRef.current({
                type: "webrtc_request_offer",
                target_user_id: peerId,
              })
            }
          }
          return
        }

        if (evtType === "peer_online") {
          const peerId = data.user_id ?? data.from_user_id
          if (peerId && peerId !== selfUserId) {
            failedPeersRef.current.delete(peerId)
            setFailedPeers((prev) => {
              if (!(peerId in prev)) return prev
              const next = { ...prev }
              delete next[peerId]
              return next
            })
            await enqueuePeerOp(peerId, async () => {
              if (selfUserId < peerId) {
                removePeer(peerId)
                await createAndSendOfferUnqueued(peerId)
              } else {
                const existingPc = pcsRef.current.get(peerId)
                if (
                  existingPc &&
                  (existingPc.connectionState === "failed" ||
                    existingPc.connectionState === "disconnected" ||
                    existingPc.connectionState === "closed")
                ) {
                  removePeer(peerId)
                }
              }
            })
          }
          return
        }

        if (evtType === "peer_offline") {
          const peerId = data.user_id ?? data.from_user_id
          if (peerId) {
            await enqueuePeerOp(peerId, async () => {
              removePeer(peerId)
            })
          }
          return
        }

        if (evtType === "webrtc_request_offer" && data.from_user_id) {
          const fromUserId = data.from_user_id
          await enqueuePeerOp(fromUserId, async () => {
            const existingPc = pcsRef.current.get(fromUserId)
            const ageMs =
              Date.now() - (pcCreatedAtRef.current.get(fromUserId) ?? 0)
            if (
              existingPc &&
              (existingPc.connectionState === "new" ||
                existingPc.connectionState === "connecting") &&
              ageMs < 4000
            ) {
              return
            }
            removePeer(fromUserId)
            await createAndSendOfferUnqueued(fromUserId)
          })
          return
        }

        if (evtType === "webrtc_offer" && data.from_user_id && data.payload) {
          const fromUserId = data.from_user_id
          const offerPayload = data.payload as RTCSessionDescriptionInit
          await enqueuePeerOp(fromUserId, async () => {
            const existingPc = pcsRef.current.get(fromUserId)
            if (
              existingPc &&
              isNewRemotePeerSession(existingPc, offerPayload.sdp)
            ) {
              removePeer(fromUserId)
            }
            const pc = getOrCreatePeerConnection(fromUserId)
            const isPolite = selfUserId > fromUserId
            if (pc.signalingState !== "stable") {
              if (!isPolite) {
                return
              }
              await pc
                .setLocalDescription({ type: "rollback" })
                .catch(() => undefined)
            }
            await pc.setRemoteDescription(
              new RTCSessionDescription(offerPayload),
            )
            await syncLocalTracksToPeer(pc, false)
            const queued = pendingIceRef.current.get(fromUserId) || []
            pendingIceRef.current.delete(fromUserId)
            for (const cand of queued) {
              await pc
                .addIceCandidate(new RTCIceCandidate(cand))
                .catch(() => undefined)
            }

            const answer = await pc.createAnswer()
            await pc.setLocalDescription(answer)
            sendSignalRef.current({
              type: "webrtc_answer",
              target_user_id: fromUserId,
              payload: answer,
            })
          })
          return
        }

        if (evtType === "webrtc_answer" && data.from_user_id && data.payload) {
          const fromUserId = data.from_user_id
          const answerPayload = data.payload as RTCSessionDescriptionInit
          await enqueuePeerOp(fromUserId, async () => {
            const pc = pcsRef.current.get(fromUserId)
            if (pc?.signalingState !== "have-local-offer") return
            await pc.setRemoteDescription(
              new RTCSessionDescription(answerPayload),
            )
            const queued = pendingIceRef.current.get(fromUserId) || []
            pendingIceRef.current.delete(fromUserId)
            for (const cand of queued) {
              await pc
                .addIceCandidate(new RTCIceCandidate(cand))
                .catch(() => undefined)
            }
          })
          return
        }

        if (
          evtType === "webrtc_ice_candidate" &&
          data.from_user_id &&
          data.payload
        ) {
          const fromUserId = data.from_user_id
          const cand = data.payload as RTCIceCandidateInit
          await enqueuePeerOp(fromUserId, async () => {
            const pc = pcsRef.current.get(fromUserId)
            if (pc?.remoteDescription) {
              await pc
                .addIceCandidate(new RTCIceCandidate(cand))
                .catch(() => undefined)
            } else {
              const list = pendingIceRef.current.get(fromUserId) || []
              list.push(cand)
              pendingIceRef.current.set(fromUserId, list)
            }
          })
          return
        }

        if (
          (evtType === "participant_joined" ||
            evtType === "participant_left" ||
            evtType === "participant_media_updated") &&
          data.participant
        ) {
          callbacksRef.current.onParticipantUpdate?.(data.participant)
          return
        }

        if (evtType === "chat_message" && data.message) {
          callbacksRef.current.onChatMessage?.(data.message)
          return
        }

        if (evtType === "classroom_attention_notice" && data.notice) {
          callbacksRef.current.onAttentionNotice?.(data.notice)
          return
        }

        if (
          evtType === "session_started" ||
          evtType === "session_ended" ||
          evtType === "session_cancelled"
        ) {
          callbacksRef.current.onSessionStateChange?.(evtType)
        }
      } catch {
        // Ignore malformed packets silently
      }
    }

    const computeHttpPollDelay = (): number => {
      const hasPendingPeer = httpKnownPeers.some((peerId) => {
        if (peerId === selfUserId) return false
        const state = pcStatesMapRef.current.get(peerId)
        return state !== "connected"
      })
      if (hasPendingPeer) return HTTP_POLL_FAST_MS
      for (const state of pcStatesMapRef.current.values()) {
        if (state === "new" || state === "connecting") {
          return HTTP_POLL_FAST_MS
        }
      }
      return HTTP_POLL_STEADY_MS
    }

    const startHttpPolling = () => {
      if (disposed || usingHttpFallback) return
      usingHttpFallback = true
      clearPingTimer()
      clearWsHandshakeTimer()
      if (reconnectTimer) {
        clearTimeout(reconnectTimer)
        reconnectTimer = null
      }
      if (activeWs) {
        const closing = activeWs
        activeWs = null
        wsRef.current = null
        safeCloseWebSocket(closing)
      }
      setActiveSignalingTransport("http_polling")
      setSignalingStatus("connecting")

      let pollInFlight = false

      const runPoll = async (forceSyncPeers = false) => {
        if (disposed || pollInFlight) return
        pollInFlight = true
        try {
          const pollRes = await ClassroomService.pollSignals(
            sessionId,
            httpCursorId,
          )
          if (disposed) return
          if (typeof pollRes.latest_id === "number") {
            httpCursorId = Math.max(httpCursorId ?? 0, pollRes.latest_id)
          }
          const prevPeersKey = [...httpKnownPeers].sort().join(",")
          httpKnownPeers = Array.isArray(pollRes.peer_user_ids)
            ? pollRes.peer_user_ids
            : []
          const nextPeersKey = [...httpKnownPeers].sort().join(",")
          setSignalingStatus("connected")

          for (const sig of pollRes.signals ?? []) {
            await handleSignalingEvent({
              event: sig.event,
              from_user_id: sig.from_user_id,
              payload: sig.payload,
            })
          }

          httpPollCount += 1
          const hasUnconnectedPeer = httpKnownPeers.some((peerId) => {
            if (peerId === selfUserId) return false
            if (failedPeersRef.current.has(peerId)) return false
            const state = pcStatesMapRef.current.get(peerId)
            return !state || state === "failed" || state === "closed"
          })
          if (
            forceSyncPeers ||
            nextPeersKey !== prevPeersKey ||
            (hasUnconnectedPeer && httpPollCount % 3 === 0)
          ) {
            await handleSignalingEvent({
              event: "peers_synced",
              peer_user_ids: httpKnownPeers,
            })
          }
        } catch {
          if (!disposed) {
            setSignalingStatus("error")
          }
        } finally {
          pollInFlight = false
          if (!disposed) {
            httpPollTimer = setTimeout(() => {
              void runPoll(false)
            }, computeHttpPollDelay())
          }
        }
      }

      syncHttpPeersRef.current = () => {
        if (httpPollTimer) {
          clearTimeout(httpPollTimer)
          httpPollTimer = null
        }
        void runPoll(true)
      }

      const bootstrap = async () => {
        try {
          const res = await ClassroomService.sendSignals(sessionId, [
            { signal_type: "peer_online" },
          ])
          if (disposed) return
          httpCursorId = typeof res.latest_id === "number" ? res.latest_id : 0
          httpKnownPeers = Array.isArray(res.peer_user_ids)
            ? res.peer_user_ids
            : []
          setSignalingStatus("connected")
          await handleSignalingEvent({
            event: "connected",
            peer_user_ids: httpKnownPeers,
          })
        } catch {
          if (disposed) return
          setSignalingStatus("error")
          try {
            const pollRes = await ClassroomService.pollSignals(sessionId)
            if (!disposed) {
              httpCursorId = pollRes.latest_id
              httpKnownPeers = pollRes.peer_user_ids ?? []
            }
          } catch {
            // Will retry in poll loop
          }
        }
        if (disposed) return
        httpHeartbeatTimer = setInterval(() => {
          if (disposed) return
          void ClassroomService.sendSignals(sessionId, [
            { signal_type: "peer_heartbeat" },
          ]).catch(() => undefined)
        }, HTTP_HEARTBEAT_INTERVAL_MS)
        httpPollTimer = setTimeout(() => {
          void runPoll(false)
        }, computeHttpPollDelay())
      }

      void bootstrap()
    }

    const connectSocket = () => {
      if (disposed || usingHttpFallback) return
      setActiveSignalingTransport("websocket")
      setSignalingStatus("connecting")
      const wsUrl = ClassroomService.getSignalingWebSocketUrl(sessionId)
      const ws = new WebSocket(wsUrl)
      activeWs = ws
      wsRef.current = ws

      clearWsHandshakeTimer()
      wsHandshakeTimer = setTimeout(() => {
        if (
          disposed ||
          usingHttpFallback ||
          wsRef.current !== ws ||
          everOpenedWs
        ) {
          return
        }
        if (ws.readyState !== WebSocket.OPEN) {
          startHttpPolling()
        }
      }, WS_INITIAL_HANDSHAKE_TIMEOUT_MS)

      ws.onopen = () => {
        if (disposed || usingHttpFallback || wsRef.current !== ws) return
        clearWsHandshakeTimer()
        everOpenedWs = true
        initialWsFailures = 0
        reconnectAttempt = 0
        setSignalingStatus("connected")
        pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "ping" }))
          }
        }, 25000)
      }

      ws.onmessage = async (event) => {
        if (disposed || usingHttpFallback) return
        try {
          const parsed = JSON.parse(event.data) as IncomingSignalingEvent
          await handleSignalingEvent(parsed)
        } catch {
          // Ignore malformed packets silently
        }
      }

      ws.onerror = () => {
        if (disposed || usingHttpFallback || wsRef.current !== ws) return
        setSignalingStatus("error")
      }

      ws.onclose = () => {
        clearWsHandshakeTimer()
        if (wsRef.current === ws) {
          wsRef.current = null
        }
        clearPingTimer()
        if (disposed || usingHttpFallback) {
          if (disposed) setSignalingStatus("disconnected")
          return
        }
        if (!everOpenedWs) {
          initialWsFailures += 1
          if (
            initialWsFailures >= WS_MAX_INITIAL_FAILURES_BEFORE_HTTP_FALLBACK
          ) {
            startHttpPolling()
            return
          }
        }
        setSignalingStatus("disconnected")
        const delay =
          WS_RECONNECT_DELAYS_MS[
            Math.min(reconnectAttempt, WS_RECONNECT_DELAYS_MS.length - 1)
          ]
        reconnectAttempt += 1
        reconnectTimer = setTimeout(connectSocket, delay)
      }
    }

    if (preferredSignalingTransport === "http_polling") {
      startHttpPolling()
    } else {
      connectSocket()
    }

    return () => {
      disposed = true
      clearPingTimer()
      clearWsHandshakeTimer()
      if (reconnectTimer) {
        clearTimeout(reconnectTimer)
        reconnectTimer = null
      }
      if (usingHttpFallback) {
        clearHttpTimers()
        void ClassroomService.sendSignals(sessionId, [
          { signal_type: "peer_offline" },
        ]).catch(() => undefined)
      }
      sendSignalRef.current = () => {}
      safeCloseWebSocket(activeWs)
      wsRef.current = null
      for (const peerId of Array.from(pcsRef.current.keys())) {
        removePeer(peerId)
      }
      peerQueuesRef.current.clear()
    }
  }, [
    createAndSendOfferUnqueued,
    enabled,
    enqueuePeerOp,
    getOrCreatePeerConnection,
    preferredSignalingTransport,
    removePeer,
    selfUserId,
    sessionId,
    syncLocalTracksToPeer,
  ])

  const stopAllLocalMedia = useCallback(() => {
    if (localStreamRef.current) {
      for (const track of localStreamRef.current.getTracks()) {
        track.stop()
      }
      localStreamRef.current = null
      setLocalMediaStream(null)
    }
    if (screenStreamRef.current) {
      for (const track of screenStreamRef.current.getTracks()) {
        track.stop()
      }
      screenStreamRef.current = null
      setScreenStream(null)
    }
    micEnabledRef.current = false
    cameraEnabledRef.current = false
    screenSharingRef.current = false
    setMicEnabled(false)
    setCameraEnabled(false)
    setScreenSharing(false)
  }, [])

  // Cleanup hardware tracks on unmount
  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
      stopAllLocalMedia()
    }
  }, [stopAllLocalMedia])

  const toggleMicrophone = useCallback(
    async (syncBackend = true): Promise<boolean> => {
      if (micToggleInFlightRef.current) return micEnabledRef.current
      setMediaError(null)
      if (!navigator.mediaDevices?.getUserMedia) {
        setMediaError("Trình duyệt không hỗ trợ truy cập Microphone.")
        return false
      }

      const currentStream = localStreamRef.current
      const existingTrack = currentStream?.getAudioTracks()[0]
      if (existingTrack && existingTrack.readyState === "live") {
        const nextState = !micEnabledRef.current
        existingTrack.enabled = nextState
        micEnabledRef.current = nextState
        setMicEnabled(nextState)
        if (syncBackend && sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: nextState,
            camera_enabled: cameraEnabledRef.current,
            screen_sharing: screenSharingRef.current,
          }).catch(() => undefined)
        }
        return nextState
      }
      if (existingTrack && existingTrack.readyState !== "live") {
        currentStream?.removeTrack(existingTrack)
      }

      micToggleInFlightRef.current = true
      try {
        const audioStream = await navigator.mediaDevices.getUserMedia({
          audio: true,
        })
        const track = audioStream.getAudioTracks()[0]
        if (!track) {
          setMediaError("Không thu được tín hiệu từ Microphone.")
          return false
        }
        if (!isMountedRef.current) {
          track.stop()
          return false
        }
        const merged = localStreamRef.current ?? new MediaStream()
        merged.addTrack(track)
        localStreamRef.current = merged
        setLocalMediaStream(new MediaStream(merged.getTracks()))
        micEnabledRef.current = true
        setMicEnabled(true)
        const peersNeedingReneg = await syncAllPeersTracks()
        if (peersNeedingReneg.length > 0) {
          await renegotiatePeers(peersNeedingReneg)
        }
        if (syncBackend && sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: true,
            camera_enabled: cameraEnabledRef.current,
            screen_sharing: screenSharingRef.current,
          }).catch(() => undefined)
        }
        return true
      } catch (err) {
        setMediaError(formatMediaError(err, "Không thể bật Microphone.", "Micro"))
        return false
      } finally {
        micToggleInFlightRef.current = false
      }
    },
    [renegotiatePeers, sessionId, syncAllPeersTracks],
  )

  const toggleCamera = useCallback(
    async (syncBackend = true): Promise<boolean> => {
      if (cameraToggleInFlightRef.current) return cameraEnabledRef.current
      setMediaError(null)
      if (!navigator.mediaDevices?.getUserMedia) {
        setMediaError("Trình duyệt không hỗ trợ truy cập Camera.")
        return false
      }

      const currentStream = localStreamRef.current
      const existingTrack = currentStream?.getVideoTracks()[0]
      if (existingTrack && cameraEnabledRef.current) {
        existingTrack.onended = null
        existingTrack.onmute = null
        existingTrack.enabled = false
        existingTrack.stop()
        currentStream?.removeTrack(existingTrack)
        const remainingTracks = currentStream?.getTracks() ?? []
        if (remainingTracks.length > 0) {
          setLocalMediaStream(new MediaStream(remainingTracks))
        } else {
          localStreamRef.current = null
          setLocalMediaStream(null)
        }
        cameraEnabledRef.current = false
        setCameraEnabled(false)
        const peersNeedingReneg = await syncAllPeersTracks()
        if (peersNeedingReneg.length > 0) {
          await renegotiatePeers(peersNeedingReneg)
        }
        if (syncBackend && sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: micEnabledRef.current,
            camera_enabled: false,
            screen_sharing: screenSharingRef.current,
          }).catch(() => undefined)
        }
        return false
      }
      if (existingTrack && existingTrack.readyState !== "live") {
        currentStream?.removeTrack(existingTrack)
      }

      cameraToggleInFlightRef.current = true
      try {
        let videoStream: MediaStream | null = null
        let lastErr: unknown = null
        try {
          videoStream = await navigator.mediaDevices.getUserMedia({
            video: true,
          })
        } catch (primaryErr) {
          lastErr = primaryErr
          const errName =
            primaryErr &&
            typeof primaryErr === "object" &&
            "name" in primaryErr
              ? String((primaryErr as { name: string }).name)
              : ""
          if (
            (errName === "NotReadableError" ||
              errName === "TrackStartError" ||
              errName === "OverconstrainedError") &&
            navigator.mediaDevices?.enumerateDevices
          ) {
            const devices = await navigator.mediaDevices
              .enumerateDevices()
              .catch(() => [])
            const videoInputs = devices.filter(
              (d) => d.kind === "videoinput" && d.deviceId,
            )
            if (videoInputs.length > 1) {
              for (const dev of videoInputs) {
                try {
                  videoStream = await navigator.mediaDevices.getUserMedia({
                    video: { deviceId: { exact: dev.deviceId } },
                  })
                  break
                } catch (altErr) {
                  lastErr = altErr
                }
              }
            }
          }
        }
        if (!videoStream) {
          throw lastErr
        }
        const track = videoStream.getVideoTracks()[0]
        if (!track) {
          setMediaError("Không thu được hình ảnh từ Camera.")
          return false
        }
        if (!isMountedRef.current) {
          track.stop()
          return false
        }
        const merged = localStreamRef.current ?? new MediaStream()
        merged.addTrack(track)
        localStreamRef.current = merged
        setLocalMediaStream(new MediaStream(merged.getTracks()))
        cameraEnabledRef.current = true
        setCameraEnabled(true)
        const peersNeedingReneg = await syncAllPeersTracks()
        if (peersNeedingReneg.length > 0) {
          await renegotiatePeers(peersNeedingReneg)
        }
        if (syncBackend && sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: micEnabledRef.current,
            camera_enabled: true,
            screen_sharing: screenSharingRef.current,
          }).catch(() => undefined)
        }
        return true
      } catch (err) {
        setMediaError(formatMediaError(err, "Không thể bật Camera.", "Camera"))
        return false
      } finally {
        cameraToggleInFlightRef.current = false
      }
    },
    [renegotiatePeers, sessionId, syncAllPeersTracks],
  )

  const toggleScreenShare = useCallback(async (): Promise<boolean> => {
    setMediaError(null)
    if (screenSharingRef.current && screenStreamRef.current) {
      for (const track of screenStreamRef.current.getTracks()) {
        track.stop()
      }
      screenStreamRef.current = null
      setScreenStream(null)
      screenSharingRef.current = false
      setScreenSharing(false)
      const peersNeedingReneg = await syncAllPeersTracks()
      if (peersNeedingReneg.length > 0) {
        await renegotiatePeers(peersNeedingReneg)
      }
      if (sessionId) {
        void ClassroomService.updateMediaState(sessionId, {
          mic_enabled: micEnabledRef.current,
          camera_enabled: cameraEnabledRef.current,
          screen_sharing: false,
        }).catch(() => undefined)
      }
      return false
    }

    if (!navigator.mediaDevices?.getDisplayMedia) {
      setMediaError("Trình duyệt không hỗ trợ chia sẻ màn hình.")
      return false
    }

    try {
      const displayStream = await navigator.mediaDevices.getDisplayMedia({
        video: true,
        audio: false,
      })
      const videoTrack = displayStream.getVideoTracks()[0]
      if (!videoTrack) {
        setMediaError("Không lấy được luồng màn hình.")
        return false
      }

      videoTrack.onended = () => {
        screenStreamRef.current = null
        setScreenStream(null)
        screenSharingRef.current = false
        setScreenSharing(false)
        void syncAllPeersTracks().then((peersNeedingReneg) =>
          peersNeedingReneg.length > 0
            ? renegotiatePeers(peersNeedingReneg)
            : undefined,
        )
        if (sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: micEnabledRef.current,
            camera_enabled: cameraEnabledRef.current,
            screen_sharing: false,
          }).catch(() => undefined)
        }
      }

      screenStreamRef.current = displayStream
      setScreenStream(displayStream)
      screenSharingRef.current = true
      setScreenSharing(true)
      const peersNeedingReneg = await syncAllPeersTracks()
      if (peersNeedingReneg.length > 0) {
        await renegotiatePeers(peersNeedingReneg)
      }
      if (sessionId) {
        void ClassroomService.updateMediaState(sessionId, {
          mic_enabled: micEnabledRef.current,
          camera_enabled: cameraEnabledRef.current,
          screen_sharing: true,
        }).catch(() => undefined)
      }
      return true
    } catch (err) {
      setMediaError(formatMediaError(err, "Không thể chia sẻ màn hình."))
      return false
    }
  }, [renegotiatePeers, sessionId, syncAllPeersTracks])

  return {
    signalingStatus,
    activeSignalingTransport,
    localMediaStream,
    screenStream,
    remoteStreams,
    remoteScreenStreams,
    peerConnectionStates,
    failedPeers,
    micEnabled,
    cameraEnabled,
    screenSharing,
    mediaError,
    clearMediaError: () => setMediaError(null),
    toggleMicrophone,
    toggleCamera,
    toggleScreenShare,
    stopAllLocalMedia,
    syncPeers,
    retryPeerConnection,
  }
}
