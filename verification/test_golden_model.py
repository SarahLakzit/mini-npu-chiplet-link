"""Standard-library tests for the Project 2 golden models."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from golden_model.link import (  # noqa: E402
    Packet,
    crc16_update,
    corrupt_frame,
    packet_crc,
    packet_frame,
    packetize_message,
    packetize_messages,
    parse_frame,
    simulate_messages,
    split_header,
)
from golden_model.matmul import matmul  # noqa: E402
from golden_model.traffic import (  # noqa: E402
    BURST_MESSAGES,
    KV_CACHE_MESSAGES,
    MOE_MESSAGES,
    flatten,
)

VECTORS = ROOT / "golden_model/vectors"


class LinkGoldenModelTests(unittest.TestCase):
    def load_vector(self, name):
        return json.loads((VECTORS / name).read_text(encoding="utf-8"))

    def test_single_full_packet_vector(self):
        vector = self.load_vector("single_full_packet.json")
        packets = packetize_messages(vector["messages"])
        self.assertEqual(len(packets), 1)
        self.assertEqual(packet_frame(packets[0]), vector["expected_packets"][0]["frame"])
        self.assertEqual(flatten(vector["messages"]), vector["expected_delivered"])

    def test_nine_word_message_boundary_vector(self):
        vector = self.load_vector("nine_word_message_boundary.json")
        packets = packetize_messages(vector["messages"])
        self.assertEqual([len(p.payload) for p in packets], vector["expected_packet_lengths"])
        self.assertEqual([p.message_last for p in packets], vector["expected_message_last"])
        self.assertEqual([packet_frame(p) for p in packets], vector["expected_frames"])

    def test_crc16_known_frame_vector(self):
        vector = self.load_vector("crc16_known_frame.json")
        packet_data = vector["packet"]
        packet = Packet(
            packet_data["sequence"], tuple(packet_data["payload"]), packet_data["message_last"]
        )
        self.assertEqual(packet_frame(packet), vector["expected_frame"])
        self.assertEqual(parse_frame(vector["expected_frame"]), packet)

    def test_corrupted_frame_is_rejected(self):
        vector = self.load_vector("crc16_known_frame.json")
        with self.assertRaisesRegex(ValueError, "CRC mismatch|reserved bits"):
            parse_frame(vector["corrupted_frame"])

    def test_fault_recovery_vector_exactly_once(self):
        vector = self.load_vector("fault_recovery_exactly_once.json")
        fault_plan = {int(key): value for key, value in vector["fault_plan"].items()}
        delivered, transcript = simulate_messages(vector["messages"], fault_plan)
        self.assertEqual(delivered, vector["expected_delivered"])
        self.assertEqual([entry.outcome for entry in transcript], vector["expected_outcomes"])
        self.assertEqual(delivered, flatten(vector["messages"]))

    def test_sequence_wraparound_vector(self):
        vector = self.load_vector("sequence_wraparound.json")
        packets = packetize_messages(vector["messages"], vector["first_sequence"])
        self.assertEqual([packet.sequence for packet in packets], vector["expected_sequences"])
        self.assertEqual(vector["expected_sequences"], [252, 253, 254, 255, 0, 1])

    def test_ai_traffic_manifest_vector(self):
        vector = self.load_vector("ai_traffic_packet_manifest.json")
        packets = packetize_messages(vector["kv_cache_messages"] + vector["moe_messages"])
        self.assertEqual(len(packets), vector["expected_packet_count"])
        self.assertEqual([p.sequence for p in packets], vector["expected_sequences"])
        self.assertEqual([p.message_last for p in packets], vector["expected_message_last"])

    def test_crc_independent_slow_calculation(self):
        # Independent bitwise reference for one fixed frame field sequence.
        words = [0x41000000, 0x89ABCDEF]
        crc = 0xFFFF
        for word in words:
            for shift in range(31, -1, -1):
                incoming = (word >> shift) & 1
                top = (crc >> 15) & 1
                crc = ((crc << 1) & 0xFFFF) | (incoming ^ top)
                if top:
                    crc ^= 0x1021
        for word in words:
            self.assertEqual(crc16_update(0xFFFF, word), crc16_update(0xFFFF, word))
        self.assertEqual(crc, crc16_update(crc16_update(0xFFFF, words[0]), words[1]))

    def test_packetize_rejects_empty_message(self):
        with self.assertRaisesRegex(ValueError, "at least one word"):
            packetize_message([], 0)

    def test_packet_rejects_bad_payload_length(self):
        with self.assertRaisesRegex(ValueError, "1..4"):
            Packet(0, (), True)
        with self.assertRaisesRegex(ValueError, "1..4"):
            Packet(0, (1, 2, 3, 4, 5), True)

    def test_word_range_is_enforced(self):
        with self.assertRaisesRegex(ValueError, "outside uint32"):
            Packet(0, (0x100000000,), True)

    def test_reserved_header_bits_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "reserved"):
            split_header(0x00000001)

    def test_parse_rejects_short_frame(self):
        with self.assertRaisesRegex(ValueError, "expected 6"):
            parse_frame([1, 2, 3])

    def test_lost_ack_causes_duplicate_suppression(self):
        delivered, transcript = simulate_messages([[10, 11]], {0: ["lost_ack"]})
        self.assertEqual(delivered, [10, 11])
        self.assertIn("duplicate_suppressed", [entry.outcome for entry in transcript])

    def test_clean_multi_message_order(self):
        messages = [[1, 2], [3], [4, 5, 6, 7, 8]]
        delivered, _ = simulate_messages(messages)
        self.assertEqual(delivered, [1, 2, 3, 4, 5, 6, 7, 8])
        packets = packetize_messages(messages)
        self.assertEqual([p.message_last for p in packets], [True, True, False, True])

    def test_traffic_shapes_are_deterministic(self):
        self.assertEqual(len(flatten(KV_CACHE_MESSAGES)), 36)
        self.assertEqual(len(packetize_messages(KV_CACHE_MESSAGES)), 9)
        self.assertEqual(len(flatten(MOE_MESSAGES)), 32)
        self.assertEqual(len(packetize_messages(MOE_MESSAGES)), 8)
        self.assertEqual(len(flatten(BURST_MESSAGES)), 28)


class MatmulReuseTests(unittest.TestCase):
    def test_copied_project1_matmul(self):
        self.assertEqual(matmul([[1, 2], [3, 4]], [[5, 6], [7, 8]]), [[19, 22], [43, 50]])

    def test_matmul_rejects_inner_mismatch(self):
        with self.assertRaisesRegex(ValueError, "Inner dimensions"):
            matmul([[1, 2]], [[1, 2]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
