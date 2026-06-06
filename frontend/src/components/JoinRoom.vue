<template>
  <div class="join-room">
    <h2>加入会议</h2>
    <input v-model="displayName" placeholder="你的名称" @keyup.enter="join" />
    <button @click="join" :disabled="!displayName.trim()">加入</button>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'

const emit = defineEmits<{ (e: 'join', name: string): void }>()
const displayName = ref('')

function join() {
  if (displayName.value.trim()) {
    emit('join', displayName.value.trim())
  }
}
</script>

<style scoped>
.join-room {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100vh;
  gap: 16px;
}
.join-room h2 {
  color: #4fc3f7;
}
.join-room input {
  padding: 12px 20px;
  border: 1px solid #333;
  border-radius: 8px;
  background: #0f3460;
  color: #eee;
  font-size: 16px;
  width: 280px;
}
.join-room button {
  padding: 12px 32px;
  border: none;
  border-radius: 8px;
  background: #4fc3f7;
  color: #111;
  font-size: 16px;
  font-weight: bold;
  cursor: pointer;
}
.join-room button:disabled {
  opacity: 0.5;
}
</style>
