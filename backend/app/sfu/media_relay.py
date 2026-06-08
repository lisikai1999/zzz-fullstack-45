from __future__ import annotations
import asyncio
import logging
from aiortc import MediaStreamTrack
from aiortc.contrib.media import MediaRelay

logger = logging.getLogger(__name__)


class ForwardingTrack(MediaStreamTrack):
    """A track that forwards frames from a source track with optional quality shaping."""

    def __init__(self, source: MediaStreamTrack, kind: str):
        super().__init__()
        self.kind = kind
        self._source = source
        self._running = True

    async def recv(self):
        if not self._running:
            raise Exception("Track stopped")
        frame = await self._source.recv()
        return frame

    def stop(self):
        self._running = False
        super().stop()


class MediaRelayManager:
    """Manages media relays for selective forwarding."""

    def __init__(self):
        self._relay = MediaRelay()
        self._relays: dict[str, MediaStreamTrack] = {}

    def create_relay(self, track_id: str, source: MediaStreamTrack) -> MediaStreamTrack:
        relay_track = self._relay.subscribe(source)
        self._relays[track_id] = relay_track
        return relay_track

    def get_relay(self, track_id: str) -> MediaStreamTrack | None:
        return self._relays.get(track_id)

    def remove_relay(self, track_id: str):
        track = self._relays.pop(track_id, None)
        if track:
            track.stop()

    def remove_all_for_participant(self, participant_id: str, track_ids: list[str]):
        for tid in track_ids:
            self.remove_relay(tid)


media_relay_manager = MediaRelayManager()
