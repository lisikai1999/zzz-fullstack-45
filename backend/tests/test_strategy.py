import pytest
from backend.app.resilience.strategy import ResilienceStrategy, Strategy


class TestResilienceStrategy:
    def test_low_loss_uses_nack_only(self):
        strategy = ResilienceStrategy()
        config = strategy.update(rtt_ms=50, loss_rate=0.005)
        assert config.strategy == Strategy.NACK_ONLY

    def test_high_rtt_uses_fec(self):
        strategy = ResilienceStrategy()
        config = strategy.update(rtt_ms=150, loss_rate=0.06)
        assert config.strategy == Strategy.FEC_ONLY

    def test_critical_loss_uses_both(self):
        strategy = ResilienceStrategy()
        config = strategy.update(rtt_ms=80, loss_rate=0.20)
        assert config.strategy == Strategy.NACK_AND_FEC

    def test_bursty_loss_uses_fec(self):
        strategy = ResilienceStrategy()
        config = strategy.update(rtt_ms=50, loss_rate=0.06, burst_ratio=2.0)
        assert config.strategy in (Strategy.FEC_ONLY, Strategy.NACK_AND_FEC)

    def test_fec_group_size_scales_with_loss(self):
        strategy = ResilienceStrategy()
        config_low = strategy.update(rtt_ms=150, loss_rate=0.05)
        config_high = strategy.update(rtt_ms=150, loss_rate=0.20)
        # Higher loss → smaller group (more redundancy)
        assert config_high.fec_group_size <= config_low.fec_group_size

    def test_negligible_loss_minimal_protection(self):
        strategy = ResilienceStrategy()
        config = strategy.update(rtt_ms=30, loss_rate=0.001)
        assert config.strategy == Strategy.NACK_ONLY
        assert config.fec_group_size == 0
