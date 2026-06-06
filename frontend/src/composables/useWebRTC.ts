import { ref, onUnmounted } from 'vue'

interface PeerConfig {
  onTrack?: (participantId: string, event: RTCTrackEvent) => void
  onNegotiationNeeded?: () => void
  sendSignaling?: (type: string, payload: any) => void
}

export function useWebRTC(config: PeerConfig = {}) {
  const peerConnections = ref<Map<string, RTCPeerConnection>>(new Map())
  const localStream = ref<MediaStream | null>(null)

  function createPeerConnection(participantId: string): RTCPeerConnection {
    const pc = new RTCPeerConnection({
      iceServers: [{ urls: 'stun:stun.l.google.com:19302' }],
    })

    pc.ontrack = (event) => {
      config.onTrack?.(participantId, event)
    }

    pc.oniceconnectionstatechange = () => {
      if (pc.iceConnectionState === 'failed' || pc.iceConnectionState === 'disconnected') {
        console.warn(`ICE connection ${pc.iceConnectionState} for ${participantId}`)
      }
    }

    peerConnections.value.set(participantId, pc)
    return pc
  }

  function getPeerConnection(participantId: string): RTCPeerConnection | undefined {
    return peerConnections.value.get(participantId)
  }

  async function createOffer(participantId: string): Promise<RTCSessionDescriptionInit> {
    const pc = peerConnections.value.get(participantId)
    if (!pc) throw new Error(`No PC for ${participantId}`)
    const offer = await pc.createOffer()
    await pc.setLocalDescription(offer)
    return offer
  }

  async function handleOffer(
    participantId: string,
    sdp: string
  ): Promise<RTCSessionDescriptionInit> {
    let pc = peerConnections.value.get(participantId)
    if (!pc) {
      pc = createPeerConnection(participantId)
    }
    await pc.setRemoteDescription({ type: 'offer', sdp })
    const answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)
    return answer
  }

  async function handleAnswer(participantId: string, sdp: string) {
    const pc = peerConnections.value.get(participantId)
    if (pc) {
      await pc.setRemoteDescription({ type: 'answer', sdp })
    }
  }

  async function addIceCandidate(participantId: string, candidate: RTCIceCandidateInit) {
    const pc = peerConnections.value.get(participantId)
    if (pc) {
      await pc.addIceCandidate(new RTCIceCandidate(candidate))
    }
  }

  /**
   * Add local tracks with simulcast encodings enabled for video.
   * This gives the SFU 3 resolution layers to choose from based on
   * each subscriber's network condition.
   */
  function addLocalTracks(participantId: string, stream: MediaStream) {
    const pc = peerConnections.value.get(participantId)
    if (!pc) return
    localStream.value = stream

    stream.getTracks().forEach(track => {
      if (track.kind === 'video') {
        // Add with simulcast transceiver init for multi-encoding
        pc.addTransceiver(track, {
          direction: 'sendonly',
          streams: [stream],
          sendEncodings: [
            { rid: 'low', maxBitrate: 150_000, scaleResolutionDownBy: 4 },
            { rid: 'mid', maxBitrate: 500_000, scaleResolutionDownBy: 2 },
            { rid: 'high', maxBitrate: 1_500_000 },
          ],
        })

        // Notify the server about simulcast layers
        config.sendSignaling?.('track_published', {
          track_id: track.id,
          kind: 'video',
          simulcast: true,
          layers: [
            { rid: 'low', width: 320, height: 180, max_bitrate: 150_000 },
            { rid: 'mid', width: 640, height: 360, max_bitrate: 500_000 },
            { rid: 'high', width: 1280, height: 720, max_bitrate: 1_500_000 },
          ],
        })
      } else {
        // Audio: simple addTrack, no simulcast
        pc.addTrack(track, stream)
      }
    })
  }

  /**
   * Apply simulcast encodings to an existing sender.
   * Used when re-configuring after renegotiation.
   */
  function setSimulcastEncodings(participantId: string) {
    const pc = peerConnections.value.get(participantId)
    if (!pc) return

    const senders = pc.getSenders()
    const videoSender = senders.find(s => s.track?.kind === 'video')
    if (videoSender) {
      const params = videoSender.getParameters()
      if (!params.encodings || params.encodings.length === 0) {
        params.encodings = [{}]
      }
      // Ensure all 3 layers are configured
      params.encodings = [
        { rid: 'low', maxBitrate: 150_000, scaleResolutionDownBy: 4, active: true },
        { rid: 'mid', maxBitrate: 500_000, scaleResolutionDownBy: 2, active: true },
        { rid: 'high', maxBitrate: 1_500_000, active: true },
      ]
      videoSender.setParameters(params).catch(e => {
        // Fallback: some browsers don't support changing encoding count post-creation
        console.warn('Could not set simulcast params:', e)
      })
    }
  }

  /**
   * Apply bandwidth limit from server's layer_switched decision.
   * Deactivates encodings above the selected layer.
   */
  function applyBandwidthLimit(participantId: string, maxBitrateKbps: number) {
    const pc = peerConnections.value.get(participantId)
    if (!pc) return

    pc.getSenders().forEach(sender => {
      if (sender.track?.kind === 'video') {
        const params = sender.getParameters()
        if (params.encodings) {
          params.encodings.forEach(enc => {
            // Deactivate encodings whose bitrate exceeds the budget
            if (enc.maxBitrate && enc.maxBitrate > maxBitrateKbps * 1000) {
              enc.active = false
            } else {
              enc.active = true
            }
          })
          sender.setParameters(params).catch(() => {})
        }
      }
    })
  }

  /**
   * Selectively enable/disable specific simulcast layers.
   * Called when server sends layer_switched to tell us which layers to produce.
   */
  function setActiveLayer(participantId: string, targetLayer: number) {
    const pc = peerConnections.value.get(participantId)
    if (!pc) return

    pc.getSenders().forEach(sender => {
      if (sender.track?.kind === 'video') {
        const params = sender.getParameters()
        if (params.encodings && params.encodings.length >= 3) {
          params.encodings.forEach((enc, idx) => {
            // Keep all layers up to and including the target active
            enc.active = idx <= targetLayer
          })
          sender.setParameters(params).catch(() => {})
        }
      }
    })
  }

  function closePeer(participantId: string) {
    const pc = peerConnections.value.get(participantId)
    if (pc) {
      pc.close()
      peerConnections.value.delete(participantId)
    }
  }

  function closeAll() {
    peerConnections.value.forEach(pc => pc.close())
    peerConnections.value.clear()
  }

  onUnmounted(() => closeAll())

  return {
    peerConnections,
    localStream,
    createPeerConnection,
    getPeerConnection,
    createOffer,
    handleOffer,
    handleAnswer,
    addIceCandidate,
    addLocalTracks,
    setSimulcastEncodings,
    setActiveLayer,
    applyBandwidthLimit,
    closePeer,
    closeAll,
  }
}
