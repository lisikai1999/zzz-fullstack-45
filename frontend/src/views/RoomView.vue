<template>
  <div class="room-view">
    <JoinRoom v-if="!joined" @join="handleJoin" />
    <template v-else>
      <div class="main-area">
        <VideoGrid :participants="roomStore.remoteParticipants" :localStream="mediaStore.localStream" />
        <QualityDashboard v-if="showDashboard" />
      </div>
      <div class="controls-bar">
        <RoomControls
          :audioEnabled="mediaStore.audioEnabled"
          :videoEnabled="mediaStore.videoEnabled"
          @toggle-audio="mediaStore.toggleAudio"
          @toggle-video="mediaStore.toggleVideo"
          @toggle-dashboard="showDashboard = !showDashboard"
          @toggle-network-sim="showNetworkSim = !showNetworkSim"
          @leave="handleLeave"
        />
      </div>
      <NetworkSimPanel v-if="showNetworkSim" :sendSignaling="signaling.send" @close="showNetworkSim = false" />
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useRoomStore } from '../stores/room'
import { useMediaStore } from '../stores/media'
import { useStatsStore } from '../stores/stats'
import { useSignaling } from '../composables/useSignaling'
import { useWebRTC } from '../composables/useWebRTC'
import { useStats } from '../composables/useStats'
import VideoGrid from '../components/VideoGrid.vue'
import QualityDashboard from '../components/QualityDashboard.vue'
import NetworkSimPanel from '../components/NetworkSimPanel.vue'
import RoomControls from '../components/RoomControls.vue'
import JoinRoom from '../components/JoinRoom.vue'

const route = useRoute()
const router = useRouter()
const roomStore = useRoomStore()
const mediaStore = useMediaStore()
const statsStore = useStatsStore()
const signaling = useSignaling()
const joined = ref(false)
const showDashboard = ref(false)
const showNetworkSim = ref(false)

const webrtc = useWebRTC({
  onTrack: (participantId, event) => {
    if (event.streams[0]) {
      roomStore.setParticipantStream(participantId, event.streams[0])
      // Subscribe to this participant's tracks on the server
      signaling.send('subscribe', { participant_id: participantId, track_kind: 'video' })
      signaling.send('subscribe', { participant_id: participantId, track_kind: 'audio' })
    }
  },
  sendSignaling: (type: string, payload: any) => signaling.send(type, payload),
})

async function handleJoin(displayName: string) {
  const roomId = route.params.id as string
  await signaling.connect(roomId)

  signaling.on('joined', (payload) => {
    roomStore.setLocalParticipant(payload.participant_id, displayName)
    roomStore.setRoom(roomId, '')
    payload.participants.forEach((p: any) => {
      roomStore.addParticipant(p.id, p.display_name)
    })
    joined.value = true
  })

  signaling.on('participant_joined', (payload) => {
    roomStore.addParticipant(payload.participant_id, payload.display_name)
    setupPeerForParticipant(payload.participant_id)
  })

  signaling.on('participant_left', (payload) => {
    roomStore.removeParticipant(payload.participant_id)
    webrtc.closePeer(payload.participant_id)
  })

  signaling.on('offer', async (payload) => {
    const answer = await webrtc.handleOffer(payload.from, payload.sdp)
    signaling.send('answer', { sdp: answer.sdp, target: payload.from })
  })

  signaling.on('answer', async (payload) => {
    await webrtc.handleAnswer(payload.from, payload.sdp)
  })

  signaling.on('ice_candidate', async (payload) => {
    await webrtc.addIceCandidate(payload.from, {
      candidate: payload.candidate,
      sdpMid: payload.sdpMid,
      sdpMLineIndex: payload.sdpMLineIndex,
    })
  })

  // ─── Server-pushed quality events (close the loop) ─────────────
  signaling.on('layer_switched', (payload) => {
    const { participant_id, track_id, layer, layer_info } = payload
    // Update stats store with new layer info
    statsStore.updateStream({
      trackId: track_id,
      kind: 'video',
      direction: 'inbound',
      bitrate: 0,
      packetLoss: 0,
      jitter: 0,
      rtt: 0,
      resolution: layer_info
        ? { width: layer_info.width, height: layer_info.height }
        : undefined,
      fps: 0,
      timestamp: Date.now(),
    })
    // Server told us which layer subscribers are getting — adjust our sender accordingly
    // Deactivate encodings above the decided layer to save upstream bandwidth
    if (participant_id === roomStore.localParticipantId) {
      webrtc.setActiveLayer(participant_id, layer)
    }
  })

  signaling.on('quality_update', (payload) => {
    const { target_bitrate_bps, loss_pct, rtt_ms } = payload
    statsStore.updateStream({
      trackId: 'server-gcc',
      kind: 'video',
      direction: 'inbound',
      bitrate: target_bitrate_bps ?? 0,
      packetLoss: loss_pct ?? 0,
      jitter: 0,
      rtt: rtt_ms ?? 0,
      timestamp: Date.now(),
    })
  })

  signaling.send('join', { display_name: displayName })

  await mediaStore.initMedia()

  // Start client-side stats polling
  const statsPoller = useStats(
    () => webrtc.peerConnections.value.values().next().value,
    roomStore.localParticipantId ?? ''
  )
  statsPoller.start(1000)

  // Setup peers for existing participants
  roomStore.participants.forEach((_p: any, id: any) => {
    if (id !== roomStore.localParticipantId) {
      setupPeerForParticipant(id)
    }
  })
}

async function setupPeerForParticipant(participantId: string) {
  const pc = webrtc.createPeerConnection(participantId)

  pc.onicecandidate = (event) => {
    if (event.candidate) {
      signaling.send('ice_candidate', {
        candidate: event.candidate.candidate,
        sdpMid: event.candidate.sdpMid,
        sdpMLineIndex: event.candidate.sdpMLineIndex,
        target: participantId,
      })
    }
  }

  if (mediaStore.localStream) {
    webrtc.addLocalTracks(participantId, mediaStore.localStream)
  }

  const offer = await webrtc.createOffer(participantId)
  signaling.send('offer', { sdp: offer.sdp, target: participantId })
}

function handleLeave() {
  signaling.send('leave', {})
  signaling.disconnect()
  webrtc.closeAll()
  mediaStore.stopMedia()
  roomStore.reset()
  router.push('/')
}

onUnmounted(() => {
  signaling.disconnect()
  webrtc.closeAll()
  mediaStore.stopMedia()
})
</script>

<style scoped>
.room-view {
  height: 100vh;
  display: flex;
  flex-direction: column;
}
.main-area {
  flex: 1;
  display: flex;
  overflow: hidden;
}
.controls-bar {
  background: #16213e;
  padding: 12px;
  display: flex;
  justify-content: center;
}
</style>
