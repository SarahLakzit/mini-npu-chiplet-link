"""Directed and deterministic-random cocotb tests for the reliable link."""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from golden_model.link import packetize_messages  # noqa: E402
from golden_model.traffic import BURST_MESSAGES, KV_CACHE_MESSAGES, MOE_MESSAGES, flatten  # noqa: E402

RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)
BASE_SEED = int(os.environ.get("CHIPLET_LINK_BASE_SEED", "20261206"))
RANDOM_CASES = int(os.environ.get("CHIPLET_LINK_RANDOM_CASES", "120"))
METRICS = []


def flatten_with_lasts(messages):
    items = []
    for message in messages:
        for index, word in enumerate(message):
            items.append((word & 0xFFFFFFFF, int(index == len(message) - 1)))
    return items


class LinkHarness:
    def __init__(self, dut, seed=0):
        self.dut = dut
        self.rng = random.Random(seed)
        self.cycles = 0
        self.link_stall_cycles = 0
        self.output_stall_cycles = 0
        self.frame_active = False
        self.current_fault = "clean"
        self.current_sequence = None
        self.tx_beat_index = 0
        self.rx_frame = []
        self.duplicate_queue = []
        self.duplicate_index = 0
        self.duplicate_replaying = False
        self.pending_ack_action = None
        self.delayed_acks = []
        self.attempts = {}

    def snapshot(self):
        dut = self.dut
        return {
            "app_ready": int(dut.app_ready.value),
            "tx_frame_valid": int(dut.tx_frame_valid.value),
            "tx_frame_ready": int(dut.tx_frame_ready.value),
            "tx_frame_data": int(dut.tx_frame_data.value),
            "tx_frame_last": int(dut.tx_frame_last.value),
            "rx_frame_valid": int(dut.rx_frame_valid.value),
            "rx_frame_ready": int(dut.rx_frame_ready.value),
            "rx_frame_data": int(dut.rx_frame_data.value),
            "rx_frame_last": int(dut.rx_frame_last.value),
            "rx_ack_valid": int(dut.rx_ack_valid.value),
            "rx_ack_seq": int(dut.rx_ack_seq.value),
            "out_valid": int(dut.out_valid.value),
            "out_ready": int(dut.out_ready.value),
            "out_data": int(dut.out_data.value),
            "out_last": int(dut.out_last.value),
        }

    async def cycle(self, app, tx_ready, rx_frame, tx_ack, out_ready):
        await FallingEdge(self.dut.clk)
        self.dut.app_valid.value = app[0]
        self.dut.app_data.value = app[1]
        self.dut.app_last.value = app[2]
        self.dut.tx_frame_ready.value = tx_ready
        self.dut.rx_frame_valid.value = rx_frame[0]
        self.dut.rx_frame_data.value = rx_frame[1]
        self.dut.rx_frame_last.value = rx_frame[2]
        self.dut.tx_ack_valid.value = tx_ack[0]
        self.dut.tx_ack_seq.value = tx_ack[1]
        self.dut.out_ready.value = out_ready
        await ReadOnly()
        pre = self.snapshot()
        await RisingEdge(self.dut.clk)
        await ReadOnly()
        post = self.snapshot()
        self.cycles += 1
        return pre, post

    async def reset(self):
        # Return from ReadOnly before changing reset; drive it on a falling edge.
        await FallingEdge(self.dut.clk)
        self.dut.rst_n.value = 0
        for _ in range(2):
            await self.cycle((0, 0, 0), 0, (0, 0, 0), (0, 0), 0)
        await FallingEdge(self.dut.clk)
        self.dut.rst_n.value = 1
        _, post = await self.cycle((0, 0, 0), 0, (0, 0, 0), (0, 0), 0)
        assert post["app_ready"] == 1
        assert post["out_valid"] == 0
        assert post["tx_frame_valid"] == 0

    def choose_fault(self, sequence, fault_plan, random_faults):
        attempt = self.attempts.get(sequence, 0)
        self.attempts[sequence] = attempt + 1
        planned = fault_plan.get(sequence, []) if fault_plan else []
        if attempt < len(planned):
            return planned[attempt]
        if random_faults and attempt == 0:
            roll = self.rng.random()
            if roll < 0.07:
                return "drop"
            if roll < 0.14:
                return "corrupt"
            if roll < 0.19:
                return "lost_ack"
            if roll < 0.23:
                return "duplicate"
        return "clean"

    async def run_transfer(
        self,
        name,
        messages,
        fault_plan=None,
        random_faults=False,
        output_stall_probability=0.0,
        link_stall_probability=0.0,
    ):
        expected = flatten_with_lasts(messages)
        expected_packets = packetize_messages(messages)
        delivered = []
        position = 0
        app_offer = None
        app_was_stalled = False
        out_was_stalled = False
        previous_out = None
        watchdog = 5000 + 300 * len(expected_packets) + 30 * len(expected)

        await self.reset()
        while (
            position < len(expected)
            or len(delivered) < len(expected)
            or int(self.dut.tx_packets_accepted.value) < len(expected_packets)
        ):
            if self.cycles >= watchdog:
                raise AssertionError(f"{name}: watchdog expired after {self.cycles} cycles")

            # Offer each application word until the sender accepts it.
            if app_was_stalled and app_offer is not None:
                app = app_offer
            elif position < len(expected):
                app = (1, *expected[position])
                app_offer = app
            else:
                app = (0, 0, 0)
                app_offer = None

            current_tx_valid = int(self.dut.tx_frame_valid.value)
            current_tx_data = int(self.dut.tx_frame_data.value)
            current_tx_last = int(self.dut.tx_frame_last.value)
            current_rx_ready = int(self.dut.rx_frame_ready.value)

            if current_tx_valid and not self.frame_active:
                self.current_sequence = (current_tx_data >> 24) & 0xFF
                self.current_fault = self.choose_fault(
                    self.current_sequence, fault_plan, random_faults
                )
                self.frame_active = True
                self.tx_beat_index = 0
                # A new TX header may appear while an older duplicate replay is
                # still occupying the RX channel. Do not erase that replay.
                if not self.duplicate_queue:
                    self.rx_frame = []

            tx_ready = 0
            rx_frame = (0, 0, 0)
            if self.duplicate_queue:
                # Replay the captured frame before allowing a newer frame.
                self.duplicate_replaying = True
                duplicate = self.duplicate_queue[self.duplicate_index]
                rx_frame = (1, duplicate, int(self.duplicate_index == 5))
                tx_ready = 0
            elif current_tx_valid:
                if self.current_fault == "drop":
                    tx_ready = 1
                    rx_frame = (0, 0, 0)
                else:
                    stalled = (
                        link_stall_probability
                        and self.rng.random() < link_stall_probability
                    )
                    tx_ready = int(current_rx_ready and not stalled)
                    if not tx_ready:
                        self.link_stall_cycles += 1
                    data = current_tx_data
                    if self.current_fault == "corrupt" and self.tx_beat_index == 1:
                        data ^= 1
                    rx_frame = (
                        int(tx_ready and current_tx_valid),
                        data,
                        current_tx_last,
                    )

            # ACK return path: pass, drop once, or delay deterministically.
            tx_ack = (0, 0)
            current_rx_ack_valid = int(self.dut.rx_ack_valid.value)
            current_rx_ack_seq = int(self.dut.rx_ack_seq.value)
            due_ack = None
            if self.delayed_acks and self.delayed_acks[0][0] <= self.cycles:
                due_ack = self.delayed_acks.pop(0)[1]
            if due_ack is not None:
                tx_ack = (1, due_ack)
            elif current_rx_ack_valid:
                if self.pending_ack_action == "lost_ack":
                    tx_ack = (0, 0)
                    self.pending_ack_action = None
                elif self.pending_ack_action and self.pending_ack_action.startswith("delay_ack"):
                    delay = int(self.pending_ack_action.split(":")[1])
                    self.delayed_acks.append((self.cycles + delay, current_rx_ack_seq))
                    self.pending_ack_action = None
                else:
                    tx_ack = (1, current_rx_ack_seq)

            if out_was_stalled:
                out_ready = 0 if self.rng.random() < 0.5 else 1
            elif output_stall_probability:
                out_ready = int(self.rng.random() >= output_stall_probability)
            else:
                out_ready = 1
            if not out_ready and int(self.dut.out_valid.value):
                self.output_stall_cycles += 1

            pre, post = await self.cycle(app, tx_ready, rx_frame, tx_ack, out_ready)

            app_fire = pre["app_ready"] and app[0]
            if app_fire:
                position += 1
                app_was_stalled = False
            else:
                app_was_stalled = bool(app[0])

            tx_fire = pre["tx_frame_valid"] and pre["tx_frame_ready"]
            rx_fire = pre["rx_frame_valid"] and pre["rx_frame_ready"]
            if tx_fire:
                if pre["tx_frame_last"]:
                    if self.current_fault in ("lost_ack",) or self.current_fault.startswith("delay_ack"):
                        self.pending_ack_action = self.current_fault
                    self.frame_active = False
                    self.tx_beat_index = 0
                else:
                    self.tx_beat_index += 1
            if rx_fire:
                self.rx_frame.append(pre["rx_frame_data"])
                if pre["rx_frame_last"]:
                    assert len(self.rx_frame) == 6, (
                        f"{name}: RX frame had {len(self.rx_frame)} beats; "
                        f"fault={self.current_fault} sequence={self.current_sequence} "
                        f"duplicate_index={self.duplicate_index} queue={len(self.duplicate_queue)} "
                        f"data=0x{pre['rx_frame_data']:08x}"
                    )
                    if self.current_fault == "duplicate" and not self.duplicate_queue:
                        self.duplicate_queue = list(self.rx_frame)
                        self.duplicate_index = 0
                        self.duplicate_replaying = False
                    self.rx_frame = []
                elif len(self.rx_frame) > 6:
                    raise AssertionError(f"{name}: frame exceeded six beats")

            if self.duplicate_queue and rx_fire and self.duplicate_replaying:
                self.duplicate_index += 1
                if self.duplicate_index == 6:
                    self.duplicate_queue = []
                    self.duplicate_index = 0
                    self.duplicate_replaying = False

            if pre["out_valid"] and not pre["out_ready"]:
                if out_was_stalled and previous_out is not None:
                    current = (pre["out_valid"], pre["out_data"], pre["out_last"])
                    assert current == previous_out, f"{name}: output changed while stalled"
            if pre["out_valid"] and pre["out_ready"]:
                expected_word, expected_last = expected[len(delivered)]
                assert pre["out_data"] == expected_word, (
                    f"{name}: word {len(delivered)} expected 0x{expected_word:08x}, "
                    f"got 0x{pre['out_data']:08x}"
                )
                assert pre["out_last"] == expected_last, (
                    f"{name}: message boundary mismatch at word {len(delivered)}"
                )
                delivered.append(pre["out_data"])
            previous_out = (pre["out_valid"], pre["out_data"], pre["out_last"])
            out_was_stalled = bool(pre["out_valid"] and not pre["out_ready"])

        stats = {
            "tx_packets_accepted": int(self.dut.tx_packets_accepted.value),
            "tx_frame_attempts": int(self.dut.tx_frame_attempts.value),
            "tx_retransmissions": int(self.dut.tx_retransmissions.value),
            "rx_packets_accepted": int(self.dut.rx_packets_accepted.value),
            "rx_duplicates_suppressed": int(self.dut.rx_duplicates_suppressed.value),
            "rx_crc_errors": int(self.dut.rx_crc_errors.value),
            "rx_invalid_headers": int(self.dut.rx_invalid_headers.value),
            "rx_delivered_words": int(self.dut.rx_delivered_words.value),
        }
        assert delivered == [word for word, _ in expected]
        assert stats["tx_packets_accepted"] == len(expected_packets)
        assert stats["rx_packets_accepted"] == len(expected_packets)
        assert stats["rx_delivered_words"] == len(expected)
        assert stats["rx_invalid_headers"] == 0

        record = {
            "name": name,
            "messages": len(messages),
            "words": len(expected),
            "packets": len(expected_packets),
            "cycles": self.cycles,
            "link_stall_cycles": self.link_stall_cycles,
            "output_stall_cycles": self.output_stall_cycles,
            **stats,
        }
        METRICS.append(record)
        with (RESULTS / "link_metrics.json").open("w", encoding="utf-8") as handle:
            json.dump(METRICS, handle, indent=2)
            handle.write("\n")
        return record


