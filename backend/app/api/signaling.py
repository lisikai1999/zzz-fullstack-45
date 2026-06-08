from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import json
import logging
from ..sfu.room_manager import room_manager
from ..signaling.handler import SignalingHandler

logger = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/ws/signaling/{room_id}")
async def signaling_endpoint(websocket: WebSocket, room_id: str):
    await websocket.accept()

    room = room_manager.get_room(room_id)
    if not room:
        await websocket.send_json(
            {"type": "error", "payload": {"code": "ROOM_NOT_FOUND", "message": "Room does not exist"}}
        )
        await websocket.close()
        return

    handler = SignalingHandler(room_id, websocket)

    try:
        async for raw in websocket.iter_text():
            try:
                msg = json.loads(raw)
                await handler.handle_message(msg)
            except json.JSONDecodeError:
                await websocket.send_json(
                    {"type": "error", "payload": {"code": "INVALID_JSON", "message": "Malformed message"}}
                )
            except Exception as e:
                logger.exception(f"Error handling message: {e}")
                await websocket.send_json(
                    {"type": "error", "payload": {"code": "INTERNAL_ERROR", "message": str(e)}}
                )
    except WebSocketDisconnect:
        await handler.handle_disconnect()
