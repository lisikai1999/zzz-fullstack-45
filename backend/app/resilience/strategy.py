from __future__ import annotations
import logging
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class Strategy(str, Enum):
    NACK_ONLY = "nack_only"
    FEC_ONLY = "fec_only"
    NACK_AND_FEC = "nack_and_fec"


@dataclass
class ResilienceConfig:
    strategy: Strategy = Strategy.NACK_ONLY
    fec_group_size: int = 5
    fec_overhead_pct: float = 0.0
    nack_buffer_size: int = 300


class ResilienceStrategy:
    """Decides NACK vs FEC based on RTT, loss rate, and burst characteristics."""

    RTT_THRESHOLD_MS: float = 100.0
    SPORADIC_LOSS_THRESHOLD: float = 0.05
    CRITICAL_LOSS_THRESHOLD: float = 0.15
    BURST_RATIO_THRESHOLD: float = 1.5

    def __init__(self):
        self.current_config = ResilienceConfig()
        self._loss_history: deque[float] = deque(maxlen=30)

    def update(
        self, rtt_ms: float, loss_rate: float, burst_ratio: float = 1.0
    ) -> ResilienceConfig:
        self._loss_history.append(loss_rate)

        if loss_rate < 0.01:
            self.current_config = ResilienceConfig(
                strategy=Strategy.NACK_ONLY,
                fec_group_size=0,
                fec_overhead_pct=0.0,
                nack_buffer_size=200,
            )
            return self.current_config

        if loss_rate >= self.CRITICAL_LOSS_THRESHOLD:
            fec_group = self._adaptive_fec_group(loss_rate)
            self.current_config = ResilienceConfig(
                strategy=Strategy.NACK_AND_FEC,
                fec_group_size=fec_group,
                fec_overhead_pct=1.0 / fec_group if fec_group > 0 else 0,
                nack_buffer_size=500,
            )
            return self.current_config

        use_nack = rtt_ms < self.RTT_THRESHOLD_MS
        use_fec = (
            rtt_ms >= self.RTT_THRESHOLD_MS
            or burst_ratio > self.BURST_RATIO_THRESHOLD
            or loss_rate >= self.SPORADIC_LOSS_THRESHOLD
        )

        if use_nack and not use_fec:
            self.current_config = ResilienceConfig(
                strategy=Strategy.NACK_ONLY,
                fec_group_size=0,
                fec_overhead_pct=0.0,
                nack_buffer_size=300,
            )
        elif use_fec and not use_nack:
            fec_group = self._adaptive_fec_group(loss_rate)
            self.current_config = ResilienceConfig(
                strategy=Strategy.FEC_ONLY,
                fec_group_size=fec_group,
                fec_overhead_pct=1.0 / fec_group if fec_group > 0 else 0,
                nack_buffer_size=0,
            )
        else:
            fec_group = self._adaptive_fec_group(loss_rate)
            self.current_config = ResilienceConfig(
                strategy=Strategy.NACK_AND_FEC,
                fec_group_size=fec_group,
                fec_overhead_pct=1.0 / fec_group if fec_group > 0 else 0,
                nack_buffer_size=300,
            )

        return self.current_config

    def _adaptive_fec_group(self, loss_rate: float) -> int:
        """Smaller group = more overhead but better recovery."""
        if loss_rate <= 0:
            return 10
        ideal = int(1.0 / (1.5 * loss_rate))
        return max(2, min(10, ideal))

    @property
    def strategy(self) -> Strategy:
        return self.current_config.strategy
