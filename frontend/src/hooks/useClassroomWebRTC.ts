import { useCallback, useEffect, useRef, useState } from "react"
import {
  type ClassroomAttentionNoticeItem,
  type ClassroomChatMessageItem,
  type ClassroomParticipantItem,
  ClassroomService,
} from "@/services/classroomService"
import { safeCloseWebSocket } from "@/utils"

export type SignalingStatus =
  | "disconnected"
  | "connecting"
  | "connected"
  | "error"

interface UseClassroomWebRTCOptions {
  sessionId: string
  selfUserId: string
  enabled: boolean
  iceServers: RTCIceServer[]
  onParticipantUpdate?: (participant: ClassroomParticipantItem) => void
  onChatMessage?: (message: ClassroomChatMessageItem) => void
  onSessionStateChange?: (event: string) => void
  onAttentionNotice?: (notice: ClassroomAttentionNoticeItem) => void
}

function formatMediaError(err: unknown, fallback: string): string {
  if (err && typeof err === "object" && "name" in err) {
    const name = String((err as { name: string }).name)
    if (name === "NotAllowedError" || name === "PermissionDeniedError") {
      return "Trình duyệt từ chối quyền truy cập thiết bị (Micro/Camera/Màn hình)."
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError") {
      return "Không tìm thấy thiết bị Micro hoặc Camera trên máy tính này."
    }
    if (name === "NotReadableError" || name === "TrackStartError") {
      return "Thiết bị Micro/Camera đang được sử dụng bởi ứng dụng khác."
    }
    if (name === "AbortError") {
      return "Người dùng đã hủy chọn chia sẻ màn hình."
    }
  }
  return fallback
}

/**
 * Native Browser WebRTC P2P Mesh + dedicated WebSocket Signaling hook.
 * Never simulates fake media streams; acquires real tracks from navigator.mediaDevices.
 */
