from __future__ import annotations
import time
import logging
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class CongestionState(str, Enum):
    INCREASE = "increase"
    HOLD = "hold"
    DECREASE = "decrease"


@dataclass
class GCCEstimator:
    """Simplified Google Congestion Control — delay-based + loss-based."""

    OVERUSE_THRESHOLD_MS: float = 12.5
    DECREASE_FACTOR: float = 0.85
    INCREASE_RATE_BPS: int = 8000
    OVERUSE_COUNT_THRESHOLD: int = 3

    target_bitrate_bps: int = 500_000
    min_bitrate_bps: int = 100_000
    max_bitrate_bps: int = 5_000_000

    state: CongestionState = CongestionState.INCREASE
    accumulated_delay_ms: float = 0.0
    overuse_counter: int = 0

    _prev_send_ts: float = 0.0
    _prev_arrival_ts: float = 0.0
    _last_update_time: float = field(default_factory=time.monotonic)

    def __post_init__(self):
        self._last_update_time = time.monotonic()

    def on_rtp_arrival(self, send_ts_ms: float, arrival_ts_ms: float):
        if self._prev_send_ts == 0:
            self._prev_send_ts = send_ts_ms
            self._prev_arrival_ts = arrival_ts_ms
            return

        send_delta = send_ts_ms - self._prev_send_ts
        arrival_delta = arrival_ts_ms - self._prev_arrival_ts
        delay_gradient = arrival_delta - send_delta

        alpha = 0.05
        self.accumulated_delay_ms = (
            (1 - alpha) * self.accumulated_delay_ms + alpha * delay_gradient
        )

        signal = self._detect_overuse()
        self._update_rate(signal)

        self._prev_send_ts = send_ts_ms
        self._prev_arrival_ts = arrival_ts_ms

    def _detect_overuse(self) -> str:
        if self.accumulated_delay_ms > self.OVERUSE_THRESHOLD_MS:
            self.overuse_counter += 1
            if self.overuse_counter > self.OVERUSE_COUNT_THRESHOLD:
                return "overuse"
        elif self.accumulated_delay_ms < -self.OVERUSE_THRESHOLD_MS:
            self.overuse_counter = 0
            return "underuse"
        else:
            self.overuse_counter = max(0, self.overuse_counter - 1)
        return "normal"

    def _update_rate(self, signal: str):
        if signal == "overuse":
            self.state = CongestionState.DECREASE
            self.target_bitrate_bps = max(
                self.min_bitrate_bps,
                int(self.target_bitrate_bps * self.DECREASE_FACTOR),
            )
        elif signal == "normal":
            if self.state == CongestionState.DECREASE:
                self.state = CongestionState.HOLD
            else:
                self.state = CongestionState.INCREASE
                self.target_bitrate_bps = min(
                    self.max_bitrate_bps,
                    self.target_bitrate_bps + self.INCREASE_RATE_BPS,
                )
        elif signal == "underuse":
            self.state = CongestionState.INCREASE
            self.target_bitrate_bps = min(
                self.max_bitrate_bps,
                self.target_bitrate_bps + self.INCREASE_RATE_BPS * 2,
            )

    def on_rtcp_report(self, fraction_lost: float, rtt_ms: float):
        """Loss-based component complementing delay-based estimate."""
        if fraction_lost > 0.10:
            self.target_bitrate_bps = max(
                self.min_bitrate_bps,
                int(self.target_bitrate_bps * (1.0 - fraction_lost)),
            )
            self.state = CongestionState.DECREASE
        elif fraction_lost > 0.02:
            self.target_bitrate_bps = max(
                self.min_bitrate_bps,
                int(self.target_bitrate_bps * 0.95),
            )
            self.state = CongestionState.HOLD

    def reset(self):
        self.target_bitrate_bps = 500_000
        self.state = CongestionState.INCREASE
        self.accumulated_delay_ms = 0.0
        self.overuse_counter = 0
        self._prev_send_ts = 0.0
        self._prev_arrival_ts = 0.0
