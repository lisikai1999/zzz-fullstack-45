from __future__ import annotations
import logging
from collections import deque
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class NACKHandler:
    """Handles NACK generation (receiver side) and retransmission (sender side)."""

    buffer_size: int = 300
    _send_buffer: deque = field(default_factory=lambda: deque(maxlen=300))
    _received_seqs: set[int] = field(default_factory=set)
    _max_seq: int = 0
    _pending_nacks: list[int] = field(default_factory=list)

    def __post_init__(self):
        self._send_buffer = deque(maxlen=self.buffer_size)

    def buffer_packet(self, seq_num: int, packet_data: bytes):
        """Sender side: buffer packet for potential retransmission."""
        self._send_buffer.append((seq_num, packet_data))

    def get_retransmit_packet(self, seq_num: int) -> bytes | None:
        """Sender side: look up buffered packet for retransmission."""
        for buffered_seq, data in self._send_buffer:
            if buffered_seq == seq_num:
                return data
        return None

    def on_packet_received(self, seq_num: int) -> list[int]:
        """
        Receiver side: register received packet, detect gaps.
        Returns list of missing sequence numbers to NACK.
        """
        self._received_seqs.add(seq_num)

        if seq_num > self._max_seq:
            gap_start = self._max_seq + 1
            gap_end = seq_num
            missing = []
            for s in range(gap_start, gap_end):
                if s not in self._received_seqs:
                    missing.append(s)
            self._max_seq = seq_num

            if missing:
                self._pending_nacks.extend(missing)
                return missing

        return []

    def get_pending_nacks(self) -> list[int]:
        """Get and clear pending NACK requests."""
        nacks = self._pending_nacks.copy()
        self._pending_nacks.clear()
        return nacks

    def on_retransmit_received(self, seq_num: int):
        """Mark a NACKed packet as received via retransmission."""
        self._received_seqs.add(seq_num)

    def reset(self):
        self._send_buffer.clear()
        self._received_seqs.clear()
        self._max_seq = 0
        self._pending_nacks.clear()
