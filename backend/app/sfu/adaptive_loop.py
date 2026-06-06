"""
Adaptive quality loop: the core closed-loop that ties perception → decision → execution.

Per subscriber, periodically:
1. Collect RTCP feedback (loss, RTT, jitter)
2. Feed into GCC estimator → get target bitrate
3. Run bitrate allocator → distribute across subscribed streams
4. Run layer selector per stream → decide simulcast layer
5. Update resilience strategy (NACK/FEC mode)
6. Push quality_update + layer_switched to client via signaling
"""
from __future__ import annotations
import asyncio
import logging
import time
from dataclasses import dataclass, field

from ..quality.gcc_estimator import GCCEstimator, CongestionState
from ..quality.congestion import CongestionController
from ..quality.bitrate_allocator import BitrateAllocator, StreamInfo
from ..quality.layer_selector import LayerSelector, LAYERS
from ..quality.stats_collector import StatsCollector, StreamStats
from ..resilience.strategy import ResilienceStrategy, ResilienceConfig, Strategy

logger = logging.getLogger(__name__)


@dataclass
class SubscriberQualityState:
    """Per-subscriber quality adaptation state."""
    participant_id: str
    congestion: CongestionController = field(default_factory=CongestionController)
    allocator: BitrateAllocator = field(default_factory=BitrateAllocator)
    layer_selectors: dict[str, LayerSelector] = field(default_factory=dict)
    resilience: ResilienceStrategy = field(default_factory=ResilienceStrategy)
    current_allocations: dict[str, int] = field(default_factory=dict)
    current_layers: dict[str, int] = field(default_factory=dict)
    current_resilience: ResilienceConfig = field(default_factory=ResilienceConfig)


class AdaptiveQualityLoop:
    """
    Runs one loop per subscriber, connecting:
    RTCP stats → GCC → allocator → layer selector → signaling push
    """

    LOOP_INTERVAL_MS: float = 500.0

    def __init__(self, stats_collector: StatsCollector):
        self._states: dict[str, SubscriberQualityState] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._stats = stats_collector
        self._callbacks: dict[str, QualityCallbacks] = {}

    def start_for_subscriber(
        self,
        participant_id: str,
        callbacks: "QualityCallbacks",
    ):
        if participant_id in self._tasks:
            return
        state = SubscriberQualityState(participant_id=participant_id)
        self._states[participant_id] = state
        self._callbacks[participant_id] = callbacks
        task = asyncio.create_task(self._run_loop(participant_id))
        self._tasks[participant_id] = task
        logger.info(f"Adaptive loop started for subscriber {participant_id}")

    def stop_for_subscriber(self, participant_id: str):
        task = self._tasks.pop(participant_id, None)
        if task:
            task.cancel()
        self._states.pop(participant_id, None)
        self._callbacks.pop(participant_id, None)
        logger.info(f"Adaptive loop stopped for subscriber {participant_id}")

    def feed_rtcp(
        self,
        participant_id: str,
        fraction_lost: float,
        rtt_ms: float,
        jitter_ms: float,
    ):
        """Called when RTCP Receiver Report arrives for this subscriber."""
        state = self._states.get(participant_id)
        if not state:
            return
        state.congestion.on_rtcp_report(fraction_lost, rtt_ms)

    def feed_rtp_timing(
        self,
        participant_id: str,
        send_ts_ms: float,
        arrival_ts_ms: float,
    ):
        """Called per RTP packet to feed the delay-based estimator."""
        state = self._states.get(participant_id)
        if not state:
            return
        state.congestion.on_rtp_arrival(send_ts_ms, arrival_ts_ms)

    def set_subscribed_streams(
        self, participant_id: str, streams: list[StreamInfo]
    ):
        """Update the list of streams this subscriber receives."""
        state = self._states.get(participant_id)
        if not state:
            return
        for stream in streams:
            if stream.id not in state.layer_selectors:
                state.layer_selectors[stream.id] = LayerSelector()

    async def _run_loop(self, participant_id: str):
        """Periodic adaptation tick."""
        try:
            while True:
                await asyncio.sleep(self.LOOP_INTERVAL_MS / 1000.0)
                await self._tick(participant_id)
        except asyncio.CancelledError:
            pass

    async def _tick(self, participant_id: str):
        state = self._states.get(participant_id)
        callbacks = self._callbacks.get(participant_id)
        if not state or not callbacks:
            return

        # 1. Get target bitrate from GCC
        target_bps = state.congestion.get_target_bitrate()

        # 2. Get current RTCP stats for resilience decisions
        loss_rate, rtt_ms = self._stats.get_loss_and_rtt(participant_id)

        # 3. Allocate bandwidth across subscribed streams
        streams = callbacks.get_subscribed_streams()
        if not streams:
            return

        allocations = state.allocator.allocate(
            total_bandwidth_bps=target_bps,
            streams=streams,
            active_speaker_id=callbacks.get_active_speaker_id(),
        )
        state.current_allocations = allocations

        # 4. Run layer selector for each video stream
        layer_changes: dict[str, int] = {}
        for stream in streams:
            if stream.kind != "video":
                continue
            selector = state.layer_selectors.get(stream.id)
            if not selector:
                selector = LayerSelector()
                state.layer_selectors[stream.id] = selector

            allocated = allocations.get(stream.id, 0)
            new_layer = selector.select_layer(allocated)
            old_layer = state.current_layers.get(stream.id, 1)

            if new_layer != old_layer:
                layer_changes[stream.id] = new_layer
                state.current_layers[stream.id] = new_layer

                if selector.consume_keyframe_request():
                    await callbacks.request_keyframe(stream.id)

        # 5. Update resilience strategy
        burst_ratio = 1.0  # simplified; could track burst patterns
        new_resilience = state.resilience.update(rtt_ms, loss_rate, burst_ratio)
        resilience_changed = new_resilience.strategy != state.current_resilience.strategy
        state.current_resilience = new_resilience

        # 6. Push decisions to client via signaling
        if layer_changes:
            for track_id, layer in layer_changes.items():
                await callbacks.notify_layer_switched(track_id, layer)
                await callbacks.apply_layer_switch(track_id, layer)

        if resilience_changed:
            await callbacks.apply_resilience_config(new_resilience)

        # 7. Send periodic quality update to client
        await callbacks.notify_quality_update(
            target_bitrate_bps=target_bps,
            gcc_state=state.congestion.state.value,
            allocations=allocations,
            layers=state.current_layers,
            resilience_strategy=new_resilience.strategy.value,
            loss_pct=loss_rate * 100,
            rtt_ms=rtt_ms,
        )

    def stop_all(self):
        for pid in list(self._tasks.keys()):
            self.stop_for_subscriber(pid)


@dataclass
class QualityCallbacks:
    """Interface for the adaptive loop to call back into the SFU/signaling."""

    get_subscribed_streams: callable
    get_active_speaker_id: callable
    request_keyframe: callable
    notify_layer_switched: callable
    notify_quality_update: callable
    apply_layer_switch: callable
    apply_resilience_config: callable
