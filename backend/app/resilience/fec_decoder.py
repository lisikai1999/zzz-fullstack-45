from __future__ import annotations
import time
import logging
from dataclasses import dataclass, field

from .fec_encoder import FECPacket

logger = logging.getLogger(__name__)


@dataclass
class FECGroup:
    protected_seqs: list[int]
    media_packets: dict[int, tuple[int, bytes]] = field(default_factory=dict)
    fec_packet: FECPacket | None = None
    created_at: float = field(default_factory=time.monotonic)


@dataclass
class FECDecoder:
    """Recovers lost packets from XOR FEC groups."""

    timeout_ms: float = 200.0
    _groups: dict[int, FECGroup] = field(default_factory=dict)
    _seq_to_group: dict[int, int] = field(default_factory=dict)

    def register_fec_packet(self, fec: FECPacket):
        """Register an FEC packet and attempt recovery."""
        group_id = fec.fec_seq
        if group_id not in self._groups:
            self._groups[group_id] = FECGroup(protected_seqs=fec.protected_seqs)

        group = self._groups[group_id]
        group.fec_packet = fec
        for seq in fec.protected_seqs:
            self._seq_to_group[seq] = group_id

    def register_media_packet(self, seq_num: int, timestamp: int, payload: bytes):
        """Register a received media packet into its FEC group."""
        group_id = self._seq_to_group.get(seq_num)
        if group_id is not None and group_id in self._groups:
            self._groups[group_id].media_packets[seq_num] = (timestamp, payload)

    def try_recover(self, missing_seq: int) -> tuple[int, bytes] | None:
        """
        Attempt to recover a missing packet using FEC.
        Returns (timestamp, payload) if successful.
        """
        group_id = self._seq_to_group.get(missing_seq)
        if group_id is None:
            return None

        group = self._groups.get(group_id)
        if group is None or group.fec_packet is None:
            return None

        missing = [
            s for s in group.protected_seqs if s not in group.media_packets
        ]
        if len(missing) != 1 or missing[0] != missing_seq:
            return None

        fec = group.fec_packet
        recovered_payload = bytearray(fec.xor_payload)
        recovered_ts = fec.xor_timestamp

        for seq in group.protected_seqs:
            if seq == missing_seq:
                continue
            ts, payload = group.media_packets[seq]
            recovered_ts ^= ts
            for i in range(min(len(payload), len(recovered_payload))):
                recovered_payload[i] ^= payload[i]

        del self._groups[group_id]
        for seq in group.protected_seqs:
            self._seq_to_group.pop(seq, None)

        return recovered_ts, bytes(recovered_payload)

    def cleanup_expired(self):
        """Remove FEC groups that have timed out."""
        now = time.monotonic()
        expired = [
            gid
            for gid, g in self._groups.items()
            if (now - g.created_at) * 1000 > self.timeout_ms
        ]
        for gid in expired:
            group = self._groups.pop(gid)
            for seq in group.protected_seqs:
                self._seq_to_group.pop(seq, None)

    def reset(self):
        self._groups.clear()
        self._seq_to_group.clear()
