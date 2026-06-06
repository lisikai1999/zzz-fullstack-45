<template>
  <div class="stream-stats">
    <div class="stat-item" v-for="(value, key) in displayStats" :key="key">
      <span class="stat-label">{{ key }}</span>
      <span class="stat-value">{{ value }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { StreamStats } from '../types/stats'

const props = defineProps<{ stats: StreamStats }>()

const displayStats = computed(() => ({
  '方向': props.stats.direction === 'inbound' ? '接收' : '发送',
  '码率': formatBitrate(props.stats.bitrate),
  '丢包': `${props.stats.packetLoss.toFixed(1)}%`,
  '抖动': `${props.stats.jitter.toFixed(1)}ms`,
}))

function formatBitrate(bps: number): string {
  if (bps >= 1_000_000) return `${(bps / 1_000_000).toFixed(1)} Mbps`
  if (bps >= 1_000) return `${(bps / 1_000).toFixed(0)} kbps`
  return `${bps} bps`
}
</script>

<style scoped>
.stream-stats {
  display: flex;
  gap: 12px;
  padding: 8px;
  background: rgba(0, 0, 0, 0.3);
  border-radius: 6px;
}
.stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
}
.stat-label {
  font-size: 10px;
  color: #888;
}
.stat-value {
  font-size: 12px;
  color: #eee;
}
</style>
