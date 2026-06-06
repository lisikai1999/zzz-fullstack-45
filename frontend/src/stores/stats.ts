import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { StreamStats } from '../types/stats'

export const useStatsStore = defineStore('stats', () => {
  const streams = ref<Map<string, StreamStats>>(new Map())
  const history = ref<Map<string, StreamStats[]>>(new Map())
  const maxHistoryLength = 60

  const allStreams = computed(() => Array.from(streams.value.values()))

  function updateStream(stats: StreamStats) {
    const key = `${stats.trackId}-${stats.direction}`
    streams.value.set(key, stats)

    if (!history.value.has(key)) {
      history.value.set(key, [])
    }
    const hist = history.value.get(key)!
    hist.push(stats)
    if (hist.length > maxHistoryLength) {
      hist.shift()
    }
  }

  function getHistory(trackId: string, direction: string): StreamStats[] {
    return history.value.get(`${trackId}-${direction}`) ?? []
  }

  function reset() {
    streams.value.clear()
    history.value.clear()
  }

  return { streams, history, allStreams, updateStream, getHistory, reset }
})
