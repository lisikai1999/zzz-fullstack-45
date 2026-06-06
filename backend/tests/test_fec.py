import pytest
from backend.app.resilience.fec_encoder import FECEncoder
from backend.app.resilience.fec_decoder import FECDecoder


class TestFECEncoder:
    def test_generates_fec_at_group_size(self):
        encoder = FECEncoder(group_size=3)
        assert encoder.add_packet(1, 1000, b"hello") is None
        assert encoder.add_packet(2, 2000, b"world") is None
        fec = encoder.add_packet(3, 3000, b"test!")
        assert fec is not None
        assert len(fec.protected_seqs) == 3
        assert fec.protected_seqs == [1, 2, 3]

    def test_xor_payload_correctness(self):
        encoder = FECEncoder(group_size=2)
        encoder.add_packet(1, 100, b"\x01\x02\x03")
        fec = encoder.add_packet(2, 200, b"\x04\x05\x06")
        assert fec is not None
        expected = bytes([0x01 ^ 0x04, 0x02 ^ 0x05, 0x03 ^ 0x06])
        assert fec.xor_payload == expected
        assert fec.xor_timestamp == 100 ^ 200

    def test_flush_partial_group(self):
        encoder = FECEncoder(group_size=5)
        encoder.add_packet(1, 100, b"abc")
        encoder.add_packet(2, 200, b"def")
        encoder.add_packet(3, 300, b"ghi")
        fec = encoder.flush()
        assert fec is not None
        assert len(fec.protected_seqs) == 3

    def test_flush_single_packet_returns_none(self):
        encoder = FECEncoder(group_size=5)
        encoder.add_packet(1, 100, b"abc")
        fec = encoder.flush()
        assert fec is None


class TestFECDecoder:
    def test_recovery_with_one_missing(self):
        encoder = FECEncoder(group_size=3)
        packets = [
            (1, 100, b"aaa"),
            (2, 200, b"bbb"),
            (3, 300, b"ccc"),
        ]
        encoder.add_packet(*packets[0])
        encoder.add_packet(*packets[1])
        fec = encoder.add_packet(*packets[2])

        decoder = FECDecoder()
        # Receive packets 1 and 3, lose packet 2
        decoder.register_fec_packet(fec)
        decoder.register_media_packet(1, 100, b"aaa")
        decoder.register_media_packet(3, 300, b"ccc")

        result = decoder.try_recover(2)
        assert result is not None
        recovered_ts, recovered_payload = result
        assert recovered_ts == 200
        assert recovered_payload == b"bbb"

    def test_cannot_recover_two_missing(self):
        encoder = FECEncoder(group_size=3)
        encoder.add_packet(1, 100, b"aaa")
        encoder.add_packet(2, 200, b"bbb")
        fec = encoder.add_packet(3, 300, b"ccc")

        decoder = FECDecoder()
        decoder.register_fec_packet(fec)
        decoder.register_media_packet(1, 100, b"aaa")
        # Missing both 2 and 3

        result = decoder.try_recover(2)
        assert result is None

    def test_no_loss_no_recovery_needed(self):
        encoder = FECEncoder(group_size=2)
        encoder.add_packet(1, 100, b"ab")
        fec = encoder.add_packet(2, 200, b"cd")

        decoder = FECDecoder()
        decoder.register_fec_packet(fec)
        decoder.register_media_packet(1, 100, b"ab")
        decoder.register_media_packet(2, 200, b"cd")

        result = decoder.try_recover(1)
        assert result is None  # Not missing
