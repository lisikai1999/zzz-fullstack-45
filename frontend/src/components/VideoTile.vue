<template>
  <div class="video-tile">
    <video ref="videoEl" autoplay playsinline :muted="muted" />
    <div class="overlay">
      <span class="label">{{ label }}</span>
      <span v-if="resolution" class="resolution">{{ resolution }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, computed } from 'vue'

const props = defineProps<{
  stream?: MediaStream
  label: string
  muted?: boolean
}>()

const videoEl = ref<HTMLVideoElement>()
const resolution = computed(() => {
  if (videoEl.value && videoEl.value.videoWidth) {
    return `${videoEl.value.videoWidth}x${videoEl.value.videoHeight}`
  }
  return ''
})

function attachStream() {
  if (videoEl.value && props.stream) {
    videoEl.value.srcObject = props.stream
  }
}

watch(() => props.stream, attachStream)
onMounted(attachStream)
</script>

<style scoped>
.video-tile {
  position: relative;
  background: #222;
  border-radius: 8px;
  overflow: hidden;
}
video {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.overlay {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  padding: 6px 10px;
  background: linear-gradient(transparent, rgba(0,0,0,0.7));
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.label {
  font-size: 13px;
  font-weight: 500;
}
.resolution {
  font-size: 11px;
  color: #aaa;
  background: rgba(0,0,0,0.5);
  padding: 2px 6px;
  border-radius: 4px;
}
</style>
