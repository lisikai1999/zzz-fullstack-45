<template>
  <div class="network-sim-panel">
    <div class="panel-header">
      <h3>弱网模拟</h3>
      <button class="close" @click="$emit('close')">×</button>
    </div>

    <div class="toggle">
      <label>
        <input type="checkbox" v-model="networkSim.enabled" />
        启用模拟
      </label>
    </div>

    <div class="presets">
      <button
        v-for="preset in PRESETS"
        :key="preset.name"
        @click="networkSim.applyPreset(preset)"
        class="preset-btn"
      >
        {{ preset.name }}
      </button>
    </div>

    <div class="sliders">
      <div class="slider-group">
        <label>带宽限制: {{ networkSim.bandwidthKbps }} kbps</label>
        <input
          type="range"
          v-model.number="networkSim.bandwidthKbps"
          min="50"
          max="5000"
          step="50"
        />
      </div>
      <div class="slider-group">
        <label>丢包率: {{ networkSim.lossPct }}%</label>
        <input
          type="range"
          v-model.number="networkSim.lossPct"
          min="0"
          max="30"
          step="1"
        />
      </div>
      <div class="slider-group">
        <label>延迟: {{ networkSim.delayMs }}ms</label>
        <input
          type="range"
          v-model.number="networkSim.delayMs"
          min="0"
          max="500"
          step="10"
        />
      </div>
    </div>

    <div class="status" :class="{ active: networkSim.enabled }">
      {{ networkSim.enabled ? '模拟已启用' : '模拟已停用' }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { watch } from 'vue'
import { useNetworkSimStore, PRESETS } from '../stores/network-sim'

const networkSim = useNetworkSimStore()

const props = defineProps<{ sendSignaling: (type: string, payload: any) => void }>()
const emit = defineEmits(['close'])

watch(
  () => networkSim.config,
  (config) => {
    props.sendSignaling('network_shape', config)
  },
  { deep: true }
)
</script>

<style scoped>
.network-sim-panel {
  position: fixed;
  right: 0;
  top: 0;
  bottom: 60px;
  width: 320px;
  background: #16213e;
  padding: 20px;
  border-left: 1px solid #333;
  z-index: 100;
  overflow-y: auto;
}
.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
h3 {
  color: #4fc3f7;
  font-size: 16px;
}
.close {
  background: none;
  border: none;
  color: #999;
  font-size: 24px;
  cursor: pointer;
}
.toggle {
  margin-bottom: 16px;
}
.toggle label {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.presets {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 20px;
}
.preset-btn {
  padding: 6px 12px;
  border: 1px solid #4fc3f7;
  border-radius: 16px;
  background: transparent;
  color: #4fc3f7;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}
.preset-btn:hover {
  background: #4fc3f7;
  color: #111;
}
.sliders {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.slider-group label {
  display: block;
  font-size: 13px;
  color: #ccc;
  margin-bottom: 6px;
}
.slider-group input[type="range"] {
  width: 100%;
  accent-color: #4fc3f7;
}
.status {
  margin-top: 20px;
  padding: 10px;
  border-radius: 8px;
  text-align: center;
  font-size: 13px;
  background: #1a1a2e;
  color: #666;
}
.status.active {
  background: #1b3a2a;
  color: #4caf50;
}
</style>
