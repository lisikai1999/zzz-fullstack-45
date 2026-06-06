import type { NetworkShapePayload } from '../types/signaling'

export class NetworkShaper {
  private sender: RTCRtpSender | null = null

  attach(sender: RTCRtpSender) {
    this.sender = sender
  }

  async apply(config: NetworkShapePayload) {
    if (!this.sender) return

    const params = this.sender.getParameters()
    if (!params.encodings || params.encodings.length === 0) return

    if (config.enabled) {
      const maxBitrate = config.bandwidth_kbps * 1000
      params.encodings.forEach(enc => {
        enc.maxBitrate = maxBitrate
      })
    } else {
      params.encodings.forEach(enc => {
        delete enc.maxBitrate
      })
    }

    await this.sender.setParameters(params)
  }

  detach() {
    this.sender = null
  }
}
