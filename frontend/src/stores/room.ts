import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { Participant } from '../types/room'

export const useRoomStore = defineStore('room', () => {
  const roomId = ref<string | null>(null)
  const roomName = ref('')
  const localParticipantId = ref<string | null>(null)
  const localDisplayName = ref('')
  const participants = ref<Map<string, Participant>>(new Map())
  const connected = ref(false)

  const participantList = computed(() => Array.from(participants.value.values()))
  const remoteParticipants = computed(() =>
    participantList.value.filter(p => p.id !== localParticipantId.value)
  )

  function setRoom(id: string, name: string) {
    roomId.value = id
    roomName.value = name
  }

  function setLocalParticipant(id: string, name: string) {
    localParticipantId.value = id
    localDisplayName.value = name
  }

  function addParticipant(id: string, displayName: string) {
    participants.value.set(id, { id, displayName })
  }

  function removeParticipant(id: string) {
    participants.value.delete(id)
  }

  function setParticipantStream(id: string, stream: MediaStream) {
    const p = participants.value.get(id)
    if (p) {
      p.stream = stream
      p.videoTrack = stream.getVideoTracks()[0]
      p.audioTrack = stream.getAudioTracks()[0]
    }
  }

  function reset() {
    roomId.value = null
    roomName.value = ''
    localParticipantId.value = null
    participants.value.clear()
    connected.value = false
  }

  return {
    roomId,
    roomName,
    localParticipantId,
    localDisplayName,
    participants,
    connected,
    participantList,
    remoteParticipants,
    setRoom,
    setLocalParticipant,
    addParticipant,
    removeParticipant,
    setParticipantStream,
    reset,
  }
})
