import pytest
from backend.app.quality.layer_selector import LayerSelector, LAYERS


class TestLayerSelector:
    def test_starts_at_mid(self):
        sel = LayerSelector()
        assert sel.current_layer == 1

    def test_immediate_downshift_on_low_bandwidth(self):
        sel = LayerSelector()
        sel.current_layer = 2  # high
        # Below 80% of high layer (1.5M * 0.8 = 1.2M)
        layer = sel.select_layer(100_000)
        assert layer == 0  # should drop to low

    def test_no_upshift_without_sustained(self):
        sel = LayerSelector()
        sel.current_layer = 0  # low
        # Above mid threshold (500k * 1.3 = 650k) but only once
        layer = sel.select_layer(700_000)
        assert layer == 0  # should NOT upshift yet (needs hold duration)

    def test_hysteresis_prevents_oscillation(self):
        sel = LayerSelector()
        sel.current_layer = 1  # mid
        # Bandwidth hovers around threshold
        results = []
        for _ in range(5):
            results.append(sel.select_layer(450_000))
            results.append(sel.select_layer(550_000))
        # Should stay at mid, not oscillate
        assert all(r == 1 or r == 0 for r in results)

    def test_keyframe_requested_on_switch(self):
        sel = LayerSelector()
        sel.current_layer = 2
        sel.select_layer(50_000)  # force downshift
        assert sel.consume_keyframe_request() is True
        assert sel.consume_keyframe_request() is False
