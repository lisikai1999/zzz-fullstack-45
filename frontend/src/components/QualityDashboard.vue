<template>
  <div class="dashboard">
    <h3>实时质量面板</h3>

    <!-- Server-side adaptation status -->
    <div class="adaptation-status" v-if="qualityState.targetBitrate > 0">
      <div class="status-row">
        <span class="status-label">GCC 状态</span>
        <span class="status-value" :class="gccStateClass">{{ gccStateLabel }}</span>
      </div>
      <div class="status-row">
        <span class="status-label">目标码率</span>
        <span class="status-value">{{ formatBitrate(qualityState.targetBitrate) }}</span>
      </div>
      <div class="status-row">
        <span class="status-label">抗丢包策略</span>
        <span class="status-value strategy" :class="qualityState.resilienceStrategy">
          {{ resilienceLabel }}
        </span>
      </div>
      <div class="status-row">
        <span class="status-label">丢包率</span>
        <span class="status-value" :class="lossClass(qualityState.lossPct)">
          {{ qualityState.lossPct.toFixed(1) }}%
        </span>
      </div>
      <div class="status-row">
        <span class="status-label">RTT</span>
        <span class="status-value">{{ qualityState.rttMs.toFixed(0) }}ms</span>
      </div>
    </div>

    <!-- Layer status -->
    <div class="layer-status" v-if="Object.keys(qualityState.layers).length">
      <h4>Simulcast 层级</h4>
      <div class="layer-row" v-for="(layer, trackId) in qualityState.layers" :key="trackId">
        <span class="layer-track">{{ formatTrackId(trackId as string) }}</span>
        <span class="layer-badge" :class="`layer-${layer}`">{{ layerLabel(layer as number) }}</span>
      </div>
    </div>

    <!-- Per-stream stats table -->
    <h4>流媒体统计</h4>
    <table>
      <thead>
        <tr>
          <th>方向</th>
          <th>类型</th>
          <th>码率</th>
          <th>丢包%</th>
          <th>抖动</th>
          <th>分辨率</th>
          <th>FPS</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="s in mediaStreams"
          :key="`${s.trackId}-${s.direction}`"
        >
          <td>{{ s.direction === 'inbound' ? '↓ 接收' : '↑ 发送' }}</td>
          <td>{{ s.kind }}</td>
          <td :class="bitrateClass(s.bitrate)">{{ formatBitrate(s.bitrate) }}</td>
          <td :class="lossClass(s.packetLoss)">{{ s.packetLoss.toFixed(1) }}%</td>
          <td>{{ s.jitter.toFixed(1) }}ms</td>
          <td>{{ s.resolution ? `${s.resolution.width}x${s.resolution.height}` : '-' }}</td>
          <td>{{ s.fps || '-' }}</td>
        </tr>
      </tbody>
    </table>
    <div v-if="!mediaStreams.length" class="empty">等待媒体流数据...</div>
  </div>
</template>

<script setup lang="ts">
import { reactive, computed } from 'vue'
import { useStatsStore } from '../stores/stats'
import { useSignaling } from '../composables/useSignaling'

const statsStore = useStatsStore()
const signaling = useSignaling()

const qualityState = reactive({
  targetBitrate: 0,
  gccState: '' as string,
  resilienceStrategy: '' as string,
  lossPct: 0,
  rttMs: 0,
  layers: {} as Record<string, number>,
  allocations: {} as Record<string, number>,
})

// Listen for server-pushed quality updates
signaling.on('quality_update', (payload) => {
  qualityState.targetBitrate = payload.target_bitrate_bps ?? 0
  qualityState.gccState = payload.gcc_state ?? ''
  qualityState.resilienceStrategy = payload.resilience_strategy ?? ''
  qualityState.lossPct = payload.loss_pct ?? 0
  qualityState.rttMs = payload.rtt_ms ?? 0
  if (payload.layers) qualityState.layers = payload.layers
  if (payload.allocations) qualityState.allocations = payload.allocations
})

signaling.on('layer_switched', (payload) => {
  const { track_id, layer } = payload
  qualityState.layers[track_id] = layer
})

// Filter out the synthetic 'server-gcc' entry from the media streams table
const mediaStreams = computed(() =>
  statsStore.allStreams.filter(s => s.trackId !== 'server-gcc')
)

const gccStateClass = computed(() => qualityState.gccState)
const gccStateLabel = computed(() => {
  const labels: Record<string, string> = {
    increase: '↑ 增长',
    hold: '— 保持',
    decrease: '↓ 降低',
  }
  return labels[qualityState.gccState] ?? qualityState.gccState
})

const resilienceLabel = computed(() => {
  const labels: Record<string, string> = {
    nack_only: 'NACK 重传',
    fec_only: 'FEC 前向纠错',
    nack_and_fec: 'NACK + FEC',
  }
  return labels[qualityState.resilienceStrategy] ?? qualityState.resilienceStrategy
})

function formatBitrate(bps: number): string {
  if (bps >= 1_000_000) return `${(bps / 1_000_000).toFixed(1)} Mbps`
  if (bps >= 1_000) return `${(bps / 1_000).toFixed(0)} kbps`
  return `${bps} bps`
}

function bitrateClass(bps: number): string {
  if (bps > 500_000) return 'good'
  if (bps > 150_000) return 'warn'
  return 'bad'
}

function lossClass(pct: number): string {
  if (pct < 2) return 'good'
  if (pct < 5) return 'warn'
  return 'bad'
}

function formatTrackId(trackId: string): string {
  const parts = trackId.split(':')
  return parts.length > 1 ? `${parts[1]}` : trackId
}

function layerLabel(layer: number): string {
  return ['低 320p', '中 640p', '高 720p'][layer] ?? `L${layer}`
}
</script>

<style scoped>
.dashboard {
  width: 380px;
  background: #16213e;
  padding: 16px;
  overflow-y: auto;
  border-left: 1px solid #333;
}
h3 {
  font-size: 14px;
  color: #4fc3f7;
  margin-bottom: 12px;
}
h4 {
  font-size: 12px;
  color: #888;
  margin: 14px 0 8px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.adaptation-status {
  background: #1a2744;
  border-radius: 8px;
  padding: 12px;
  margin-bottom: 12px;
}
.status-row {
  display: flex;
  justify-content: space-between;
  padding: 4px 0;
  font-size: 12px;
}
.status-label { color: #888; }
.status-value { color: #eee; font-weight: 500; }
.status-value.increase { color: #4caf50; }
.status-value.hold { color: #ff9800; }
.status-value.decrease { color: #f44336; }
.strategy.nack_only { color: #64b5f6; }
.strategy.fec_only { color: #ce93d8; }
.strategy.nack_and_fec { color: #ffb74d; }
.layer-status {
  background: #1a2744;
  border-radius: 8px;
  padding: 12px;
  margin-bottom: 12px;
}
.layer-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 0;
  font-size: 12px;
}
.layer-track { color: #aaa; }
.layer-badge {
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 600;
}
.layer-0 { background: #f44336; color: #fff; }
.layer-1 { background: #ff9800; color: #111; }
.layer-2 { background: #4caf50; color: #fff; }
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
th, td {
  padding: 6px 8px;
  text-align: left;
  border-bottom: 1px solid #2a3a5a;
}
th { color: #888; font-weight: 500; }
.good { color: #4caf50; }
.warn { color: #ff9800; }
.bad { color: #f44336; }
.empty {
  color: #666;
  text-align: center;
  padding: 20px;
  font-size: 13px;
}
</style>
