PYTHON ?= python3
VERILATOR ?= verilator
COCOTB_PYTHON ?= .venv/bin/python

LINK_RTL := rtl/reliable_link_tx.sv rtl/reliable_link_rx.sv rtl/link_test_top.sv
DUAL_RTL := rtl/npu/mac_pe.sv rtl/npu/systolic_array.sv rtl/npu/mini_npu_top.sv \
	rtl/reliable_link_tx.sv rtl/reliable_link_rx.sv rtl/dual_mini_npu_system.sv

.PHONY: help vectors test lint rtl-verify dual-verify summarize all clean

help:
	@printf '%s\n' \
	  'Project 2: reliable chiplet link for two Mini-NPUs.' \
	  'make vectors      Regenerate golden-model JSON vectors' \
	  'make test         Run standard-library software tests' \
	  'make lint         Run clean Verilator lint on both RTL tops' \
	  'make rtl-verify   Run directed and 120-case randomized link tests' \
	  'make dual-verify  Run the two-Mini-NPU end-to-end transfer test' \
	  'make summarize    Rebuild CSV totals and SVG graphs' \
	  'make all          Run the complete lightweight regression'

vectors:
	$(PYTHON) scripts/generate_vectors.py

test: vectors
	$(PYTHON) -m unittest discover -s verification -p 'test_*.py' -v

lint:
	$(VERILATOR) --lint-only -Wall --top-module link_test_top $(LINK_RTL)
	$(VERILATOR) --lint-only -Wall --top-module dual_mini_npu_system $(DUAL_RTL)

rtl-verify:
	$(COCOTB_PYTHON) verification/run_link_verify.py --random-cases 120

dual-verify:
	$(COCOTB_PYTHON) verification/run_dual_npu_verify.py

summarize:
	$(PYTHON) scripts/summarize_results.py

all: test lint rtl-verify dual-verify summarize

clean:
	rm -rf build
