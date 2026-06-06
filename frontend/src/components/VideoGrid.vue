<template>
  <div class="video-grid" :class="`grid-${gridClass}`">
    <VideoTile
      v-if="localStream"
      :stream="localStream"
      label="You"
      :muted="true"
      class="local"
    />
    <VideoTile
      v-for="p in participants"
      :key="p.id"
      :stream="p.stream"
      :label="p.displayName"
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Participant } from '../types/room'
import VideoTile from './VideoTile.vue'

const props = defineProps<{
  participants: Participant[]
  localStream: MediaStream | null
}>()

const totalCount = computed(() => props.participants.length + (props.localStream ? 1 : 0))
const gridClass = computed(() => {
  const n = totalCount.value
  if (n <= 1) return '1'
  if (n <= 2) return '2'
  if (n <= 4) return '4'
  if (n <= 9) return '9'
  return '16'
})
</script>

<style scoped>
.video-grid {
  flex: 1;
  display: grid;
  gap: 4px;
  padding: 4px;
  background: #111;
}
.grid-1 { grid-template-columns: 1fr; }
.grid-2 { grid-template-columns: 1fr 1fr; }
.grid-4 { grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; }
.grid-9 { grid-template-columns: 1fr 1fr 1fr; grid-template-rows: 1fr 1fr 1fr; }
.grid-16 { grid-template-columns: 1fr 1fr 1fr 1fr; }
</style>
