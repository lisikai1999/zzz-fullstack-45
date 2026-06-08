from fastapi import APIRouter, HTTPException
from ..models.room import RoomCreate, RoomInfo, RoomDetail, ParticipantInfo
from ..sfu.room_manager import room_manager
from ..database import get_db
import uuid
from datetime import datetime

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


@router.post("", response_model=RoomInfo)
async def create_room(body: RoomCreate):
    room = room_manager.create_room(body.name, body.max_participants)
    db = await get_db()
    await db.execute(
        "INSERT INTO rooms (id, name, max_participants) VALUES (?, ?, ?)",
        (room.id, room.name, room.max_participants),
    )
    await db.commit()
    return RoomInfo(
        id=room.id,
        name=room.name,
        is_active=True,
        participant_count=0,
        max_participants=room.max_participants,
    )


@router.get("", response_model=list[RoomInfo])
async def list_rooms():
    rooms = room_manager.list_rooms()
    return [
        RoomInfo(
            id=r.id,
            name=r.name,
            is_active=True,
            participant_count=len(r.participants),
            max_participants=r.max_participants,
        )
        for r in rooms
    ]


@router.get("/{room_id}", response_model=RoomDetail)
async def get_room(room_id: str):
    room = room_manager.get_room(room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    participants = [
        ParticipantInfo(id=p.id, display_name=p.display_name, is_active=True)
        for p in room.participants.values()
    ]
    return RoomDetail(
        id=room.id,
        name=room.name,
        is_active=True,
        participant_count=len(participants),
        max_participants=room.max_participants,
        participants=participants,
    )


@router.delete("/{room_id}")
async def close_room(room_id: str):
    if not room_manager.close_room(room_id):
        raise HTTPException(status_code=404, detail="Room not found")
    db = await get_db()
    await db.execute(
        "UPDATE rooms SET is_active = 0, closed_at = ? WHERE id = ?",
        (datetime.utcnow().isoformat(), room_id),
    )
    await db.commit()
    return {"status": "closed"}
