# Project structure

```text
mini-npu-chiplet-link/
├── README.md
├── Makefile
├── LICENSE
├── requirements.txt
├── requirements-verification.txt
├── workload/
│   └── traffic_shapes.csv
├── golden_model/
│   ├── matmul.py
│   ├── link.py
│   ├── traffic.py
│   └── vectors/
├── rtl/
│   ├── reliable_link_tx.sv
│   ├── reliable_link_rx.sv
│   ├── link_test_top.sv
│   ├── dual_mini_npu_system.sv
│   └── npu/
├── verification/
│   ├── test_golden_model.py
│   ├── link_cocotb_tests.py
│   ├── run_link_verify.py
│   ├── dual_npu_cocotb_tests.py
│   └── run_dual_npu_verify.py
├── results/
│   ├── link_metrics.csv
│   ├── summary_metrics.json
│   ├── dual_npu_metrics.json
│   ├── link_performance.svg
│   └── reliability_counts.svg
├── scripts/
│   ├── generate_vectors.py
│   ├── summarize_results.py
│   └── make_final_pdf.py
└── docs/
```

## Folder purposes

- `workload/`: documented synthetic AI traffic assumptions.
- `golden_model/`: trusted Python answer key and human-readable vectors.
- `rtl/`: SystemVerilog hardware.
- `rtl/npu/`: unchanged Project 1 Mini-NPU modules.
- `verification/`: automatic software and RTL tests.
- `results/`: saved evidence, tables, and graphs.
- `scripts/`: reproducible generation commands.
- `docs/`: architecture, reliability, reproduction, English report, and Chinese summary.

Build products, `.venv`, caches, and local machine files are excluded by `.gitignore`.
