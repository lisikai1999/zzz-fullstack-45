import { ref, onUnmounted } from 'vue'

export function useMediaDevices() {
  const stream = ref<MediaStream | null>(null)
  const devices = ref<MediaDeviceInfo[]>([])
  const error = ref<string | null>(null)

  async function getMedia(constraints?: MediaStreamConstraints): Promise<MediaStream> {
    try {
      stream.value = await navigator.mediaDevices.getUserMedia(
        constraints ?? { audio: true, video: { width: 1280, height: 720, frameRate: 30 } }
      )
      error.value = null
      return stream.value
    } catch (e: any) {
      error.value = e.message
      throw e
    }
  }

  async function enumerateDevices() {
    devices.value = await navigator.mediaDevices.enumerateDevices()
  }

  function stopAll() {
    stream.value?.getTracks().forEach(t => t.stop())
    stream.value = null
  }

  onUnmounted(() => stopAll())

  return { stream, devices, error, getMedia, enumerateDevices, stopAll }
}
