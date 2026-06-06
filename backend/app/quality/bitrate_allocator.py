from __future__ import annotations
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class StreamInfo:
    id: str
    participant_id: str
    kind: str
    priority: int = 1


class BitrateAllocator:
    """Distributes available bandwidth across multiple subscribed streams."""

    AUDIO_BITRATE_BPS: int = 48_000
    MIN_VIDEO_BITRATE_BPS: int = 80_000

    def allocate(
        self,
        total_bandwidth_bps: int,
        streams: list[StreamInfo],
        active_speaker_id: str | None = None,
    ) -> dict[str, int]:
        allocations: dict[str, int] = {}
        remaining = total_bandwidth_bps

        audio_streams = [s for s in streams if s.kind == "audio"]
        video_streams = [s for s in streams if s.kind == "video"]

        for stream in audio_streams:
            alloc = min(self.AUDIO_BITRATE_BPS, remaining)
            allocations[stream.id] = alloc
            remaining -= alloc

        if remaining <= 0 or not video_streams:
            return allocations

        active_video = [
            s for s in video_streams if s.participant_id == active_speaker_id
        ]
        other_video = [
            s for s in video_streams if s.participant_id != active_speaker_id
        ]

        if active_video and other_video:
            active_budget = int(remaining * 0.6)
            other_budget = remaining - active_budget
        elif active_video:
            active_budget = remaining
            other_budget = 0
        else:
            active_budget = 0
            other_budget = remaining

        for stream in active_video:
            allocations[stream.id] = active_budget

        if other_video:
            per_stream = other_budget // len(other_video)
            for stream in other_video:
                if per_stream >= self.MIN_VIDEO_BITRATE_BPS:
                    allocations[stream.id] = per_stream
                else:
                    allocations[stream.id] = 0

        return allocations
