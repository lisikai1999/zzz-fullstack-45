from __future__ import annotations
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class FECPacket:
    fec_seq: int
    protected_seqs: list[int]
    xor_payload: bytes
    xor_timestamp: int
    payload_length: int


@dataclass
class FECEncoder:
    """XOR-based Forward Error Correction encoder (RFC 5109 simplified)."""

    group_size: int = 5
    _current_group: list[tuple[int, int, bytes]] = field(default_factory=list)
    _fec_seq: int = 0

    def add_packet(self, seq_num: int, timestamp: int, payload: bytes) -> FECPacket | None:
        """
        Add a media packet to the current FEC group.
        Returns an FEC packet when the group is complete.
        """
        self._current_group.append((seq_num, timestamp, payload))

        if len(self._current_group) >= self.group_size:
            fec = self._generate_fec()
            self._current_group = []
            return fec
        return None

    def _generate_fec(self) -> FECPacket:
        max_len = max(len(p[2]) for p in self._current_group)
        xor_payload = bytearray(max_len)

        xor_ts = 0
        protected_seqs = []

        for seq, ts, payload in self._current_group:
            protected_seqs.append(seq)
            xor_ts ^= ts
            for i in range(len(payload)):
                xor_payload[i] ^= payload[i]

        fec = FECPacket(
            fec_seq=self._fec_seq,
            protected_seqs=protected_seqs,
            xor_payload=bytes(xor_payload),
            xor_timestamp=xor_ts,
            payload_length=max_len,
        )
        self._fec_seq += 1
        return fec

    def flush(self) -> FECPacket | None:
        """Force generate FEC for partial group (e.g., on stream end)."""
        if len(self._current_group) >= 2:
            fec = self._generate_fec()
            self._current_group = []
            return fec
        self._current_group = []
        return None

    def set_group_size(self, size: int):
        self.group_size = max(2, min(10, size))

    def reset(self):
        self._current_group = []
        self._fec_seq = 0
