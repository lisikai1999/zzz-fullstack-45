from fastapi import APIRouter, HTTPException
from ..sfu.room_manager import room_manager

router = APIRouter(prefix="/api/rooms/{room_id}/stats", tags=["stats"])


@router.get("")
async def get_room_stats(room_id: str):
    room = room_manager.get_room(room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    return {
        "room_id": room_id,
        "participant_count": len(room.participants),
        "participants": [
            {"id": p.id, "display_name": p.display_name}
            for p in room.participants.values()
        ],
    }
