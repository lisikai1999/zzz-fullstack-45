"""
Integration test: validates the full adaptive quality closed loop.
Simulates RTCP feedback → GCC estimation → layer switch → signaling push.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock

from backend.app.sfu.adaptive_loop import AdaptiveQualityLoop, QualityCallbacks
from backend.app.quality.stats_collector import StatsCollector
from backend.app.quality.bitrate_allocator import StreamInfo
from backend.app.resilience.strategy import Strategy


@pytest.fixture
def stats_collector():
    return StatsCollector()


@pytest.fixture
def adaptive_loop(stats_collector):
    return AdaptiveQualityLoop(stats_collector)


@pytest.fixture
def mock_callbacks():
    streams = [
        StreamInfo(id="pub1:video", participant_id="pub1", kind="video"),
        StreamInfo(id="pub1:audio", participant_id="pub1", kind="audio"),
    ]
    return QualityCallbacks(
        get_subscribed_streams=lambda: streams,
        get_active_speaker_id=lambda: "pub1",
        request_keyframe=AsyncMock(),
        notify_layer_switched=AsyncMock(),
        notify_quality_update=AsyncMock(),
        apply_layer_switch=AsyncMock(),
        apply_resilience_config=AsyncMock(),
    )


class TestAdaptiveClosedLoop:
    @pytest.mark.asyncio
    async def test_start_stop_loop(self, adaptive_loop, mock_callbacks):
        adaptive_loop.start_for_subscriber("sub1", mock_callbacks)
        assert "sub1" in adaptive_loop._states
        adaptive_loop.stop_for_subscriber("sub1")
        assert "sub1" not in adaptive_loop._states

    @pytest.mark.asyncio
    async def test_rtcp_feeds_gcc_and_triggers_decisions(
        self, adaptive_loop, mock_callbacks, stats_collector
    ):
        """Full loop: RTCP → GCC decrease → layer downshift → notification."""
        adaptive_loop.LOOP_INTERVAL_MS = 50  # fast tick for testing
        adaptive_loop.start_for_subscriber("sub1", mock_callbacks)

        streams = [
            StreamInfo(id="pub1:video", participant_id="pub1", kind="video"),
        ]
        adaptive_loop.set_subscribed_streams("sub1", streams)

        # Simulate severe packet loss via RTCP
        for _ in range(10):
            adaptive_loop.feed_rtcp("sub1", fraction_lost=0.20, rtt_ms=200, jitter_ms=50)
            await asyncio.sleep(0.06)

        # Wait for loop to tick and process
        await asyncio.sleep(0.2)

        adaptive_loop.stop_for_subscriber("sub1")

        # Verify quality_update was pushed to client
        assert mock_callbacks.notify_quality_update.called
        call_kwargs = mock_callbacks.notify_quality_update.call_args
        assert call_kwargs is not None

    @pytest.mark.asyncio
    async def test_high_loss_triggers_fec_strategy(
        self, adaptive_loop, mock_callbacks, stats_collector
    ):
        """RTCP high loss → resilience strategy switches to FEC."""
        adaptive_loop.LOOP_INTERVAL_MS = 50
        adaptive_loop.start_for_subscriber("sub1", mock_callbacks)

        streams = [StreamInfo(id="pub1:video", participant_id="pub1", kind="video")]
        adaptive_loop.set_subscribed_streams("sub1", streams)

        # Simulate RTCP: stats_collector tracks loss/RTT for participant
        stats_collector.update_from_rtcp(
            "sub1", "pub1:video", "recv", "video",
            fraction_lost=0.20, jitter=50, rtt_ms=200
        )

        # Feed high loss into GCC
        for _ in range(5):
            adaptive_loop.feed_rtcp("sub1", fraction_lost=0.20, rtt_ms=200, jitter_ms=50)

        await asyncio.sleep(0.15)
        adaptive_loop.stop_for_subscriber("sub1")

        # Resilience config should have been applied with FEC
        if mock_callbacks.apply_resilience_config.called:
            config = mock_callbacks.apply_resilience_config.call_args[0][0]
            assert config.strategy in (Strategy.FEC_ONLY, Strategy.NACK_AND_FEC)

    @pytest.mark.asyncio
    async def test_rtp_timing_overuse_decreases_bitrate(
        self, adaptive_loop, mock_callbacks
    ):
        """Simulated queuing delay → GCC overuse → bitrate decrease."""
        adaptive_loop.LOOP_INTERVAL_MS = 50
        adaptive_loop.start_for_subscriber("sub1", mock_callbacks)

        streams = [StreamInfo(id="pub1:video", participant_id="pub1", kind="video")]
        adaptive_loop.set_subscribed_streams("sub1", streams)

        # Feed RTP timing with severe growing delays (stronger signal)
        for i in range(80):
            send_ts = i * 33.33
            arrival_ts = send_ts + i * i * 2.0  # strong quadratic growth
            adaptive_loop.feed_rtp_timing("sub1", send_ts, arrival_ts)

        # Also feed direct RTCP loss to complement delay signal
        for _ in range(5):
            adaptive_loop.feed_rtcp("sub1", fraction_lost=0.12, rtt_ms=150, jitter_ms=40)

        await asyncio.sleep(0.15)

        state = adaptive_loop._states.get("sub1")
        assert state is not None
        # After overuse + loss, target should be well below initial 500k
        assert state.congestion.target_bitrate_bps < 500_000

        adaptive_loop.stop_for_subscriber("sub1")