async def start_clock(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    dut.app_valid.value = 0
    dut.app_data.value = 0
    dut.app_last.value = 0
    dut.tx_frame_ready.value = 0
    dut.rx_frame_valid.value = 0
    dut.rx_frame_data.value = 0
    dut.rx_frame_last.value = 0
    dut.tx_ack_valid.value = 0
    dut.tx_ack_seq.value = 0
    dut.out_ready.value = 0


@cocotb.test()
async def clean_packet_and_boundary_tests(dut):
    await start_clock(dut)
    harness = LinkHarness(dut, seed=BASE_SEED)
    await harness.run_transfer("clean_single_full_packet", [[0x11223344, 0xFFFFFFFE, 0, 1]])
    harness = LinkHarness(dut, seed=BASE_SEED + 1)
    await harness.run_transfer("clean_nine_word_boundaries", [[0x10 + i for i in range(9)]])


@cocotb.test()
async def directed_fault_recovery_test(dut):
    await start_clock(dut)
    messages = [
        [0xA0000000 + i for i in range(4)],
        [0xB0000000 + i for i in range(3)],
        [0xC0000000 + i for i in range(5)],
    ]
    # Put the explicit duplicate on a non-final packet so the replay is observed
    # before the transfer can finish. The lost-ACK duplicate is on the final packet.
    fault_plan = {0: ["corrupt"], 1: ["drop"], 2: ["duplicate"], 3: ["lost_ack"]}
    harness = LinkHarness(dut, seed=BASE_SEED + 2)
    record = await harness.run_transfer("directed_loss_corruption_retry_duplicate", messages, fault_plan)
    assert record["tx_retransmissions"] == 3
    assert record["rx_crc_errors"] == 1
    assert record["rx_duplicates_suppressed"] == 2


@cocotb.test()
async def backpressure_and_delayed_ack_test(dut):
    await start_clock(dut)
    messages = [[0x50000000 + i for i in range(8)], [0x60000000 + i for i in range(2)]]
    fault_plan = {1: ["delay_ack:3"]}
    harness = LinkHarness(dut, seed=BASE_SEED + 3)
    record = await harness.run_transfer(
        "backpressure_and_delayed_ack",
        messages,
        fault_plan,
        output_stall_probability=0.45,
        link_stall_probability=0.20,
    )
    assert record["output_stall_cycles"] > 0
    assert record["tx_retransmissions"] == 0


@cocotb.test()
async def ai_style_traffic_test(dut):
    await start_clock(dut)
    messages = KV_CACHE_MESSAGES + MOE_MESSAGES
    fault_plan = {2: ["corrupt"], 7: ["lost_ack"], 12: ["duplicate"]}
    harness = LinkHarness(dut, seed=BASE_SEED + 4)
    record = await harness.run_transfer("kv_cache_and_moe_faults", messages, fault_plan, output_stall_probability=0.2)
    assert record["words"] == 68
    assert record["packets"] == 17
    assert record["rx_crc_errors"] == 1
    assert record["rx_duplicates_suppressed"] == 2


@cocotb.test()
async def heavy_burst_and_sequence_wrap_test(dut):
    await start_clock(dut)
    harness = LinkHarness(dut, seed=BASE_SEED + 5)
    await harness.run_transfer(
        "heavy_burst_backpressure",
        BURST_MESSAGES,
        output_stall_probability=0.35,
        link_stall_probability=0.15,
    )

    wrap_message = [[(0x70000000 + i) & 0xFFFFFFFF for i in range(1024)]]
    harness = LinkHarness(dut, seed=BASE_SEED + 6)
    record = await harness.run_transfer("sequence_wraparound_256_packets", wrap_message)
    assert record["packets"] == 256
    assert int(dut.tx_packets_accepted.value) == 256


@cocotb.test()
async def deterministic_random_fault_regression(dut):
    await start_clock(dut)
    passed = []
    for case_index in range(RANDOM_CASES):
        seed = BASE_SEED + 100 + case_index
        rng = random.Random(seed)
        messages = []
        for _ in range(rng.randint(1, 5)):
            length = rng.randint(1, 24)
            messages.append([rng.getrandbits(32) for _ in range(length)])
        harness = LinkHarness(dut, seed=seed ^ 0x5A5A5A5A)
        record = await harness.run_transfer(
            f"random_{case_index:03d}_seed_{seed}",
            messages,
            random_faults=True,
            output_stall_probability=0.25,
            link_stall_probability=0.12,
        )
        passed.append({"case_index": case_index, "seed": seed, **record})
        if (case_index + 1) % 25 == 0:
            print(f"LINK_RANDOM_PROGRESS passed={case_index + 1}/{RANDOM_CASES}")

    payload = {"base_seed": BASE_SEED, "case_count": RANDOM_CASES, "cases": passed}
    (RESULTS / "link_random_seeds.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    print(f"LINK_RANDOM_REGRESSION_PASS cases={RANDOM_CASES}")
