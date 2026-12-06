#!/usr/bin/env python3
"""Build and run the Project 2 reliable-link cocotb regression."""

import argparse
import os
from pathlib import Path
import sys

from cocotb_tools.check_results import get_results
from cocotb_tools.runner import get_runner

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--random-seed", type=int, default=20261206)
    parser.add_argument("--random-cases", type=int, default=120)
    args = parser.parse_args()
    if args.random_cases < 1:
        parser.error("--random-cases must be at least 1")

    build_dir = ROOT / "build/link-verify"
    build_dir.mkdir(parents=True, exist_ok=True)
    results_path = ROOT / "results/link_results.xml"
    sources = [
        ROOT / "rtl/reliable_link_tx.sv",
        ROOT / "rtl/reliable_link_rx.sv",
        ROOT / "rtl/link_test_top.sv",
    ]
    extra_env = {
        "CHIPLET_LINK_BASE_SEED": str(args.random_seed),
        "CHIPLET_LINK_RANDOM_CASES": str(args.random_cases),
        "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    }
    runner = get_runner("verilator")
    runner.build(
        sources=sources,
        hdl_toplevel="link_test_top",
        build_dir=build_dir,
        build_args=["-Wall"],
        always=False,
        timescale=("1ns", "1ps"),
    )
    results = runner.test(
        test_module="link_cocotb_tests",
        hdl_toplevel="link_test_top",
        build_dir=build_dir,
        test_dir=ROOT,
        seed=args.random_seed,
        extra_env=extra_env,
        timescale=("1ns", "1ps"),
        results_xml=str(results_path),
    )
    test_count, failure_count = get_results(results)
    print(f"cocotb results XML: {results}")
    print(f"link cocotb report: tests={test_count} failures={failure_count}")
    if test_count < 1 or failure_count:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
