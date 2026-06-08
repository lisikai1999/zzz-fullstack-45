export function createPeerConnection(config?: RTCConfiguration): RTCPeerConnection {
  return new RTCPeerConnection(config ?? {
    iceServers: [{ urls: 'stun:stun.l.google.com:19302' }],
  })
}

export function getSimulcastEncodings(): RTCRtpEncodingParameters[] {
  return [
    { rid: 'low', maxBitrate: 150_000, scaleResolutionDownBy: 4 },
    { rid: 'mid', maxBitrate: 500_000, scaleResolutionDownBy: 2 },
    { rid: 'high', maxBitrate: 1_500_000 },
  ]
}
