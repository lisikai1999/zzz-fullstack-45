import type { SignalingMessage } from '../types/signaling'

export class SignalingService {
  private ws: WebSocket | null = null
  private handlers = new Map<string, Array<(payload: any) => void>>()
  private reconnectAttempts = 0
  private maxReconnectAttempts = 5

  connect(url: string): Promise<void> {
    return new Promise((resolve, reject) => {
      this.ws = new WebSocket(url)
      this.ws.onopen = () => {
        this.reconnectAttempts = 0
        resolve()
      }
      this.ws.onerror = reject
      this.ws.onmessage = (event) => {
        const msg: SignalingMessage = JSON.parse(event.data)
        this.handlers.get(msg.type)?.forEach(h => h(msg.payload))
      }
      this.ws.onclose = () => {
        if (this.reconnectAttempts < this.maxReconnectAttempts) {
          this.reconnectAttempts++
          setTimeout(() => this.connect(url), 1000 * this.reconnectAttempts)
        }
      }
    })
  }

  send(type: string, payload: Record<string, any> = {}) {
    this.ws?.send(JSON.stringify({ type, payload }))
  }

  on(type: string, handler: (payload: any) => void) {
    if (!this.handlers.has(type)) this.handlers.set(type, [])
    this.handlers.get(type)!.push(handler)
  }

  disconnect() {
    this.maxReconnectAttempts = 0
    this.ws?.close()
    this.ws = null
  }
}
