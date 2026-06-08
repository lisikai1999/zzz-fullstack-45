<template>
  <div class="controls">
    <button @click="$emit('toggle-audio')" :class="{ off: !audioEnabled }">
      {{ audioEnabled ? '🎤' : '🔇' }}
    </button>
    <button @click="$emit('toggle-video')" :class="{ off: !videoEnabled }">
      {{ videoEnabled ? '📹' : '📷' }}
    </button>
    <button @click="$emit('toggle-dashboard')" class="secondary">📊 质量</button>
    <button @click="$emit('toggle-network-sim')" class="secondary">🌐 弱网</button>
    <button @click="$emit('leave')" class="danger">退出</button>
  </div>
</template>

<script setup lang="ts">
defineProps<{ audioEnabled: boolean; videoEnabled: boolean }>()
defineEmits(['toggle-audio', 'toggle-video', 'toggle-dashboard', 'toggle-network-sim', 'leave'])
</script>

<style scoped>
.controls {
  display: flex;
  gap: 12px;
  align-items: center;
}
button {
  padding: 10px 16px;
  border: none;
  border-radius: 8px;
  background: #2a3a5a;
  color: #eee;
  font-size: 14px;
  cursor: pointer;
  transition: background 0.2s;
}
button:hover { background: #3a4a6a; }
button.off { background: #e53e3e; }
button.secondary { background: #1a3a5c; }
button.danger { background: #c0392b; }
button.danger:hover { background: #e74c3c; }
</style>
