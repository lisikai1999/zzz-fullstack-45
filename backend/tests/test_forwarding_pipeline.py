"""
Integration test: validates the forwarding pipeline applies
network shaping and resilience in the actual packet path.
"""
import pytest
import asyncio

from backend.app.sfu.forwarding_pipeline import ForwardingPipeline, PipelineManager
from backend.app.sfu.track_router import NetworkShapeConfig
from backend.app.resilience.strategy import ResilienceConfig, Strategy


class TestForwardingPipeline:
    @pytest.mark.asyncio
    async def test_no_shaping_passes_all_packets(self):
        pipeline = ForwardingPipeline("track1", "sub1")
        results = []
        for i in range(20):
            out = await pipeline.process_outgoing(i, i * 1000, b"data")
            results.extend(out)
        # All 20 packets should pass through
        assert len(results) == 20

    @pytest.mark.asyncio
    async def test_network_shaping_drops_packets(self):
        pipeline = ForwardingPipeline("track1", "sub1")
        pipeline.update_network_shape(NetworkShapeConfig(
            bandwidth_kbps=500, loss_pct=50.0, delay_ms=0, enabled=True
        ))

        passed = 0
        for i in range(100):
            out = await pipeline.process_outgoing(i, i * 1000, b"data")
            passed += len(out)

        # With 50% loss, roughly 40-60 packets should pass
        assert 20 < passed < 80

    @pytest.mark.asyncio
    async def test_fec_generates_recovery_packets(self):
        pipeline = ForwardingPipeline("track1", "sub1")
        pipeline.update_resilience_config(ResilienceConfig(
            strategy=Strategy.FEC_ONLY,
            fec_group_size=3,
            fec_overhead_pct=0.33,
            nack_buffer_size=0,
        ))

        all_output = []
        for i in range(9):
            out = await pipeline.process_outgoing(i, i * 1000, b"payload")
            all_output.extend(out)

        # 9 media packets + 3 FEC packets (one per group of 3)
        media_count = sum(1 for p in all_output if not p.is_fec)
        fec_count = sum(1 for p in all_output if p.is_fec)
        assert media_count == 9
        assert fec_count == 3

    @pytest.mark.asyncio
    async def test_nack_retransmission(self):
        pipeline = ForwardingPipeline("track1", "sub1")
        pipeline.update_resilience_config(ResilienceConfig(
            strategy=Strategy.NACK_ONLY,
            fec_group_size=0,
            fec_overhead_pct=0.0,
            nack_buffer_size=300,
        ))

        # Buffer some packets
        for i in range(10):
            await pipeline.process_outgoing(i, i * 1000, f"pkt{i}".encode())

        # Request retransmit of seq 3 and 7
        retransmits = await pipeline.handle_nack_request([3, 7])
        assert len(retransmits) == 2
        assert retransmits[0].seq_num == 3
        assert retransmits[1].seq_num == 7

    @pytest.mark.asyncio
    async def test_strategy_change_updates_pipeline(self):
        manager = PipelineManager()
        p1 = manager.get_or_create("sub1", "track1")
        p2 = manager.get_or_create("sub1", "track2")

        config = ResilienceConfig(
            strategy=Strategy.NACK_AND_FEC,
            fec_group_size=4,
            fec_overhead_pct=0.25,
            nack_buffer_size=500,
        )
        manager.update_resilience_for_subscriber("sub1", config)

        assert p1._current_config.strategy == Strategy.NACK_AND_FEC
        assert p2._current_config.strategy == Strategy.NACK_AND_FEC
        assert p1._fec_encoder.group_size == 4

    @pytest.mark.asyncio
    async def test_network_shape_propagates_to_all_pipelines(self):
        manager = PipelineManager()
        p1 = manager.get_or_create("sub1", "track1")
        p2 = manager.get_or_create("sub1", "track2")

        shape = NetworkShapeConfig(
            bandwidth_kbps=200, loss_pct=10.0, delay_ms=100, enabled=True
        )
        manager.update_network_shape_for_subscriber("sub1", shape)

        assert p1._network_shape.enabled is True
        assert p1._network_shape.loss_pct == 10.0
        assert p2._network_shape.delay_ms == 100
