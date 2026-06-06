import pytest
from backend.app.resilience.nack_handler import NACKHandler


class TestNACKHandler:
    def test_no_gap_no_nack(self):
        handler = NACKHandler()
        nacks = handler.on_packet_received(1)
        assert nacks == []
        nacks = handler.on_packet_received(2)
        assert nacks == []
        nacks = handler.on_packet_received(3)
        assert nacks == []

    def test_single_gap_detected(self):
        handler = NACKHandler()
        handler.on_packet_received(1)
        handler.on_packet_received(2)
        nacks = handler.on_packet_received(4)  # gap at 3
        assert 3 in nacks

    def test_multiple_gaps(self):
        handler = NACKHandler()
        handler.on_packet_received(1)
        nacks = handler.on_packet_received(5)  # gaps at 2, 3, 4
        assert set(nacks) == {2, 3, 4}

    def test_buffer_and_retransmit(self):
        handler = NACKHandler()
        handler.buffer_packet(1, b"packet1")
        handler.buffer_packet(2, b"packet2")
        handler.buffer_packet(3, b"packet3")

        assert handler.get_retransmit_packet(2) == b"packet2"
        assert handler.get_retransmit_packet(99) is None

    def test_pending_nacks_cleared(self):
        handler = NACKHandler()
        handler.on_packet_received(1)
        handler.on_packet_received(3)  # gap
        nacks = handler.get_pending_nacks()
        assert 2 in nacks
        # Second call should be empty
        assert handler.get_pending_nacks() == []

    def test_out_of_order_no_false_nack(self):
        handler = NACKHandler()
        handler.on_packet_received(1)
        handler.on_packet_received(3)
        handler.on_packet_received(2)  # late arrival
        # 2 was already NACKed but now it's received
        handler.on_retransmit_received(2)
