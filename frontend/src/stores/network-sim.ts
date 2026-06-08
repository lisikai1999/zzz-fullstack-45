import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { NetworkShapePayload } from '../types/signaling'

export interface NetworkPreset {
  name: string
  bandwidth_kbps: number
  loss_pct: number
  delay_ms: number
}

export const PRESETS: NetworkPreset[] = [
  { name: 'Good WiFi', bandwidth_kbps: 5000, loss_pct: 0, delay_ms: 10 },
  { name: 'Average 4G', bandwidth_kbps: 2000, loss_pct: 2, delay_ms: 50 },
  { name: 'Poor 3G', bandwidth_kbps: 500, loss_pct: 5, delay_ms: 150 },
  { name: 'Satellite', bandwidth_kbps: 1000, loss_pct: 3, delay_ms: 600 },
  { name: 'Terrible', bandwidth_kbps: 200, loss_pct: 15, delay_ms: 300 },
]

export const useNetworkSimStore = defineStore('network-sim', () => {
  const enabled = ref(false)
  const bandwidthKbps = ref(5000)
  const lossPct = ref(0)
  const delayMs = ref(0)

  const config = computed<NetworkShapePayload>(() => ({
    bandwidth_kbps: bandwidthKbps.value,
    loss_pct: lossPct.value,
    delay_ms: delayMs.value,
    enabled: enabled.value,
  }))

  function applyPreset(preset: NetworkPreset) {
    bandwidthKbps.value = preset.bandwidth_kbps
    lossPct.value = preset.loss_pct
    delayMs.value = preset.delay_ms
    enabled.value = true
  }

  function disable() {
    enabled.value = false
  }

  function reset() {
    enabled.value = false
    bandwidthKbps.value = 5000
    lossPct.value = 0
    delayMs.value = 0
  }

  return { enabled, bandwidthKbps, lossPct, delayMs, config, applyPreset, disable, reset }
})
