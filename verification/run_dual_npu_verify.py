#!/usr/bin/env python3
"""Build and run the two-Mini-NPU reliable-link integration test."""

from pathlib import Path
import os
import sys

from cocotb_tools.check_results import get_results
from cocotb_tools.runner import get_runner

ROOT = Path(__file__).resolve().parents[1]


def main():
    build_dir = ROOT / "build/dual-npu-verify"
    build_dir.mkdir(parents=True, exist_ok=True)
    results_path = ROOT / "results/dual_npu_results.xml"
    sources = [
        ROOT / "rtl/npu/mac_pe.sv",
        ROOT / "rtl/npu/systolic_array.sv",
        ROOT / "rtl/npu/mini_npu_top.sv",
        ROOT / "rtl/reliable_link_tx.sv",
        ROOT / "rtl/reliable_link_rx.sv",
        ROOT / "rtl/dual_mini_npu_system.sv",
    ]
    runner = get_runner("verilator")
    runner.build(
        sources=sources,
        hdl_toplevel="dual_mini_npu_system",
        build_dir=build_dir,
        build_args=["-Wall"],
        always=False,
        timescale=("1ns", "1ps"),
    )
    results = runner.test(
        test_module="dual_npu_cocotb_tests",
        hdl_toplevel="dual_mini_npu_system",
        build_dir=build_dir,
        test_dir=ROOT,
        seed=20261206,
        extra_env={"PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")},
        timescale=("1ns", "1ps"),
        results_xml=str(results_path),
    )
    test_count, failure_count = get_results(results)
    print(f"cocotb results XML: {results}")
    print(f"dual-NPU cocotb report: tests={test_count} failures={failure_count}")
    if test_count < 1 or failure_count:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
