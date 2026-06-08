<template>
  <div class="home">
    <h1>WebRTC SFU 会议</h1>
    <div class="create-room">
      <h2>创建房间</h2>
      <input v-model="newRoomName" placeholder="房间名称" @keyup.enter="createRoom" />
      <button @click="createRoom" :disabled="!newRoomName.trim()">创建</button>
    </div>
    <div class="room-list" v-if="rooms.length">
      <h2>活跃房间</h2>
      <div class="room-card" v-for="room in rooms" :key="room.id" @click="joinRoom(room.id)">
        <span class="room-name">{{ room.name }}</span>
        <span class="room-count">{{ room.participantCount }}/{{ room.maxParticipants }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import type { RoomInfo } from '../types/room'

const router = useRouter()
const newRoomName = ref('')
const rooms = ref<RoomInfo[]>([])

async function fetchRooms() {
  const res = await fetch('/api/rooms')
  const data = await res.json()
  rooms.value = data.map((r: any) => ({
    id: r.id,
    name: r.name,
    participantCount: r.participant_count,
    maxParticipants: r.max_participants,
  }))
}

async function createRoom() {
  if (!newRoomName.value.trim()) return
  const res = await fetch('/api/rooms', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: newRoomName.value.trim() }),
  })
  const room = await res.json()
  router.push(`/room/${room.id}`)
}

function joinRoom(id: string) {
  router.push(`/room/${id}`)
}

onMounted(fetchRooms)
</script>

<style scoped>
.home {
  max-width: 600px;
  margin: 0 auto;
  padding: 40px 20px;
}
h1 {
  text-align: center;
  margin-bottom: 40px;
  color: #4fc3f7;
}
.create-room {
  background: #16213e;
  padding: 24px;
  border-radius: 12px;
  margin-bottom: 32px;
}
.create-room h2 {
  margin-bottom: 16px;
  font-size: 18px;
}
.create-room input {
  width: 70%;
  padding: 10px 16px;
  border: 1px solid #333;
  border-radius: 6px;
  background: #0f3460;
  color: #eee;
  font-size: 14px;
}
.create-room button {
  padding: 10px 20px;
  margin-left: 8px;
  border: none;
  border-radius: 6px;
  background: #4fc3f7;
  color: #111;
  font-weight: bold;
  cursor: pointer;
}
.create-room button:disabled {
  opacity: 0.5;
  cursor: default;
}
.room-list h2 {
  margin-bottom: 16px;
  font-size: 18px;
}
.room-card {
  background: #16213e;
  padding: 16px 20px;
  border-radius: 8px;
  margin-bottom: 8px;
  cursor: pointer;
  display: flex;
  justify-content: space-between;
  transition: background 0.2s;
}
.room-card:hover {
  background: #1a3a5c;
}
.room-count {
  color: #999;
  font-size: 14px;
}
</style>
