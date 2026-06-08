"""
Forwarding pipeline: integrates NACK/FEC/JitterBuffer into the actual RTP relay path.

Each subscriber link gets a pipeline instance that:
1. Buffers outgoing packets for NACK retransmission
2. Applies FEC encoding based on current strategy
3. Applies network shaping (drop/delay) for simulation
4. Manages jitter buffer on the receiving side

This is the "execute" stage of the adaptation loop.
"""
from __future__ import annotations
import asyncio
import logging
import random
import time
from dataclasses import dataclass, field

from ..resilience.nack_handler import NACKHandler
from ..resilience.fec_encoder import FECEncoder, FECPacket
from ..resilience.fec_decoder import FECDecoder
from ..resilience.strategy import ResilienceStrategy, ResilienceConfig, Strategy
from ..resilience.jitter_buffer import JitterBuffer
from ..sfu.track_router import NetworkShapeConfig

logger = logging.getLogger(__name__)


@dataclass
class PacketEvent:
    seq_num: int
    timestamp: int
    payload: bytes
    arrival_time: float = field(default_factory=time.monotonic)
    is_fec: bool = False


class ForwardingPipeline:
    """
    Per-subscriber-per-track forwarding pipeline.
    Sits between the publisher's track and the subscriber's transceiver.
    """

    def __init__(self, track_id: str, subscriber_id: str):
        self.track_id = track_id
        self.subscriber_id = subscriber_id

        self._nack_handler = NACKHandler(buffer_size=300)
        self._fec_encoder = FECEncoder(group_size=5)
        self._fec_decoder = FECDecoder()
        self._jitter_buffer = JitterBuffer()
        self._strategy = ResilienceStrategy()
        self._current_config = ResilienceConfig()

        self._network_shape = NetworkShapeConfig()
        self._seq_counter = 0
        self._running = True
        self._output_queue: asyncio.Queue[PacketEvent] = asyncio.Queue(maxsize=100)
        self._stats_loss_count = 0
        self._stats_total_count = 0

    def update_resilience_config(self, config: ResilienceConfig):
        """Called by adaptive loop when strategy changes."""
        old_strategy = self._current_config.strategy
        self._current_config = config

        if config.fec_group_size > 0:
            self._fec_encoder.set_group_size(config.fec_group_size)
        if config.nack_buffer_size > 0:
            self._nack_handler.buffer_size = config.nack_buffer_size

        if old_strategy != config.strategy:
            logger.info(
                f"Pipeline {self.subscriber_id}/{self.track_id}: "
                f"strategy changed {old_strategy} → {config.strategy}"
            )

    def update_network_shape(self, shape: NetworkShapeConfig):
        """Called when network simulation config changes."""
        self._network_shape = shape

    async def process_outgoing(self, seq_num: int, timestamp: int, payload: bytes) -> list[PacketEvent]:
        """
        Process a packet through the outgoing pipeline:
        1. Buffer for NACK retransmission
        2. Generate FEC if strategy enables it
        3. Apply network shaping (drop/delay)
        Returns list of packets to actually send (may include FEC packets).
        """
        self._stats_total_count += 1
        output: list[PacketEvent] = []

        # Step 1: Buffer for potential NACK retransmission
        if self._current_config.strategy in (Strategy.NACK_ONLY, Strategy.NACK_AND_FEC):
            self._nack_handler.buffer_packet(seq_num, payload)

        # Step 2: Apply network shaping (simulation)
        if self._network_shape.enabled:
            if await self._should_drop():
                self._stats_loss_count += 1
                # Packet "lost" — don't forward, but still feed FEC
                if self._current_config.strategy in (Strategy.FEC_ONLY, Strategy.NACK_AND_FEC):
                    self._fec_encoder.add_packet(seq_num, timestamp, payload)
                return output

            delay = self._network_shape.delay_ms / 1000.0
            if delay > 0:
                await asyncio.sleep(delay)

        # Step 3: Generate FEC packet if strategy enables it
        fec_packet = None
        if self._current_config.strategy in (Strategy.FEC_ONLY, Strategy.NACK_AND_FEC):
            fec_packet = self._fec_encoder.add_packet(seq_num, timestamp, payload)

        # Step 4: Emit the media packet
        output.append(PacketEvent(
            seq_num=seq_num, timestamp=timestamp, payload=payload
        ))

        # Step 5: Emit FEC packet if group complete
        if fec_packet:
            output.append(PacketEvent(
                seq_num=fec_packet.fec_seq,
                timestamp=fec_packet.xor_timestamp,
                payload=fec_packet.xor_payload,
                is_fec=True,
            ))

        return output

    async def handle_nack_request(self, missing_seqs: list[int]) -> list[PacketEvent]:
        """
        Handle incoming NACK from subscriber — retransmit buffered packets.
        Returns packets to retransmit.
        """
        if self._current_config.strategy not in (Strategy.NACK_ONLY, Strategy.NACK_AND_FEC):
            return []

        retransmits = []
        for seq in missing_seqs:
            data = self._nack_handler.get_retransmit_packet(seq)
            if data:
                retransmits.append(PacketEvent(
                    seq_num=seq, timestamp=0, payload=data
                ))
                logger.debug(f"NACK retransmit seq={seq} to {self.subscriber_id}")
        return retransmits

    async def process_incoming_for_recovery(
        self, seq_num: int, timestamp: int, payload: bytes
    ) -> PacketEvent | None:
        """
        Receiver side: detect gaps and attempt FEC recovery.
        Returns recovered packet if FEC succeeds.
        """
        # Register for FEC recovery tracking
        self._fec_decoder.register_media_packet(seq_num, timestamp, payload)

        # Detect gaps → generate NACKs
        missing = self._nack_handler.on_packet_received(seq_num)

        # Try FEC recovery for each missing packet
        for miss_seq in missing:
            recovered = self._fec_decoder.try_recover(miss_seq)
            if recovered:
                rec_ts, rec_payload = recovered
                logger.debug(f"FEC recovered seq={miss_seq} for {self.subscriber_id}")
                return PacketEvent(seq_num=miss_seq, timestamp=rec_ts, payload=rec_payload)

        return None

    async def _should_drop(self) -> bool:
        """Apply network simulation packet loss."""
        if not self._network_shape.enabled:
            return False
        if self._network_shape.loss_pct <= 0:
            return False
        return random.random() * 100 < self._network_shape.loss_pct

    @property
    def simulated_loss_rate(self) -> float:
        if self._stats_total_count == 0:
            return 0.0
        return self._stats_loss_count / self._stats_total_count

    @property
    def nack_pending(self) -> list[int]:
        return self._nack_handler.get_pending_nacks()

    def reset(self):
        self._nack_handler.reset()
        self._fec_encoder.reset()
        self._fec_decoder.reset()
        self._jitter_buffer.reset()
        self._stats_loss_count = 0
        self._stats_total_count = 0

    def stop(self):
        self._running = False


