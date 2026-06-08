from __future__ import annotations
import time
import logging
from dataclasses import dataclass

from .gcc_estimator import GCCEstimator, CongestionState

logger = logging.getLogger(__name__)


@dataclass
class CongestionController:
    """State machine wrapping GCC estimator with hold/ramp timing."""

    estimator: GCCEstimator
    hold_start_time: float = 0.0
    hold_duration_ms: float = 1000.0
    last_decrease_time: float = 0.0
    min_decrease_interval_ms: float = 500.0

    def __init__(
        self,
        initial_bitrate: int = 500_000,
        min_bitrate: int = 100_000,
        max_bitrate: int = 5_000_000,
    ):
        self.estimator = GCCEstimator(
            target_bitrate_bps=initial_bitrate,
            min_bitrate_bps=min_bitrate,
            max_bitrate_bps=max_bitrate,
        )
        self.hold_start_time = 0.0
        self.last_decrease_time = 0.0

    @property
    def target_bitrate_bps(self) -> int:
        return self.estimator.target_bitrate_bps

    @property
    def state(self) -> CongestionState:
        return self.estimator.state

    def on_rtp_arrival(self, send_ts_ms: float, arrival_ts_ms: float):
        prev_state = self.estimator.state
        self.estimator.on_rtp_arrival(send_ts_ms, arrival_ts_ms)

        now = time.monotonic() * 1000
        if self.estimator.state == CongestionState.DECREASE:
            if now - self.last_decrease_time < self.min_decrease_interval_ms:
                self.estimator.state = prev_state
            else:
                self.last_decrease_time = now

        if prev_state != CongestionState.HOLD and self.estimator.state == CongestionState.HOLD:
            self.hold_start_time = now

    def on_rtcp_report(self, fraction_lost: float, rtt_ms: float):
        self.estimator.on_rtcp_report(fraction_lost, rtt_ms)

    def get_target_bitrate(self) -> int:
        now = time.monotonic() * 1000
        if self.estimator.state == CongestionState.HOLD:
            if now - self.hold_start_time > self.hold_duration_ms:
                self.estimator.state = CongestionState.INCREASE
        return self.estimator.target_bitrate_bps
