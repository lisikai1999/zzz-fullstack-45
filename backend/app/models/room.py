from pydantic import BaseModel, Field
from datetime import datetime
import uuid


class RoomCreate(BaseModel):
    name: str
    max_participants: int = 10


class RoomInfo(BaseModel):
    id: str
    name: str
    created_at: datetime | None = None
    is_active: bool = True
    participant_count: int = 0
    max_participants: int = 10


class ParticipantInfo(BaseModel):
    id: str
    display_name: str
    joined_at: datetime | None = None
    is_active: bool = True


class RoomDetail(RoomInfo):
    participants: list[ParticipantInfo] = []
