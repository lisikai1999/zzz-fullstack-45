"""
PeerConnection management with real RTCP stats extraction.

Hooks into aiortc's RTCPeerConnection to:
1. Extract RTCP Receiver Report stats (loss, jitter, RTT)
2. Feed them into the adaptive quality loop
3. Track inter-frame timing for GCC delay-based estimation
4. Manage published tracks with simulcast layer metadata
"""
from __future__ import annotations
import asyncio
import time
import logging
from dataclasses import dataclass, field
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCIceCandidate
from aiortc.contrib.media import MediaRelay

from ..config import settings

logger = logging.getLogger(__name__)

media_relay = MediaRelay()


@dataclass
class TrackInfo:
    track_id: str
    kind: str
    layer: str
    track: object
    relay_track: object = None


@dataclass
class SimulcastGroup:
    """Tracks belonging to the same simulcast group (low/mid/high)."""
    participant_id: str
    group_id: str
    kind: str
    layers: dict[str, TrackInfo] = field(default_factory=dict)


@dataclass
class PeerState:
    participant_id: str
    pc: RTCPeerConnection
    published_tracks: dict[str, TrackInfo] = field(default_factory=dict)
    simulcast_groups: dict[str, SimulcastGroup] = field(default_factory=dict)
    subscriptions: dict[str, list[str]] = field(default_factory=dict)
    _stats_task: asyncio.Task | None = None


class RTCPStatsExtractor:
    """
    Periodically polls aiortc getStats() and extracts RTCP receiver report data.
    Feeds real metrics into the adaptive quality loop.
    """

    POLL_INTERVAL_S = 1.0

    def __init__(self, participant_id: str, pc: RTCPeerConnection):
        self._participant_id = participant_id
        self._pc = pc
        self._task: asyncio.Task | None = None
        self._on_stats_callback: callable | None = None
        self._prev_packets_received: dict[str, int] = {}
        self._prev_packets_lost: dict[str, int] = {}
        self._prev_bytes_received: dict[str, int] = {}
        self._prev_timestamp: dict[str, float] = {}

    def start(self, on_stats: callable):
        """Start periodic stats extraction. on_stats(loss, rtt, jitter, bitrate)"""
        self._on_stats_callback = on_stats
        self._task = asyncio.create_task(self._poll_loop())

    def stop(self):
        if self._task:
            self._task.cancel()
            self._task = None

    async def _poll_loop(self):
        try:
            while True:
                await asyncio.sleep(self.POLL_INTERVAL_S)
                await self._extract_stats()
        except asyncio.CancelledError:
            pass

    async def _extract_stats(self):
        try:
            stats = await self._pc.getStats()
        except Exception:
            return

        for report in stats.values():
            report_type = getattr(report, "type", None) or report.get("type", "")

            if report_type == "inbound-rtp":
                await self._process_inbound_rtp(report)

            elif report_type == "remote-inbound-rtp":
                await self._process_remote_inbound(report)

    async def _process_inbound_rtp(self, report):
        """Extract loss and jitter from inbound RTP stats."""
        ssrc = str(getattr(report, "ssrc", ""))
        if not ssrc:
            return

        packets_received = getattr(report, "packetsReceived", 0)
        packets_lost = getattr(report, "packetsLost", 0)
        jitter = getattr(report, "jitter", 0.0)
        timestamp = getattr(report, "timestamp", time.time())
        bytes_received = getattr(report, "bytesReceived", 0)

        # Compute delta-based loss rate
        prev_recv = self._prev_packets_received.get(ssrc, 0)
        prev_lost = self._prev_packets_lost.get(ssrc, 0)
        prev_bytes = self._prev_bytes_received.get(ssrc, 0)
        prev_ts = self._prev_timestamp.get(ssrc, timestamp)

        delta_recv = packets_received - prev_recv
        delta_lost = packets_lost - prev_lost
        delta_bytes = bytes_received - prev_bytes
        delta_time = max(timestamp - prev_ts, 0.001)

        total_delta = delta_recv + delta_lost
        fraction_lost = delta_lost / total_delta if total_delta > 0 else 0.0
        bitrate_bps = int((delta_bytes * 8) / delta_time)
        jitter_ms = jitter * 1000 if jitter < 1 else jitter

        self._prev_packets_received[ssrc] = packets_received
        self._prev_packets_lost[ssrc] = packets_lost
        self._prev_bytes_received[ssrc] = bytes_received
        self._prev_timestamp[ssrc] = timestamp

        if self._on_stats_callback and delta_recv > 0:
            await self._on_stats_callback(
                fraction_lost=fraction_lost,
                rtt_ms=0.0,  # RTT comes from remote-inbound-rtp
                jitter_ms=jitter_ms,
                bitrate_bps=bitrate_bps,
            )

    async def _process_remote_inbound(self, report):
        """Extract RTT from remote inbound RTP stats (sender's view of receiver)."""
        rtt = getattr(report, "roundTripTime", None)
        if rtt is not None and self._on_stats_callback:
            await self._on_stats_callback(
                fraction_lost=0.0,
                rtt_ms=rtt * 1000,
                jitter_ms=0.0,
                bitrate_bps=0,
            )


