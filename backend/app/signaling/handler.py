"""
Signaling handler — wires incoming messages to SFU operations.
Connects subscribe/unsubscribe to track_router + adaptive_loop,
network_shape to forwarding_pipeline, and pushes quality events back to clients.
"""
from __future__ import annotations
import asyncio
import logging
from typing import TYPE_CHECKING

from ..sfu.room_manager import room_manager
from ..sfu.track_router import track_router, NetworkShapeConfig
from ..sfu.subscription import subscription_manager
from ..sfu.forwarding_pipeline import pipeline_manager
from ..sfu.forwarding_track import forwarding_track_factory
from ..sfu.peer_connection import peer_manager
from ..sfu.adaptive_loop import AdaptiveQualityLoop, QualityCallbacks
from ..quality.bitrate_allocator import StreamInfo
from ..quality.stats_collector import stats_collector
from ..resilience.strategy import ResilienceConfig

if TYPE_CHECKING:
    from fastapi import WebSocket

logger = logging.getLogger(__name__)

# Singleton adaptive loop shared across all handlers
_adaptive_loop = AdaptiveQualityLoop(stats_collector)


def _wire_peer_manager_stats():
    """Connect peer_manager's RTCP stats extraction to the adaptive loop and stats_collector."""

    async def _on_rtcp_stats(
        participant_id: str, fraction_lost: float, rtt_ms: float, jitter_ms: float, bitrate_bps: int
    ):
        # Feed real RTCP data into stats_collector for historical tracking
        stats_collector.update_from_rtcp(
            participant_id, f"{participant_id}:video", "recv", "video",
            fraction_lost=fraction_lost, jitter=jitter_ms, rtt_ms=rtt_ms,
        )
        # Feed into GCC estimator for congestion detection
        _adaptive_loop.feed_rtcp(participant_id, fraction_lost, rtt_ms, jitter_ms)

    peer_manager.set_on_stats_callback(_on_rtcp_stats)


_wire_peer_manager_stats()


