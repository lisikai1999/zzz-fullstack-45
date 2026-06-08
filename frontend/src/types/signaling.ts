export interface SignalingMessage {
  type: string
  payload: Record<string, any>
}

export interface JoinPayload {
  display_name: string
}

export interface OfferPayload {
  sdp: string
  from?: string
  target?: string
}

export interface AnswerPayload {
  sdp: string
  from?: string
  target?: string
}

export interface IceCandidatePayload {
  candidate: string
  sdpMid: string | null
  sdpMLineIndex: number | null
  from?: string
  target?: string
}

export interface SubscribePayload {
  participant_id: string
  track_kind: 'audio' | 'video'
}

export interface LayerPreferencePayload {
  participant_id: string
  preferred_layer: 0 | 1 | 2
}

export interface NetworkShapePayload {
  bandwidth_kbps: number
  loss_pct: number
  delay_ms: number
  enabled: boolean
}

export interface JoinedPayload {
  participant_id: string
  participants: Array<{ id: string; display_name: string }>
}

export interface TrackPublishedPayload {
  participant_id: string
  track_id: string
  kind: string
  layers: Array<{ rid: string; width: number; height: number; max_bitrate: number }>
}
