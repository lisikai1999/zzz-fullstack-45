import { ref, onUnmounted } from 'vue'
import { useStatsStore } from '../stores/stats'
import type { StreamStats } from '../types/stats'

export function useStats(pc: () => RTCPeerConnection | undefined, _participantId: string) {
  const statsStore = useStatsStore()
  let intervalId: ReturnType<typeof setInterval> | null = null
  const prevBytesSent = ref<Map<string, number>>(new Map())
  const prevBytesReceived = ref<Map<string, number>>(new Map())
  const prevTimestamp = ref<Map<string, number>>(new Map())

  function start(intervalMs: number = 1000) {
    intervalId = setInterval(async () => {
      const peerConnection = pc()
      if (!peerConnection) return

      const stats = await peerConnection.getStats()
      stats.forEach(report => {
        if (report.type === 'outbound-rtp' && report.kind === 'video') {
          const key = `out-${report.ssrc}`
          const prevBytes = prevBytesSent.value.get(key) ?? 0
          const prevTs = prevTimestamp.value.get(key) ?? report.timestamp
          const elapsed = (report.timestamp - prevTs) / 1000
          const bitrate = elapsed > 0 ? ((report.bytesSent - prevBytes) * 8) / elapsed : 0

          prevBytesSent.value.set(key, report.bytesSent)
          prevTimestamp.value.set(key, report.timestamp)

          const streamStats: StreamStats = {
            trackId: report.trackIdentifier ?? report.ssrc?.toString() ?? '',
            kind: 'video',
            direction: 'outbound',
            bitrate: Math.round(bitrate),
            packetLoss: report.packetsLost ?? 0,
            jitter: 0,
            rtt: 0,
            resolution: report.frameWidth
              ? { width: report.frameWidth, height: report.frameHeight }
              : undefined,
            fps: report.framesPerSecond ?? 0,
            timestamp: report.timestamp,
          }
          statsStore.updateStream(streamStats)
        }

        if (report.type === 'inbound-rtp' && (report.kind === 'video' || report.kind === 'audio')) {
          const key = `in-${report.ssrc}`
          const prevBytes = prevBytesReceived.value.get(key) ?? 0
          const prevTs = prevTimestamp.value.get(key) ?? report.timestamp
          const elapsed = (report.timestamp - prevTs) / 1000
          const bitrate = elapsed > 0 ? ((report.bytesReceived - prevBytes) * 8) / elapsed : 0

          prevBytesReceived.value.set(key, report.bytesReceived)
          prevTimestamp.value.set(key, report.timestamp)

          const totalPackets = (report.packetsReceived ?? 0) + (report.packetsLost ?? 0)
          const lossRate = totalPackets > 0 ? (report.packetsLost ?? 0) / totalPackets : 0

          const streamStats: StreamStats = {
            trackId: report.trackIdentifier ?? report.ssrc?.toString() ?? '',
            kind: report.kind as 'audio' | 'video',
            direction: 'inbound',
            bitrate: Math.round(bitrate),
            packetLoss: Math.round(lossRate * 100 * 100) / 100,
            jitter: report.jitter ? report.jitter * 1000 : 0,
            rtt: 0,
            resolution: report.frameWidth
              ? { width: report.frameWidth, height: report.frameHeight }
              : undefined,
            fps: report.framesPerSecond ?? 0,
            timestamp: report.timestamp,
          }
          statsStore.updateStream(streamStats)
        }

        if (report.type === 'candidate-pair' && report.state === 'succeeded') {
          // RTT from selected candidate pair
        }
      })
    }, intervalMs)
  }

  function stop() {
    if (intervalId) {
      clearInterval(intervalId)
      intervalId = null
    }
  }

  onUnmounted(() => stop())

  return { start, stop }
}
