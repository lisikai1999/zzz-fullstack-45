export interface StreamStats {
  trackId: string
  kind: 'audio' | 'video'
  direction: 'inbound' | 'outbound'
  bitrate: number
  packetLoss: number
  jitter: number
  rtt: number
  resolution?: { width: number; height: number }
  fps?: number
  timestamp: number
}

export interface StatsSnapshot {
  participantId: string
  streams: StreamStats[]
}
