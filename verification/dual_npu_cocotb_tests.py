"""End-to-end test: NPU0 result crosses the reliable link into NPU1."""

import json
from pathlib import Path
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from golden_model.matmul import matmul  # noqa: E402

RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)

A0 = [
    [1, 0, 2, 1],
    [0, 1, 1, 2],
    [1, 1, 0, 1],
    [2, 0, 1, 0],
]
B0 = [
    [1, 0, 1, 2],
    [0, 1, 1, 0],
    [1, 1, 0, 1],
    [0, 2, 1, 1],
]
B1 = [
    [1, 0, 2, 1],
    [0, 1, 1, 0],
    [1, 0, 1, 1],
    [0, 1, 0, 2],
]


def a_stream(matrix):
    return [(matrix[row][column], int(row == 3 and column == 3)) for row in range(4) for column in range(4)]


def b_stream(matrix):
    # Project 1 B tiles use K-major row order: (k=0,n=0..3), then k=1, ...
    return [(matrix[row][column], int(row == 3 and column == 3)) for row in range(4) for column in range(4)]


def signed32(value):
    value = int(value)
    return value - (1 << 32) if value & (1 << 31) else value


async def cycle(dut, a0, b0, b1, start=False):
    await FallingEdge(dut.clk)
    dut.npu0_start.value = int(start)
    dut.npu1_start.value = int(start)
    dut.npu0_M.value = 4
    dut.npu0_K.value = 4
    dut.npu0_N.value = 4
    dut.npu1_M.value = 4
    dut.npu1_K.value = 4
    dut.npu1_N.value = 4
    dut.npu0_a_valid.value = a0[0]
    dut.npu0_a_data.value = a0[1] & 0xFF
    dut.npu0_a_last.value = a0[2]
    dut.npu0_b_valid.value = b0[0]
    dut.npu0_b_data.value = b0[1] & 0xFF
    dut.npu0_b_last.value = b0[2]
    dut.npu1_b_valid.value = b1[0]
    dut.npu1_b_data.value = b1[1] & 0xFF
    dut.npu1_b_last.value = b1[2]
    dut.out_ready.value = 1
    await ReadOnly()
    pre = {
        "a0_fire": int(dut.npu0_a_valid.value) and int(dut.npu0_a_ready.value),
        "b0_fire": int(dut.npu0_b_valid.value) and int(dut.npu0_b_ready.value),
        "b1_fire": int(dut.npu1_b_valid.value) and int(dut.npu1_b_ready.value),
        "out_fire": int(dut.out_valid.value) and int(dut.out_ready.value),
        "out_data": signed32(dut.out_data.value),
        "out_last": int(dut.out_last.value),
        "npu0_done": int(dut.npu0_done.value),
        "npu1_done": int(dut.npu1_done.value),
        "npu0_error": int(dut.npu0_error.value),
        "npu1_error": int(dut.npu1_error.value),
    }
    await RisingEdge(dut.clk)
    await ReadOnly()
    return pre


async def reset(dut):
    dut.rst_n.value = 0
    for _ in range(2):
        await cycle(dut, (0, 0, 0), (0, 0, 0), (0, 0, 0))
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await cycle(dut, (0, 0, 0), (0, 0, 0), (0, 0, 0))


@cocotb.test()
async def npu0_result_reaches_npu1_through_link(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    dut.npu0_start.value = 0
    dut.npu1_start.value = 0
    dut.out_ready.value = 1

    intermediate = matmul(A0, B0)
    assert all(-128 <= value <= 127 for row in intermediate for value in row)
    expected = matmul(intermediate, B1)
    a0_items = a_stream(A0)
    b0_items = b_stream(B0)
    b1_items = b_stream(B1)
    positions = [0, 0, 0]
    actual = []
    cycles = 0

    await reset(dut)
    pre = await cycle(dut, (0, 0, 0), (0, 0, 0), (0, 0, 0), start=True)
    assert not pre["npu0_error"] and not pre["npu1_error"]

    while True:
        a0 = (1, *a0_items[positions[0]]) if positions[0] < len(a0_items) else (0, 0, 0)
        b0 = (1, *b0_items[positions[1]]) if positions[1] < len(b0_items) else (0, 0, 0)
        b1 = (1, *b1_items[positions[2]]) if positions[2] < len(b1_items) else (0, 0, 0)
        pre = await cycle(dut, a0, b0, b1)
        cycles += 1
        if pre["a0_fire"]:
            positions[0] += 1
        if pre["b0_fire"]:
            positions[1] += 1
        if pre["b1_fire"]:
            positions[2] += 1
        assert not pre["npu0_error"], "NPU0 reported an error"
        assert not pre["npu1_error"], "NPU1 reported an error"
        if pre["out_fire"]:
            actual.append(pre["out_data"])
            row = (len(actual) - 1) // 4
            column = (len(actual) - 1) % 4
            assert pre["out_data"] == expected[row][column]
            assert pre["out_last"] == int(len(actual) == 16)
        if pre["npu1_done"]:
            break
        assert cycles < 1000, f"dual-NPU watchdog expired after {cycles} cycles"

    assert positions == [16, 16, 16]
    assert actual == [value for row in expected for value in row]
    stats = {
        "tx_packets_accepted": int(dut.tx_packets_accepted.value),
        "tx_frame_attempts": int(dut.tx_frame_attempts.value),
        "tx_retransmissions": int(dut.tx_retransmissions.value),
        "rx_packets_accepted": int(dut.rx_packets_accepted.value),
        "rx_duplicates_suppressed": int(dut.rx_duplicates_suppressed.value),
        "rx_crc_errors": int(dut.rx_crc_errors.value),
        "rx_delivered_words": int(dut.rx_delivered_words.value),
    }
    assert stats["tx_packets_accepted"] == 4
    assert stats["rx_packets_accepted"] == 4
    assert stats["rx_delivered_words"] == 16
    assert stats["tx_retransmissions"] == 0
    assert stats["rx_crc_errors"] == 0

    payload = {
        "name": "npu0_to_npu1_reliable_transfer",
        "cycles_after_start": cycles,
        "npu0_output": intermediate,
        "expected_npu1_output": expected,
        "actual_npu1_output": [actual[i:i + 4] for i in range(0, 16, 4)],
        **stats,
    }
    (RESULTS / "dual_npu_metrics.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    print("DUAL_NPU_LINK_PASS outputs=16 packets=4 retries=0")