class PipelineManager:
    """Manages ForwardingPipeline instances per subscriber-track pair."""

    def __init__(self):
        self._pipelines: dict[str, ForwardingPipeline] = {}

    def get_or_create(self, subscriber_id: str, track_id: str) -> ForwardingPipeline:
        key = f"{subscriber_id}:{track_id}"
        if key not in self._pipelines:
            self._pipelines[key] = ForwardingPipeline(track_id, subscriber_id)
        return self._pipelines[key]

    def get(self, subscriber_id: str, track_id: str) -> ForwardingPipeline | None:
        return self._pipelines.get(f"{subscriber_id}:{track_id}")

    def remove_subscriber(self, subscriber_id: str):
        keys = [k for k in self._pipelines if k.startswith(f"{subscriber_id}:")]
        for k in keys:
            self._pipelines[k].stop()
            del self._pipelines[k]

    def remove_track(self, track_id: str):
        keys = [k for k in self._pipelines if k.endswith(f":{track_id}")]
        for k in keys:
            self._pipelines[k].stop()
            del self._pipelines[k]

    def update_resilience_for_subscriber(self, subscriber_id: str, config: ResilienceConfig):
        for key, pipeline in self._pipelines.items():
            if key.startswith(f"{subscriber_id}:"):
                pipeline.update_resilience_config(config)

    def update_network_shape_for_subscriber(self, subscriber_id: str, shape: NetworkShapeConfig):
        for key, pipeline in self._pipelines.items():
            if key.startswith(f"{subscriber_id}:"):
                pipeline.update_network_shape(shape)

    def get_all_for_subscriber(self, subscriber_id: str) -> list[ForwardingPipeline]:
        return [p for k, p in self._pipelines.items() if k.startswith(f"{subscriber_id}:")]


pipeline_manager = PipelineManager()