class SignalingHandler:
    def __init__(self, room_id: str, ws: "WebSocket"):
        self.room_id = room_id
        self.ws = ws
        self.participant_id: str | None = None

    async def handle_message(self, msg: dict):
        msg_type = msg.get("type")
        payload = msg.get("payload", {})

        handlers = {
            "join": self._handle_join,
            "offer": self._handle_offer,
            "answer": self._handle_answer,
            "ice_candidate": self._handle_ice_candidate,
            "subscribe": self._handle_subscribe,
            "unsubscribe": self._handle_unsubscribe,
            "track_published": self._handle_track_published,
            "layer_preference": self._handle_layer_preference,
            "network_shape": self._handle_network_shape,
            "leave": self._handle_leave,
        }

        handler = handlers.get(msg_type)
        if handler:
            await handler(payload)
        else:
            await self.ws.send_json(
                {"type": "error", "payload": {"code": "UNKNOWN_TYPE", "message": f"Unknown message type: {msg_type}"}}
            )

    # ─── Join / Leave ───────────────────────────────────────────────

    async def _handle_join(self, payload: dict):
        display_name = payload.get("display_name", "Anonymous")
        participant = await room_manager.add_participant(
            self.room_id, display_name, self.ws
        )
        if not participant:
            await self.ws.send_json(
                {"type": "error", "payload": {"code": "JOIN_FAILED", "message": "Room is full or not found"}}
            )
            return

        self.participant_id = participant.id

        room = room_manager.get_room(self.room_id)
        existing = [
            {"id": p.id, "display_name": p.display_name}
            for pid, p in room.participants.items()
            if pid != participant.id
        ]

        await self.ws.send_json({
            "type": "joined",
            "payload": {
                "participant_id": participant.id,
                "participants": existing,
            },
        })

        await room_manager.broadcast(
            self.room_id,
            {
                "type": "participant_joined",
                "payload": {
                    "participant_id": participant.id,
                    "display_name": display_name,
                },
            },
            exclude=participant.id,
        )

        # Start the adaptive quality loop for this subscriber
        callbacks = self._build_quality_callbacks()
        _adaptive_loop.start_for_subscriber(participant.id, callbacks)

    # ─── Offer / Answer / ICE ───────────────────────────────────────

    async def _handle_offer(self, payload: dict):
        await room_manager.broadcast(
            self.room_id,
            {"type": "offer", "payload": {**payload, "from": self.participant_id}},
            exclude=self.participant_id,
        )

    async def _handle_answer(self, payload: dict):
        target = payload.get("target")
        if target:
            room = room_manager.get_room(self.room_id)
            if room and target in room.participants:
                await room.participants[target].ws.send_json(
                    {"type": "answer", "payload": {**payload, "from": self.participant_id}}
                )
        else:
            await room_manager.broadcast(
                self.room_id,
                {"type": "answer", "payload": {**payload, "from": self.participant_id}},
                exclude=self.participant_id,
            )

    async def _handle_ice_candidate(self, payload: dict):
        target = payload.get("target")
        if target:
            room = room_manager.get_room(self.room_id)
            if room and target in room.participants:
                await room.participants[target].ws.send_json(
                    {"type": "ice_candidate", "payload": {**payload, "from": self.participant_id}}
                )
        else:
            await room_manager.broadcast(
                self.room_id,
                {"type": "ice_candidate", "payload": {**payload, "from": self.participant_id}},
                exclude=self.participant_id,
            )

    # ─── Subscribe / Unsubscribe ─────────────────────────────────────

    async def _handle_track_published(self, payload: dict):
        """
        Client notifies server about a newly published track with simulcast metadata.
        Registers the track and its layers in peer_manager's simulcast groups.
        """
        if not self.participant_id:
            return

        track_id = payload.get("track_id", "")
        kind = payload.get("kind", "video")
        simulcast = payload.get("simulcast", False)
        layers = payload.get("layers", [])

        if simulcast and layers:
            group_id = f"{self.participant_id}:{kind}"
            for layer_info in layers:
                rid = layer_info.get("rid", "high")
                peer_manager.register_simulcast_group(
                    self.participant_id, group_id, kind, rid, track_id
                )
            logger.info(
                f"[track_published] {self.participant_id} published {kind} "
                f"track={track_id} simulcast={simulcast} layers={len(layers)}"
            )
        else:
            logger.info(
                f"[track_published] {self.participant_id} published {kind} track={track_id}"
            )

    async def _handle_subscribe(self, payload: dict):
        """
        Client requests to subscribe to a publisher's track.
        Wires: subscription_manager + track_router + forwarding_pipeline + ForwardingTrack + adaptive_loop.
        The ForwardingTrack ensures real media frames flow through NACK/FEC/shaping/jitter pipeline.
        """
        publisher_id = payload.get("participant_id")
        track_kind = payload.get("track_kind", "video")

        if not publisher_id or not self.participant_id:
            return

        # 1. Record subscription relationship
        subscription_manager.subscribe(self.participant_id, publisher_id, track_kind)

        # 2. Wire the track router subscription
        track_id = f"{publisher_id}:{track_kind}"
        link = track_router.subscribe(
            subscriber_id=self.participant_id,
            publisher_id=publisher_id,
            track_id=track_id,
            kind=track_kind,
        )

        # 3. Create forwarding pipeline for this link
        pipeline = pipeline_manager.get_or_create(self.participant_id, track_id)

        # 4. Create ForwardingTrack that routes real frames through the pipeline
        #    Use the publisher's relay track as source if available
        publisher_tracks = peer_manager.get_published_tracks(publisher_id)
        source_track = None
        for tid, track_info in publisher_tracks.items():
            if track_info.kind == track_kind and track_info.relay_track:
                source_track = track_info.relay_track
                break

        if source_track:
            subscriber_id = self.participant_id

            async def on_frame_timing(timing_info):
                _adaptive_loop.feed_rtp_timing(
                    subscriber_id, timing_info.send_ts_ms, timing_info.arrival_ts_ms
                )

            forwarding_track_factory.create(
                subscriber_id=self.participant_id,
                track_id=track_id,
                source=source_track,
                pipeline=pipeline,
                on_frame_timing=on_frame_timing,
            )
            logger.info(
                f"[subscribe] {self.participant_id} → {publisher_id}/{track_kind} "
                f"(ForwardingTrack created, real data flows through pipeline)"
            )
        else:
            logger.info(
                f"[subscribe] {self.participant_id} → {publisher_id}/{track_kind} "
                f"(no relay track yet, pipeline only)"
            )

        # 5. Update adaptive loop with new stream list
        streams = self._get_subscribed_streams()
        _adaptive_loop.set_subscribed_streams(self.participant_id, streams)

    async def _handle_unsubscribe(self, payload: dict):
        """Client requests to unsubscribe from a publisher's track."""
        publisher_id = payload.get("participant_id")
        track_kind = payload.get("track_kind")

        if not publisher_id or not self.participant_id:
            return

        # 1. Remove subscription
        subscription_manager.unsubscribe(self.participant_id, publisher_id, track_kind)

        # 2. Remove from track router
        track_id = f"{publisher_id}:{track_kind}"
        track_router.unsubscribe(self.participant_id, publisher_id, track_id)

        # 3. Update adaptive loop
        streams = self._get_subscribed_streams()
        _adaptive_loop.set_subscribed_streams(self.participant_id, streams)

        logger.info(
            f"[unsubscribe] {self.participant_id} -/-> {publisher_id}/{track_kind}"
        )

    # ─── Layer Preference ────────────────────────────────────────────

    async def _handle_layer_preference(self, payload: dict):
        """
        Client explicitly requests a specific layer.
        Overrides the adaptive layer selector temporarily.
        """
        publisher_id = payload.get("participant_id")
        preferred_layer = payload.get("preferred_layer", 2)
        track_kind = payload.get("track_kind", "video")

        if not publisher_id or not self.participant_id:
            return

        track_id = f"{publisher_id}:{track_kind}"
        track_router.set_layer(self.participant_id, publisher_id, track_id, preferred_layer)

        await self.ws.send_json({
            "type": "layer_switched",
            "payload": {
                "participant_id": publisher_id,
                "track_id": track_id,
                "layer": preferred_layer,
            },
        })
        logger.info(
            f"[layer_preference] {self.participant_id} set {track_id} → layer {preferred_layer}"
        )

    # ─── Network Shape (Weak Network Simulation) ─────────────────────

    async def _handle_network_shape(self, payload: dict):
        """
        Client requests server-side network simulation.
        Applies to all forwarding pipelines for this subscriber.
        """
        if not self.participant_id:
            return

        shape = NetworkShapeConfig(
            bandwidth_kbps=payload.get("bandwidth_kbps", 0),
            loss_pct=payload.get("loss_pct", 0.0),
            delay_ms=payload.get("delay_ms", 0.0),
            enabled=payload.get("enabled", False),
        )

        # Apply to track router (legacy path)
        track_router.set_network_shape(self.participant_id, shape)

        # Apply to all forwarding pipelines (actual packet-level shaping)
        pipeline_manager.update_network_shape_for_subscriber(self.participant_id, shape)

        logger.info(
            f"[network_shape] {self.participant_id}: "
            f"bw={shape.bandwidth_kbps}kbps loss={shape.loss_pct}% delay={shape.delay_ms}ms "
            f"enabled={shape.enabled}"
        )

    # ─── Leave / Cleanup ─────────────────────────────────────────────

    async def _handle_leave(self, payload: dict):
        await self._cleanup()

    async def handle_disconnect(self):
        await self._cleanup()

    async def _cleanup(self):
        if self.participant_id:
            # Stop adaptive loop
            _adaptive_loop.stop_for_subscriber(self.participant_id)

            # Clean up forwarding tracks
            forwarding_track_factory.remove_subscriber(self.participant_id)

            # Clean up subscriptions and pipelines
            subscription_manager.remove_participant(self.participant_id)
            track_router.remove_participant(self.participant_id)
            pipeline_manager.remove_subscriber(self.participant_id)
            stats_collector.remove_participant(self.participant_id)

            # Notify room
            await room_manager.remove_participant(self.room_id, self.participant_id)
            await room_manager.broadcast(
                self.room_id,
                {
                    "type": "participant_left",
                    "payload": {"participant_id": self.participant_id},
                },
            )
            self.participant_id = None

    # ─── Helpers ─────────────────────────────────────────────────────

    def _get_subscribed_streams(self) -> list[StreamInfo]:
        """Build StreamInfo list from current subscriptions."""
        if not self.participant_id:
            return []

        subs = subscription_manager.get_publishers_for(self.participant_id)
        streams = []
        for sub in subs:
            for kind in sub.track_kinds:
                streams.append(StreamInfo(
                    id=f"{sub.publisher_id}:{kind}",
                    participant_id=sub.publisher_id,
                    kind=kind,
                ))
        return streams

    def _build_quality_callbacks(self) -> QualityCallbacks:
        """Build the callback interface for the adaptive loop."""
        participant_id = self.participant_id
        ws = self.ws

        def get_streams():
            return self._get_subscribed_streams()

        def get_active_speaker():
            # Simplified: no active speaker detection yet
            return None

        async def request_keyframe(track_id: str):
            # In a full impl, send PLI/FIR via RTCP to the publisher
            logger.debug(f"Keyframe requested for {track_id}")

        async def notify_layer_switched(track_id: str, layer: int):
            try:
                await ws.send_json({
                    "type": "layer_switched",
                    "payload": {
                        "participant_id": track_id.split(":")[0],
                        "track_id": track_id,
                        "layer": layer,
                        "layer_info": {
                            "rid": ["low", "mid", "high"][layer],
                            "width": [320, 640, 1280][layer],
                            "height": [180, 360, 720][layer],
                        },
                    },
                })
            except Exception:
                pass

        async def notify_quality_update(**kwargs):
            try:
                await ws.send_json({
                    "type": "quality_update",
                    "payload": kwargs,
                })
            except Exception:
                pass

        async def apply_layer_switch(track_id: str, layer: int):
            # Update track router to forward the correct layer
            parts = track_id.split(":")
            if len(parts) == 2:
                track_router.set_layer(participant_id, parts[0], track_id, layer)

        async def apply_resilience_config(config: ResilienceConfig):
            # Propagate new resilience config to all forwarding pipelines
            pipeline_manager.update_resilience_for_subscriber(participant_id, config)

        return QualityCallbacks(
            get_subscribed_streams=get_streams,
            get_active_speaker_id=get_active_speaker,
            request_keyframe=request_keyframe,
            notify_layer_switched=notify_layer_switched,
            notify_quality_update=notify_quality_update,
            apply_layer_switch=apply_layer_switch,
            apply_resilience_config=apply_resilience_config,
        )
