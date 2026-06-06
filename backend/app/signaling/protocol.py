from pydantic import BaseModel
from typing import Literal, Any


class SignalingMessage(BaseModel):
    type: Literal[
        "join",
        "offer",
        "answer",
        "ice_candidate",
        "subscribe",
        "unsubscribe",
        "layer_preference",
        "network_shape",
        "leave",
    ]
    payload: dict[str, Any] = {}


class ServerMessage(BaseModel):
    type: Literal[
        "joined",
        "participant_joined",
        "participant_left",
        "offer",
        "answer",
        "ice_candidate",
        "track_published",
        "track_unpublished",
        "quality_update",
        "layer_switched",
        "error",
    ]
    payload: dict[str, Any] = {}


class LayerInfo(BaseModel):
    rid: str
    width: int
    height: int
    max_bitrate: int
    max_fps: int = 30


class TrackPublishInfo(BaseModel):
    participant_id: str
    track_id: str
    kind: str
    layers: list[LayerInfo] = []
