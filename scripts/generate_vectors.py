#!/usr/bin/env python3
"""Generate the small human-auditable Project 2 golden-model vectors."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from golden_model.link import (  # noqa: E402
    corrupt_frame,
    packet_frame,
    packetize_messages,
    simulate_messages,
)
from golden_model.traffic import KV_CACHE_MESSAGES, MOE_MESSAGES, flatten  # noqa: E402

OUT = ROOT / "golden_model/vectors"
OUT.mkdir(parents=True, exist_ok=True)


def save(name, payload):
    (OUT / name).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


single_messages = [[0x11223344, 0xFFFFFFFE, 0, 1]]
single_packets = packetize_messages(single_messages)
save(
    "single_full_packet.json",
    {
        "name": "single_full_packet",
        "messages": single_messages,
        "expected_packets": [
            {
                "sequence": packet.sequence,
                "payload": list(packet.payload),
                "message_last": packet.message_last,
                "frame": packet_frame(packet),
            }
            for packet in single_packets
        ],
        "expected_delivered": flatten(single_messages),
    },
)

boundary_messages = [[0x10 + index for index in range(9)]]
boundary_packets = packetize_messages(boundary_messages)
save(
    "nine_word_message_boundary.json",
    {
        "name": "nine_word_message_boundary",
        "messages": boundary_messages,
        "expected_packet_lengths": [len(packet.payload) for packet in boundary_packets],
        "expected_message_last": [packet.message_last for packet in boundary_packets],
        "expected_frames": [packet_frame(packet) for packet in boundary_packets],
        "expected_delivered": flatten(boundary_messages),
    },
)

crc_packet = packetize_messages([[0x00000000, 0xFFFFFFFF]])[0]
save(
    "crc16_known_frame.json",
    {
        "name": "crc16_known_frame",
        "packet": {
            "sequence": crc_packet.sequence,
            "payload": list(crc_packet.payload),
            "message_last": crc_packet.message_last,
        },
        "expected_frame": packet_frame(crc_packet),
        "corrupted_frame": corrupt_frame(packet_frame(crc_packet), 1, 0),
    },
)

fault_messages = [
    [0xA0000000 + index for index in range(4)],
    [0xB0000000 + index for index in range(3)],
    [0xC0000000 + index for index in range(5)],
]
fault_plan = {
    0: ["corrupt"],
    1: ["drop"],
    2: ["lost_ack"],
    3: ["duplicate"],
}
delivered, transcript = simulate_messages(fault_messages, fault_plan)
save(
    "fault_recovery_exactly_once.json",
    {
        "name": "fault_recovery_exactly_once",
        "messages": fault_messages,
        "fault_plan": fault_plan,
        "expected_delivered": flatten(fault_messages),
        "model_delivered": delivered,
        "expected_outcomes": [entry.outcome for entry in transcript],
    },
)

wrap_messages = [[index] for index in range(6)]
wrap_packets = packetize_messages(wrap_messages, first_sequence=252)
save(
    "sequence_wraparound.json",
    {
        "name": "sequence_wraparound",
        "first_sequence": 252,
        "messages": wrap_messages,
        "expected_sequences": [packet.sequence for packet in wrap_packets],
        "expected_frames": [packet_frame(packet) for packet in wrap_packets],
    },
)

ai_packets = packetize_messages(KV_CACHE_MESSAGES + MOE_MESSAGES)
save(
    "ai_traffic_packet_manifest.json",
    {
        "name": "ai_traffic_packet_manifest",
        "kv_cache_messages": KV_CACHE_MESSAGES,
        "moe_messages": MOE_MESSAGES,
        "expected_total_words": len(flatten(KV_CACHE_MESSAGES + MOE_MESSAGES)),
        "expected_packet_count": len(ai_packets),
        "expected_sequences": [packet.sequence for packet in ai_packets],
        "expected_message_last": [packet.message_last for packet in ai_packets],
    },
)

print(f"Generated {len(list(OUT.glob('*.json')))} vectors in {OUT}")
