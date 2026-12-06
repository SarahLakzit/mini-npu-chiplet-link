"""Exact software model for the Project 2 reliable chiplet link.

The model uses only Python integers and implements docs/link_contract.md.
It is the trusted answer key for packetization, CRC, retry, duplicate
suppression, ordering, buffers, and message boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

MAX_PAYLOAD_WORDS = 4
FRAME_BEATS = 6
TIMEOUT_CYCLES = 16
CRC_INITIAL = 0xFFFF
CRC_POLYNOMIAL = 0x1021
WORD_MASK = 0xFFFFFFFF


@dataclass(frozen=True)
class Packet:
    sequence: int
    payload: tuple[int, ...]
    message_last: bool

    def __post_init__(self) -> None:
        if not 0 <= self.sequence <= 255:
            raise ValueError(f"sequence {self.sequence} is outside 0..255")
        if not 1 <= len(self.payload) <= MAX_PAYLOAD_WORDS:
            raise ValueError(
                f"payload has {len(self.payload)} words; allowed range is 1..4"
            )
        for index, word in enumerate(self.payload):
            if not isinstance(word, int) or isinstance(word, bool):
                raise TypeError(f"payload word {index} is not an integer")
            if not 0 <= word <= WORD_MASK:
                raise ValueError(
                    f"payload word {index} value {word} is outside uint32"
                )


@dataclass(frozen=True)
class TranscriptEntry:
    sequence: int
    attempt: int
    fault: str
    outcome: str
    delivered_words: tuple[int, ...] = ()
    duplicate_suppressed: bool = False


def word32(value: int) -> int:
    """Return the low 32 bits used by the hardware stream."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"stream value {value!r} is not an integer")
    return value & WORD_MASK


def crc16_update(crc: int, word: int) -> int:
    """Update CRC-16-CCITT with one 32-bit beat, MSB first."""
    if not 0 <= crc <= 0xFFFF:
        raise ValueError(f"CRC state {crc} is outside uint16")
    word = word32(word)
    for bit_index in range(31, -1, -1):
        bit = (word >> bit_index) & 1
        top = (crc >> 15) & 1
        crc = ((crc << 1) & 0xFFFF) | (bit ^ top)
        if top:
            crc ^= CRC_POLYNOMIAL
    return crc


def make_header(sequence: int, payload_length: int, message_last: bool) -> int:
    if not 0 <= sequence <= 255:
        raise ValueError(f"sequence {sequence} is outside 0..255")
    if not 1 <= payload_length <= MAX_PAYLOAD_WORDS:
        raise ValueError(f"payload length {payload_length} is outside 1..4")
    return (sequence << 24) | (payload_length << 21) | (int(bool(message_last)) << 20)


def split_header(header: int) -> tuple[int, int, bool]:
    header = word32(header)
    sequence = (header >> 24) & 0xFF
    payload_length = (header >> 21) & 0x7
    message_last = bool((header >> 20) & 1)
    reserved = header & 0xFFFFF
    if reserved:
        raise ValueError(f"header reserved bits are nonzero: 0x{header:08x}")
    if not 1 <= payload_length <= MAX_PAYLOAD_WORDS:
        raise ValueError(f"header payload length {payload_length} is invalid")
    return sequence, payload_length, message_last


def packet_crc(packet: Packet) -> int:
    crc = CRC_INITIAL
    crc = crc16_update(
        crc, make_header(packet.sequence, len(packet.payload), packet.message_last)
    )
    padded = list(packet.payload) + [0] * (MAX_PAYLOAD_WORDS - len(packet.payload))
    for word in padded:
        crc = crc16_update(crc, word)
    return crc


def packet_frame(packet: Packet) -> list[int]:
    """Return the exact six 32-bit frame beats."""
    padded = list(packet.payload) + [0] * (MAX_PAYLOAD_WORDS - len(packet.payload))
    return [
        make_header(packet.sequence, len(packet.payload), packet.message_last),
        *padded,
        packet_crc(packet),
    ]


def packetize_message(words: Iterable[int], first_sequence: int) -> tuple[list[Packet], int]:
    """Split one logical message into packets and return the next sequence."""
    values = [word32(word) for word in words]
    if not values:
        raise ValueError("a message must contain at least one word")
    packets = []
    sequence = first_sequence
    for start in range(0, len(values), MAX_PAYLOAD_WORDS):
        chunk = values[start : start + MAX_PAYLOAD_WORDS]
        message_last = start + MAX_PAYLOAD_WORDS >= len(values)
        packets.append(Packet(sequence, tuple(chunk), message_last))
        sequence = (sequence + 1) & 0xFF
    return packets, sequence


