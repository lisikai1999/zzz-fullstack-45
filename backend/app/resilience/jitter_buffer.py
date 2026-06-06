from __future__ import annotations
import time
import logging
from collections import deque
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class BufferedFrame:
    seq_num: int
    timestamp: float
    data: bytes
    arrival_time: float


@dataclass
class JitterBuffer:
    """Adaptive jitter buffer that smooths inter-arrival jitter."""

    min_delay_ms: float = 20.0
    max_delay_ms: float = 400.0
    target_delay_ms: float = 50.0

    _buffer: list[BufferedFrame] = field(default_factory=list)
    _jitter_history: deque[float] = field(default_factory=lambda: deque(maxlen=100))
    _prev_arrival_time: float = 0.0
    _prev_expected_interval: float = 0.0
    _adaptive_factor: float = 2.5

    def push(self, seq_num: int, timestamp: float, data: bytes) -> None:
        now = time.monotonic()
        frame = BufferedFrame(
            seq_num=seq_num, timestamp=timestamp, data=data, arrival_time=now
        )

        if self._prev_arrival_time > 0:
            inter_arrival = (now - self._prev_arrival_time) * 1000
            expected_interval = self._prev_expected_interval or inter_arrival
            jitter = abs(inter_arrival - expected_interval)
            self._jitter_history.append(jitter)
            self._update_target_delay()

        self._prev_arrival_time = now
        self._buffer.append(frame)
        self._buffer.sort(key=lambda f: f.seq_num)

    def pop(self) -> BufferedFrame | None:
        """Pop the next frame if it has waited long enough."""
        if not self._buffer:
            return None

        now = time.monotonic()
        frame = self._buffer[0]
        wait_time_ms = (now - frame.arrival_time) * 1000

        if wait_time_ms >= self.target_delay_ms:
            return self._buffer.pop(0)

        return None

    def pop_force(self) -> BufferedFrame | None:
        """Force pop regardless of delay (for when buffer is too large)."""
        if self._buffer:
            return self._buffer.pop(0)
        return None

    def _update_target_delay(self):
        """Adapt target delay based on observed jitter variance."""
        if len(self._jitter_history) < 5:
            return

        avg_jitter = sum(self._jitter_history) / len(self._jitter_history)
        self.target_delay_ms = max(
            self.min_delay_ms,
            min(self.max_delay_ms, avg_jitter * self._adaptive_factor),
        )

    @property
    def buffer_size(self) -> int:
        return len(self._buffer)

    @property
    def is_overflowing(self) -> bool:
        return len(self._buffer) > 50

    def drain_overflow(self) -> list[BufferedFrame]:
        """Drop oldest frames if buffer is too large."""
        drained = []
        while len(self._buffer) > 30:
            drained.append(self._buffer.pop(0))
        return drained

    def reset(self):
        self._buffer.clear()
        self._jitter_history.clear()
        self._prev_arrival_time = 0.0
        self.target_delay_ms = 50.0