class PeerConnectionManager:
    def __init__(self):
        self._peers: dict[str, PeerState] = {}
        self._stats_extractors: dict[str, RTCPStatsExtractor] = {}
        self._on_track_callback: callable | None = None
        self._on_stats_callback: callable | None = None

    def set_on_track_callback(self, callback: callable):
        """Set callback for when a new track is published: callback(participant_id, track_info)"""
        self._on_track_callback = callback

    def set_on_stats_callback(self, callback: callable):
        """Set callback for RTCP stats: callback(participant_id, loss, rtt, jitter, bitrate)"""
        self._on_stats_callback = callback

    async def create_peer(self, participant_id: str) -> PeerState:
        pc = RTCPeerConnection(
            configuration={"iceServers": settings.ice_servers}
        )
        state = PeerState(participant_id=participant_id, pc=pc)
        self._peers[participant_id] = state

        @pc.on("connectionstatechange")
        async def on_connection_state():
            logger.info(
                f"Peer {participant_id} connection state: {pc.connectionState}"
            )
            if pc.connectionState == "connected":
                self._start_stats_extraction(participant_id, pc)
            elif pc.connectionState in ("failed", "closed"):
                self._stop_stats_extraction(participant_id)
                await self.remove_peer(participant_id)

        @pc.on("track")
        def on_track(track):
            logger.info(
                f"Track received from {participant_id}: {track.kind} ({track.id})"
            )
            relay_track = media_relay.subscribe(track)
            track_info = TrackInfo(
                track_id=track.id,
                kind=track.kind,
                layer="high",
                track=track,
                relay_track=relay_track,
            )
            state.published_tracks[track.id] = track_info

            if self._on_track_callback:
                asyncio.ensure_future(
                    self._on_track_callback(participant_id, track_info)
                )

        return state

    def _start_stats_extraction(self, participant_id: str, pc: RTCPeerConnection):
        extractor = RTCPStatsExtractor(participant_id, pc)

        async def on_stats(fraction_lost: float, rtt_ms: float, jitter_ms: float, bitrate_bps: int):
            if self._on_stats_callback:
                await self._on_stats_callback(
                    participant_id, fraction_lost, rtt_ms, jitter_ms, bitrate_bps
                )

        extractor.start(on_stats)
        self._stats_extractors[participant_id] = extractor

    def _stop_stats_extraction(self, participant_id: str):
        extractor = self._stats_extractors.pop(participant_id, None)
        if extractor:
            extractor.stop()

    def get_peer(self, participant_id: str) -> PeerState | None:
        return self._peers.get(participant_id)

    async def remove_peer(self, participant_id: str):
        self._stop_stats_extraction(participant_id)
        state = self._peers.pop(participant_id, None)
        if state:
            await state.pc.close()
            logger.info(f"Peer {participant_id} removed")

    async def handle_offer(self, participant_id: str, sdp: str) -> str | None:
        state = self._peers.get(participant_id)
        if not state:
            return None
        offer = RTCSessionDescription(sdp=sdp, type="offer")
        await state.pc.setRemoteDescription(offer)
        answer = await state.pc.createAnswer()
        await state.pc.setLocalDescription(answer)
        return state.pc.localDescription.sdp

    async def handle_answer(self, participant_id: str, sdp: str):
        state = self._peers.get(participant_id)
        if not state:
            return
        answer = RTCSessionDescription(sdp=sdp, type="answer")
        await state.pc.setRemoteDescription(answer)

    async def add_ice_candidate(self, participant_id: str, candidate_data: dict):
        state = self._peers.get(participant_id)
        if not state:
            return
        candidate = RTCIceCandidate(
            sdpMid=candidate_data.get("sdpMid"),
            sdpMLineIndex=candidate_data.get("sdpMLineIndex"),
            candidate=candidate_data.get("candidate", ""),
        )
        await state.pc.addIceCandidate(candidate)

    def get_published_tracks(self, participant_id: str) -> dict[str, TrackInfo]:
        state = self._peers.get(participant_id)
        return state.published_tracks if state else {}

    def register_simulcast_group(
        self, participant_id: str, group_id: str, kind: str, layer: str, track_id: str
    ):
        """Register a track as part of a simulcast group."""
        state = self._peers.get(participant_id)
        if not state:
            return
        if group_id not in state.simulcast_groups:
            state.simulcast_groups[group_id] = SimulcastGroup(
                participant_id=participant_id, group_id=group_id, kind=kind
            )
        group = state.simulcast_groups[group_id]
        track_info = state.published_tracks.get(track_id)
        if track_info:
            track_info.layer = layer
            group.layers[layer] = track_info

    def get_simulcast_track(
        self, participant_id: str, group_id: str, layer: str
    ) -> TrackInfo | None:
        """Get a specific layer from a simulcast group."""
        state = self._peers.get(participant_id)
        if not state:
            return None
        group = state.simulcast_groups.get(group_id)
        if not group:
            return None
        return group.layers.get(layer)

    def get_best_available_layer(
        self, participant_id: str, group_id: str, target_layer: int
    ) -> tuple[str, TrackInfo] | None:
        """Get the best available layer at or below target. Falls back down."""
        state = self._peers.get(participant_id)
        if not state:
            return None
        group = state.simulcast_groups.get(group_id)
        if not group:
            return None

        layer_names = ["low", "mid", "high"]
        for i in range(target_layer, -1, -1):
            name = layer_names[i]
            if name in group.layers:
                return name, group.layers[name]
        return None

    async def close_all(self):
        for pid in list(self._peers.keys()):
            await self.remove_peer(pid)


peer_manager = PeerConnectionManager()