def packetize_messages(messages: Iterable[Iterable[int]], first_sequence: int = 0) -> list[Packet]:
    packets: list[Packet] = []
    sequence = first_sequence
    for message in messages:
        message_packets, sequence = packetize_message(message, sequence)
        packets.extend(message_packets)
    return packets


def parse_frame(frame: Iterable[int]) -> Packet:
    beats = [word32(beat) for beat in frame]
    if len(beats) != FRAME_BEATS:
        raise ValueError(f"frame has {len(beats)} beats; expected 6")
    sequence, payload_length, message_last = split_header(beats[0])
    packet = Packet(sequence, tuple(beats[1 : 1 + payload_length]), message_last)
    expected_crc = packet_crc(packet)
    actual_crc = beats[5] & 0xFFFF
    if beats[5] >> 16:
        raise ValueError("CRC beat high bits are nonzero")
    if actual_crc != expected_crc:
        raise ValueError(
            f"CRC mismatch: expected 0x{expected_crc:04x}, got 0x{actual_crc:04x}"
        )
    return packet


def corrupt_frame(frame: Iterable[int], beat: int, bit: int) -> list[int]:
    """Flip one bit for deterministic fault-injection tests."""
    beats = [word32(value) for value in frame]
    if len(beats) != FRAME_BEATS:
        raise ValueError(f"frame has {len(beats)} beats; expected 6")
    if not 0 <= beat < FRAME_BEATS:
        raise ValueError(f"corruption beat {beat} is outside 0..5")
    if not 0 <= bit < 32:
        raise ValueError(f"corruption bit {bit} is outside 0..31")
    beats[beat] ^= 1 << bit
    return beats


def simulate_messages(
    messages: Iterable[Iterable[int]], fault_plan: dict[int, list[str]] | None = None
) -> tuple[list[int], list[TranscriptEntry]]:
    """Simulate the stop-and-wait contract with deterministic packet faults.

    fault_plan maps a packet sequence to faults applied to successive attempts.
    Supported faults are ``drop``, ``corrupt``, ``duplicate``, and ``lost_ack``.
    A missing plan entry means a clean attempt.
    """
    packets = packetize_messages(messages)
    plan = fault_plan or {}
    expected_sequence = 0
    delivered: list[int] = []
    transcript: list[TranscriptEntry] = []

    for packet in packets:
        attempt = 0
        while True:
            faults = plan.get(packet.sequence, [])
            fault = faults[attempt] if attempt < len(faults) else "clean"

            if fault == "drop":
                transcript.append(
                    TranscriptEntry(packet.sequence, attempt, fault, "frame_dropped")
                )
            elif fault == "corrupt":
                transcript.append(
                    TranscriptEntry(packet.sequence, attempt, fault, "crc_rejected")
                )
            elif fault == "lost_ack":
                # The receiver delivered the packet, but the sender resends it.
                delivered.extend(packet.payload)
                transcript.append(
                    TranscriptEntry(
                        packet.sequence,
                        attempt,
                        fault,
                        "delivered_ack_lost",
                        packet.payload,
                    )
                )
                transcript.append(
                    TranscriptEntry(
                        packet.sequence,
                        attempt + 1,
                        "retransmission",
                        "duplicate_suppressed",
                        duplicate_suppressed=True,
                    )
                )
                expected_sequence = (expected_sequence + 1) & 0xFF
                break
            elif fault == "duplicate":
                delivered.extend(packet.payload)
                transcript.append(
                    TranscriptEntry(
                        packet.sequence, attempt, fault, "delivered", packet.payload
                    )
                )
                transcript.append(
                    TranscriptEntry(
                        packet.sequence,
                        attempt,
                        "duplicate_frame",
                        "duplicate_suppressed",
                        duplicate_suppressed=True,
                    )
                )
                expected_sequence = (expected_sequence + 1) & 0xFF
                break
            elif fault == "clean":
                delivered.extend(packet.payload)
                transcript.append(
                    TranscriptEntry(
                        packet.sequence, attempt, fault, "delivered", packet.payload
                    )
                )
                expected_sequence = (expected_sequence + 1) & 0xFF
                break
            else:
                raise ValueError(f"unsupported fault {fault!r}")

            attempt += 1
            if attempt > 20:
                raise RuntimeError("fault plan caused an unrealistic retry loop")

    if expected_sequence != (len(packets) & 0xFF):
        raise AssertionError("receiver sequence did not advance correctly")
    return delivered, transcript
