from __future__ import annotations
import time
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class StreamStats:
    participant_id: str
    track_id: str
    direction: str
    kind: str
    bitrate_bps: int = 0
    packet_loss_pct: float = 0.0
    jitter_ms: float = 0.0
    rtt_ms: float = 0.0
    packets_received: int = 0
    packets_lost: int = 0
    last_update: float = field(default_factory=time.monotonic)


class StatsCollector:
    """Aggregates RTCP stats from all peers."""

    def __init__(self):
        self._stats: dict[str, StreamStats] = {}

    def update_from_rtcp(
        self,
        participant_id: str,
        track_id: str,
        direction: str,
        kind: str,
        fraction_lost: float,
        jitter: float,
        rtt_ms: float,
        packets_received: int = 0,
        packets_lost: int = 0,
    ):
        key = f"{participant_id}:{track_id}:{direction}"
        if key not in self._stats:
            self._stats[key] = StreamStats(
                participant_id=participant_id,
                track_id=track_id,
                direction=direction,
                kind=kind,
            )

        stats = self._stats[key]
        stats.packet_loss_pct = fraction_lost * 100
        stats.jitter_ms = jitter
        stats.rtt_ms = rtt_ms
        stats.packets_received = packets_received
        stats.packets_lost = packets_lost
        stats.last_update = time.monotonic()

    def update_bitrate(self, participant_id: str, track_id: str, direction: str, bitrate_bps: int):
        key = f"{participant_id}:{track_id}:{direction}"
        if key in self._stats:
            self._stats[key].bitrate_bps = bitrate_bps

    def get_stats_for_participant(self, participant_id: str) -> list[StreamStats]:
        return [s for s in self._stats.values() if s.participant_id == participant_id]

    def get_all_stats(self) -> list[StreamStats]:
        return list(self._stats.values())

    def remove_participant(self, participant_id: str):
        keys_to_remove = [
            k for k, v in self._stats.items() if v.participant_id == participant_id
        ]
        for k in keys_to_remove:
            del self._stats[k]

    def get_loss_and_rtt(self, participant_id: str) -> tuple[float, float]:
        """Average loss and RTT across all receiving streams for a participant."""
        stats = [
            s for s in self._stats.values()
            if s.participant_id == participant_id and s.direction == "recv"
        ]
        if not stats:
            return 0.0, 0.0
        avg_loss = sum(s.packet_loss_pct for s in stats) / len(stats)
        avg_rtt = sum(s.rtt_ms for s in stats) / len(stats)
        return avg_loss / 100, avg_rtt


stats_collector = StatsCollector()
