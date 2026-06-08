from pydantic import BaseModel


class QualitySnapshot(BaseModel):
    participant_id: str
    direction: str
    track_kind: str
    bitrate_bps: int = 0
    packet_loss_pct: float = 0.0
    jitter_ms: float = 0.0
    rtt_ms: float = 0.0
    resolution_width: int = 0
    resolution_height: int = 0
    fps: int = 0
    active_layer: int = 0
