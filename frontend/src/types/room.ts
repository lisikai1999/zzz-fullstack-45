export interface Participant {
  id: string
  displayName: string
  audioTrack?: MediaStreamTrack
  videoTrack?: MediaStreamTrack
  stream?: MediaStream
}

export interface RoomInfo {
  id: string
  name: string
  participantCount: number
  maxParticipants: number
}
