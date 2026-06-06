from __future__ import annotations
import asyncio
import uuid
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import WebSocket

logger = logging.getLogger(__name__)


@dataclass
class Participant:
    id: str
    display_name: str
    ws: "WebSocket"
    published_tracks: dict[str, dict] = field(default_factory=dict)


@dataclass
class Room:
    id: str
    name: str
    max_participants: int = 10
    participants: dict[str, Participant] = field(default_factory=dict)

    @property
    def is_full(self) -> bool:
        return len(self.participants) >= self.max_participants


class RoomManager:
    def __init__(self):
        self._rooms: dict[str, Room] = {}

    def create_room(self, name: str, max_participants: int = 10) -> Room:
        room_id = str(uuid.uuid4())
        room = Room(id=room_id, name=name, max_participants=max_participants)
        self._rooms[room_id] = room
        logger.info(f"Room created: {room_id} ({name})")
        return room

    def get_room(self, room_id: str) -> Room | None:
        return self._rooms.get(room_id)

    def list_rooms(self) -> list[Room]:
        return list(self._rooms.values())

    def close_room(self, room_id: str) -> bool:
        if room_id in self._rooms:
            del self._rooms[room_id]
            logger.info(f"Room closed: {room_id}")
            return True
        return False

    async def add_participant(
        self, room_id: str, display_name: str, ws: "WebSocket"
    ) -> Participant | None:
        room = self._rooms.get(room_id)
        if not room or room.is_full:
            return None
        participant_id = str(uuid.uuid4())
        participant = Participant(id=participant_id, display_name=display_name, ws=ws)
        room.participants[participant_id] = participant
        logger.info(
            f"Participant {participant_id} ({display_name}) joined room {room_id}"
        )
        return participant

    async def remove_participant(self, room_id: str, participant_id: str):
        room = self._rooms.get(room_id)
        if room and participant_id in room.participants:
            del room.participants[participant_id]
            logger.info(f"Participant {participant_id} left room {room_id}")
            if not room.participants:
                self.close_room(room_id)

    async def broadcast(
        self, room_id: str, message: dict, exclude: str | None = None
    ):
        room = self._rooms.get(room_id)
        if not room:
            return
        for pid, participant in room.participants.items():
            if pid == exclude:
                continue
            try:
                await participant.ws.send_json(message)
            except Exception:
                logger.warning(f"Failed to send to participant {pid}")


room_manager = RoomManager()
