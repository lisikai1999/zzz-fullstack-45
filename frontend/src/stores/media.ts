import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useMediaStore = defineStore('media', () => {
  const localStream = ref<MediaStream | null>(null)
  const audioEnabled = ref(true)
  const videoEnabled = ref(true)
  const selectedAudioDevice = ref<string>('')
  const selectedVideoDevice = ref<string>('')
  const devices = ref<MediaDeviceInfo[]>([])

  async function initMedia(constraints?: MediaStreamConstraints) {
    const stream = await navigator.mediaDevices.getUserMedia(
      constraints ?? { audio: true, video: { width: 1280, height: 720 } }
    )
    localStream.value = stream
    return stream
  }

  function toggleAudio() {
    if (localStream.value) {
      localStream.value.getAudioTracks().forEach(t => {
        t.enabled = !t.enabled
      })
      audioEnabled.value = !audioEnabled.value
    }
  }

  function toggleVideo() {
    if (localStream.value) {
      localStream.value.getVideoTracks().forEach(t => {
        t.enabled = !t.enabled
      })
      videoEnabled.value = !videoEnabled.value
    }
  }

  async function enumerateDevices() {
    devices.value = await navigator.mediaDevices.enumerateDevices()
  }

  function stopMedia() {
    localStream.value?.getTracks().forEach(t => t.stop())
    localStream.value = null
  }

  return {
    localStream,
    audioEnabled,
    videoEnabled,
    selectedAudioDevice,
    selectedVideoDevice,
    devices,
    initMedia,
    toggleAudio,
    toggleVideo,
    enumerateDevices,
    stopMedia,
  }
})
