import pytest
from backend.app.quality.gcc_estimator import GCCEstimator, CongestionState


class TestGCCEstimator:
    def test_initial_state(self):
        gcc = GCCEstimator()
        assert gcc.target_bitrate_bps == 500_000
        assert gcc.state == CongestionState.INCREASE

    def test_normal_conditions_increase(self):
        gcc = GCCEstimator()
        initial = gcc.target_bitrate_bps
        # Simulate packets arriving on time (no delay gradient)
        for i in range(10):
            gcc.on_rtp_arrival(i * 33.33, i * 33.33)
        assert gcc.target_bitrate_bps > initial
        assert gcc.state == CongestionState.INCREASE

    def test_overuse_decreases_bitrate(self):
        gcc = GCCEstimator()
        initial = gcc.target_bitrate_bps
        # Simulate growing queuing delay: each packet delayed more than the last
        # This creates a positive delay_gradient (arrival_delta > send_delta)
        for i in range(50):
            send_ts = i * 33.33
            # Quadratic growth in queuing → positive gradient each step
            arrival_ts = send_ts + i * i * 0.5
            gcc.on_rtp_arrival(send_ts, arrival_ts)
        assert gcc.target_bitrate_bps < initial

    def test_underuse_increases_faster(self):
        gcc = GCCEstimator()
        gcc.target_bitrate_bps = 300_000
        # Simulate packets arriving early (negative delay gradient)
        for i in range(20):
            send_ts = i * 33.33
            arrival_ts = i * 33.33 - 2  # arriving early
            gcc.on_rtp_arrival(send_ts, arrival_ts)
        assert gcc.target_bitrate_bps > 300_000

    def test_loss_based_reduction(self):
        gcc = GCCEstimator()
        gcc.target_bitrate_bps = 1_000_000
        gcc.on_rtcp_report(fraction_lost=0.15, rtt_ms=80)
        assert gcc.target_bitrate_bps < 1_000_000
        assert gcc.state == CongestionState.DECREASE

    def test_respects_min_bitrate(self):
        gcc = GCCEstimator()
        gcc.target_bitrate_bps = 150_000
        gcc.on_rtcp_report(fraction_lost=0.5, rtt_ms=200)
        assert gcc.target_bitrate_bps >= gcc.min_bitrate_bps

    def test_respects_max_bitrate(self):
        gcc = GCCEstimator()
        gcc.target_bitrate_bps = gcc.max_bitrate_bps - 1000
        for i in range(100):
            gcc.on_rtp_arrival(i * 33.33, i * 33.33)
        assert gcc.target_bitrate_bps <= gcc.max_bitrate_bps

    def test_reset(self):
        gcc = GCCEstimator()
        gcc.target_bitrate_bps = 2_000_000
        gcc.state = CongestionState.DECREASE
        gcc.reset()
        assert gcc.target_bitrate_bps == 500_000
        assert gcc.state == CongestionState.INCREASE