export function useClassroomWebRTC({
  sessionId,
  selfUserId,
  enabled,
  iceServers,
  onParticipantUpdate,
  onChatMessage,
  onSessionStateChange,
  onAttentionNotice,
}: UseClassroomWebRTCOptions) {
  const [signalingStatus, setSignalingStatus] =
    useState<SignalingStatus>("disconnected")
  const [localMediaStream, setLocalMediaStream] = useState<MediaStream | null>(
    null,
  )
  const [screenStream, setScreenStream] = useState<MediaStream | null>(null)
  const [remoteStreams, setRemoteStreams] = useState<
    Record<string, MediaStream>
  >({})
  const [peerConnectionStates, setPeerConnectionStates] = useState<
    Record<string, RTCPeerConnectionState>
  >({})
  const [micEnabled, setMicEnabled] = useState(false)
  const [cameraEnabled, setCameraEnabled] = useState(false)
  const [screenSharing, setScreenSharing] = useState(false)
  const [mediaError, setMediaError] = useState<string | null>(null)

  const wsRef = useRef<WebSocket | null>(null)
  const pcsRef = useRef<Map<string, RTCPeerConnection>>(new Map())
  const pendingIceRef = useRef<Map<string, RTCIceCandidateInit[]>>(new Map())
  const remoteStreamsMapRef = useRef<Map<string, MediaStream>>(new Map())
  const localStreamRef = useRef<MediaStream | null>(null)
  const screenStreamRef = useRef<MediaStream | null>(null)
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

  const removePeer = useCallback((peerId: string) => {
    const pc = pcsRef.current.get(peerId)
    if (pc) {
      pc.close()
      pcsRef.current.delete(peerId)
    }
    pendingIceRef.current.delete(peerId)
    remoteStreamsMapRef.current.delete(peerId)
    setRemoteStreams((prev) => {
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
  }, [])

  const findSenderForKind = useCallback(
    (pc: RTCPeerConnection, kind: "audio" | "video"): RTCRtpSender | null => {
      const transceivers = pc.getTransceivers?.() ?? []
      const match = transceivers.find(
        (t) =>
          t.receiver?.track?.kind === kind || t.sender?.track?.kind === kind,
      )
      if (match) return match.sender
      return pc.getSenders().find((s) => s.track?.kind === kind) ?? null
    },
    [],
  )

  const syncLocalTracksToPeer = useCallback(
    (pc: RTCPeerConnection) => {
      const camOrMicStream = localStreamRef.current
      const activeScreen = screenStreamRef.current
      const activeVideoTrack =
        activeScreen?.getVideoTracks().find((t) => t.readyState === "live") ??
        camOrMicStream?.getVideoTracks().find((t) => t.readyState === "live") ??
        null
      const activeAudioTrack =
        camOrMicStream?.getAudioTracks().find((t) => t.readyState === "live") ??
        null

      const videoSender = findSenderForKind(pc, "video")
      if (videoSender) {
        if (videoSender.track !== activeVideoTrack) {
          void videoSender.replaceTrack(activeVideoTrack).catch(() => undefined)
        }
      } else if (activeVideoTrack) {
        const targetStream = activeScreen ?? camOrMicStream
        if (targetStream) {
          pc.addTrack(activeVideoTrack, targetStream)
        }
      }

      const audioSender = findSenderForKind(pc, "audio")
      if (audioSender) {
        if (audioSender.track !== activeAudioTrack) {
          void audioSender.replaceTrack(activeAudioTrack).catch(() => undefined)
        }
      } else if (activeAudioTrack && camOrMicStream) {
        pc.addTrack(activeAudioTrack, camOrMicStream)
      }
    },
    [findSenderForKind],
  )

  const syncAllPeersTracks = useCallback(async () => {
    for (const pc of pcsRef.current.values()) {
      syncLocalTracksToPeer(pc)
    }
  }, [syncLocalTracksToPeer])

  const getOrCreatePeerConnection = useCallback(
    (peerUserId: string) => {
      const existing = pcsRef.current.get(peerUserId)
      if (existing) return existing

      const pc = new RTCPeerConnection({ iceServers: iceServersRef.current })
      pcsRef.current.set(peerUserId, pc)

      if (typeof pc.addTransceiver === "function") {
        const existingTransceivers = pc.getTransceivers?.() ?? []
        if (
          !existingTransceivers.some(
            (t) =>
              t.receiver?.track?.kind === "audio" ||
              t.sender?.track?.kind === "audio",
          )
        ) {
          pc.addTransceiver("audio", { direction: "sendrecv" })
        }
        if (
          !existingTransceivers.some(
            (t) =>
              t.receiver?.track?.kind === "video" ||
              t.sender?.track?.kind === "video",
          )
        ) {
          pc.addTransceiver("video", { direction: "sendrecv" })
        }
      }

      syncLocalTracksToPeer(pc)

      pc.onicecandidate = (evt) => {
        if (evt.candidate && wsRef.current?.readyState === WebSocket.OPEN) {
          wsRef.current.send(
            JSON.stringify({
              type: "webrtc_ice_candidate",
              target_user_id: peerUserId,
              payload: evt.candidate.toJSON(),
            }),
          )
        }
      }

      pc.ontrack = (evt) => {
        const incomingTrack = evt.track
        const aggregated =
          remoteStreamsMapRef.current.get(peerUserId) ?? new MediaStream()
        for (const existingTrack of aggregated.getTracks()) {
          if (
            existingTrack.id !== incomingTrack.id &&
            existingTrack.kind === incomingTrack.kind &&
            existingTrack.readyState !== "live"
          ) {
            aggregated.removeTrack(existingTrack)
          }
        }
        if (!aggregated.getTracks().some((t) => t.id === incomingTrack.id)) {
          for (const existingTrack of aggregated.getTracks()) {
            if (existingTrack.kind === incomingTrack.kind) {
              aggregated.removeTrack(existingTrack)
            }
          }
          aggregated.addTrack(incomingTrack)
        }
        const republish = () => {
          syncRemoteStream(peerUserId, aggregated)
        }
        incomingTrack.onunmute = republish
        incomingTrack.onended = republish
        syncRemoteStream(peerUserId, aggregated)
      }

      pc.onconnectionstatechange = () => {
        setPeerConnectionStates((prev) => ({
          ...prev,
          [peerUserId]: pc.connectionState,
        }))
        if (
          pc.connectionState === "failed" ||
          pc.connectionState === "closed"
        ) {
          removePeer(peerUserId)
        }
      }

      return pc
    },
    [removePeer, syncLocalTracksToPeer, syncRemoteStream],
  )

  const initiateOffer = useCallback(
    async (peerUserId: string) => {
      const pc = getOrCreatePeerConnection(peerUserId)
      const offer = await pc.createOffer()
      await pc.setLocalDescription(offer)
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(
          JSON.stringify({
            type: "webrtc_offer",
            target_user_id: peerUserId,
            payload: offer,
          }),
        )
      }
    },
    [getOrCreatePeerConnection],
  )

  const renegotiateAllPeers = useCallback(async () => {
    for (const [peerId, pc] of pcsRef.current.entries()) {
      if (pc.signalingState === "stable") {
        const offer = await pc.createOffer()
        await pc.setLocalDescription(offer)
        if (wsRef.current?.readyState === WebSocket.OPEN) {
          wsRef.current.send(
            JSON.stringify({
              type: "webrtc_offer",
              target_user_id: peerId,
              payload: offer,
            }),
          )
        }
      }
    }
  }, [])

  // WebSocket signaling lifecycle
  useEffect(() => {
    if (!enabled || !sessionId || !selfUserId) {
      setSignalingStatus("disconnected")
      return
    }

    setSignalingStatus("connecting")
    const wsUrl = ClassroomService.getSignalingWebSocketUrl(sessionId)
    const ws = new WebSocket(wsUrl)
    wsRef.current = ws
    let pingTimer: ReturnType<typeof setInterval> | null = null

    ws.onopen = () => {
      setSignalingStatus("connected")
      pingTimer = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }))
        }
      }, 25000)
    }

    ws.onmessage = async (event) => {
      try {
        const data = JSON.parse(event.data) as {
          event?: string
          user_id?: string
          peer_user_ids?: string[]
          from_user_id?: string
          payload?: unknown
          participant?: ClassroomParticipantItem
          message?: ClassroomChatMessageItem
          notice?: ClassroomAttentionNoticeItem
        }

        const evtType = data.event
        if (!evtType) return

        if (evtType === "connected" && Array.isArray(data.peer_user_ids)) {
          for (const peerId of data.peer_user_ids) {
            if (peerId !== selfUserId && selfUserId < peerId) {
              await initiateOffer(peerId)
            }
          }
          return
        }

        if (evtType === "peer_online" && data.user_id) {
          if (data.user_id !== selfUserId && selfUserId < data.user_id) {
            await initiateOffer(data.user_id)
          }
          return
        }

        if (evtType === "peer_offline" && data.user_id) {
          removePeer(data.user_id)
          return
        }

        if (evtType === "webrtc_offer" && data.from_user_id && data.payload) {
          const pc = getOrCreatePeerConnection(data.from_user_id)
          const isPolite = selfUserId > data.from_user_id
          if (pc.signalingState !== "stable") {
            if (!isPolite) {
              return
            }
            await pc
              .setLocalDescription({ type: "rollback" })
              .catch(() => undefined)
          }
          await pc.setRemoteDescription(
            new RTCSessionDescription(
              data.payload as RTCSessionDescriptionInit,
            ),
          )
          syncLocalTracksToPeer(pc)
          const queued = pendingIceRef.current.get(data.from_user_id) || []
          for (const cand of queued) {
            await pc.addIceCandidate(new RTCIceCandidate(cand))
          }
          pendingIceRef.current.delete(data.from_user_id)

          const answer = await pc.createAnswer()
          await pc.setLocalDescription(answer)
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(
              JSON.stringify({
                type: "webrtc_answer",
                target_user_id: data.from_user_id,
                payload: answer,
              }),
            )
          }
          return
        }

        if (evtType === "webrtc_answer" && data.from_user_id && data.payload) {
          const pc = pcsRef.current.get(data.from_user_id)
          if (pc) {
            await pc.setRemoteDescription(
              new RTCSessionDescription(
                data.payload as RTCSessionDescriptionInit,
              ),
            )
            const queued = pendingIceRef.current.get(data.from_user_id) || []
            for (const cand of queued) {
              await pc.addIceCandidate(new RTCIceCandidate(cand))
            }
            pendingIceRef.current.delete(data.from_user_id)
          }
          return
        }

        if (
          evtType === "webrtc_ice_candidate" &&
          data.from_user_id &&
          data.payload
        ) {
          const cand = data.payload as RTCIceCandidateInit
          const pc = pcsRef.current.get(data.from_user_id)
          if (pc?.remoteDescription) {
            await pc.addIceCandidate(new RTCIceCandidate(cand))
          } else {
            const list = pendingIceRef.current.get(data.from_user_id) || []
            list.push(cand)
            pendingIceRef.current.set(data.from_user_id, list)
          }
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

    ws.onerror = () => {
      setSignalingStatus("error")
    }

    ws.onclose = () => {
      setSignalingStatus("disconnected")
      if (pingTimer) clearInterval(pingTimer)
    }

    return () => {
      if (pingTimer) clearInterval(pingTimer)
      safeCloseWebSocket(ws)
      wsRef.current = null
      for (const peerId of Array.from(pcsRef.current.keys())) {
        removePeer(peerId)
      }
    }
  }, [
    enabled,
    getOrCreatePeerConnection,
    initiateOffer,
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
    setMicEnabled(false)
    setCameraEnabled(false)
    setScreenSharing(false)
  }, [])

  // Cleanup hardware tracks on unmount
  useEffect(() => {
    return () => {
      stopAllLocalMedia()
    }
  }, [stopAllLocalMedia])

  const toggleMicrophone = useCallback(
    async (syncBackend = true): Promise<boolean> => {
      setMediaError(null)
      if (!navigator.mediaDevices?.getUserMedia) {
        setMediaError("Trình duyệt không hỗ trợ truy cập Microphone.")
        return false
      }

      const currentStream = localStreamRef.current
      const existingTrack = currentStream?.getAudioTracks()[0]
      if (existingTrack) {
        const nextState = !micEnabled
        existingTrack.enabled = nextState
        setMicEnabled(nextState)
        if (syncBackend && sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: nextState,
            camera_enabled: cameraEnabled,
            screen_sharing: screenSharing,
          }).catch(() => undefined)
        }
        return nextState
      }

      try {
        const audioStream = await navigator.mediaDevices.getUserMedia({
          audio: true,
        })
        const track = audioStream.getAudioTracks()[0]
        if (!track) {
          setMediaError("Không thu được tín hiệu từ Microphone.")
          return false
        }
        const merged = localStreamRef.current ?? new MediaStream()
        merged.addTrack(track)
        localStreamRef.current = merged
        setLocalMediaStream(new MediaStream(merged.getTracks()))
        setMicEnabled(true)
        await syncAllPeersTracks()
        await renegotiateAllPeers()
        if (syncBackend && sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: true,
            camera_enabled: cameraEnabled,
            screen_sharing: screenSharing,
          }).catch(() => undefined)
        }
        return true
      } catch (err) {
        setMediaError(formatMediaError(err, "Không thể bật Microphone."))
        return false
      }
    },
    [
      cameraEnabled,
      micEnabled,
      renegotiateAllPeers,
      screenSharing,
      sessionId,
      syncAllPeersTracks,
    ],
  )

  const toggleCamera = useCallback(
    async (syncBackend = true): Promise<boolean> => {
      setMediaError(null)
      if (!navigator.mediaDevices?.getUserMedia) {
        setMediaError("Trình duyệt không hỗ trợ truy cập Camera.")
        return false
      }

      const currentStream = localStreamRef.current
      const existingTrack = currentStream?.getVideoTracks()[0]
      if (existingTrack && cameraEnabled) {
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
        setCameraEnabled(false)
        await syncAllPeersTracks()
        if (syncBackend && sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: micEnabled,
            camera_enabled: false,
            screen_sharing: screenSharing,
          }).catch(() => undefined)
        }
        return false
      }
      if (existingTrack && existingTrack.readyState !== "live") {
        currentStream?.removeTrack(existingTrack)
      }

      try {
        const videoStream = await navigator.mediaDevices.getUserMedia({
          video: true,
        })
        const track = videoStream.getVideoTracks()[0]
        if (!track) {
          setMediaError("Không thu được hình ảnh từ Camera.")
          return false
        }
        const merged = localStreamRef.current ?? new MediaStream()
        merged.addTrack(track)
        localStreamRef.current = merged
        setLocalMediaStream(new MediaStream(merged.getTracks()))
        setCameraEnabled(true)
        await syncAllPeersTracks()
        await renegotiateAllPeers()
        if (syncBackend && sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: micEnabled,
            camera_enabled: true,
            screen_sharing: screenSharing,
          }).catch(() => undefined)
        }
        return true
      } catch (err) {
        setMediaError(formatMediaError(err, "Không thể bật Camera."))
        return false
      }
    },
    [
      cameraEnabled,
      micEnabled,
      renegotiateAllPeers,
      screenSharing,
      sessionId,
      syncAllPeersTracks,
    ],
  )

  const toggleScreenShare = useCallback(async (): Promise<boolean> => {
    setMediaError(null)
    if (screenSharing && screenStreamRef.current) {
      for (const track of screenStreamRef.current.getTracks()) {
        track.stop()
      }
      screenStreamRef.current = null
      setScreenStream(null)
      setScreenSharing(false)
      await syncAllPeersTracks()
      await renegotiateAllPeers()
      if (sessionId) {
        void ClassroomService.updateMediaState(sessionId, {
          mic_enabled: micEnabled,
          camera_enabled: cameraEnabled,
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
        setScreenSharing(false)
        void syncAllPeersTracks().then(() => renegotiateAllPeers())
        if (sessionId) {
          void ClassroomService.updateMediaState(sessionId, {
            mic_enabled: micEnabled,
            camera_enabled: cameraEnabled,
            screen_sharing: false,
          }).catch(() => undefined)
        }
      }

      screenStreamRef.current = displayStream
      setScreenStream(displayStream)
      setScreenSharing(true)
      await syncAllPeersTracks()
      await renegotiateAllPeers()
      if (sessionId) {
        void ClassroomService.updateMediaState(sessionId, {
          mic_enabled: micEnabled,
          camera_enabled: cameraEnabled,
          screen_sharing: true,
        }).catch(() => undefined)
      }
      return true
    } catch (err) {
      setMediaError(formatMediaError(err, "Không thể chia sẻ màn hình."))
      return false
    }
  }, [
    cameraEnabled,
    micEnabled,
    renegotiateAllPeers,
    screenSharing,
    sessionId,
    syncAllPeersTracks,
  ])

  return {
    signalingStatus,
    localMediaStream,
    screenStream,
    remoteStreams,
    peerConnectionStates,
    micEnabled,
    cameraEnabled,
    screenSharing,
    mediaError,
    clearMediaError: () => setMediaError(null),
    toggleMicrophone,
    toggleCamera,
    toggleScreenShare,
    stopAllLocalMedia,
  }
}
