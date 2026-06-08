import { ref, onUnmounted } from 'vue'
import type { SignalingMessage } from '../types/signaling'

export function useSignaling() {
  const ws = ref<WebSocket | null>(null)
  const connected = ref(false)
  const handlers = new Map<string, Array<(payload: any) => void>>()

  function connect(roomId: string): Promise<void> {
    return new Promise((resolve, reject) => {
      const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
      const url = `${protocol}//${location.host}/ws/signaling/${roomId}`
      ws.value = new WebSocket(url)

      ws.value.onopen = () => {
        connected.value = true
        resolve()
      }

      ws.value.onerror = (e) => {
        reject(e)
      }

      ws.value.onclose = () => {
        connected.value = false
      }

      ws.value.onmessage = (event) => {
        try {
          const msg: SignalingMessage = JSON.parse(event.data)
          const typeHandlers = handlers.get(msg.type)
          if (typeHandlers) {
            typeHandlers.forEach(h => h(msg.payload))
          }
        } catch {
          console.warn('Failed to parse signaling message')
        }
      }
    })
  }

  function send(type: string, payload: Record<string, any> = {}) {
    if (ws.value?.readyState === WebSocket.OPEN) {
      ws.value.send(JSON.stringify({ type, payload }))
    }
  }

  function on(type: string, handler: (payload: any) => void) {
    if (!handlers.has(type)) {
      handlers.set(type, [])
    }
    handlers.get(type)!.push(handler)
  }

  function off(type: string, handler: (payload: any) => void) {
    const typeHandlers = handlers.get(type)
    if (typeHandlers) {
      const idx = typeHandlers.indexOf(handler)
      if (idx !== -1) typeHandlers.splice(idx, 1)
    }
  }

  function disconnect() {
    ws.value?.close()
    ws.value = null
    connected.value = false
  }

  onUnmounted(() => disconnect())

  return { connected, connect, send, on, off, disconnect }
}
