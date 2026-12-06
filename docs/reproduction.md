# Reproduction instructions

## Environment used for the accepted run

- macOS on Apple silicon
- Python 3.12.10
- Verilator 5.054
- cocotb 2.0.1
- No model weights, datasets, paid APIs, cloud resources, or physical-design tools

## 1. Software-only tests

These commands use only the Python standard library:

```bash
make test
```

Equivalent direct commands:

```bash
python3 scripts/generate_vectors.py
python3 -m unittest discover -s verification -p 'test_*.py' -v
```

Expected result: **18 tests passed**.

## 2. RTL lint

Install Verilator separately, then run:

```bash
make lint
```

Expected result: zero warnings and zero errors for both RTL tops.

## 3. Reliable-link simulation

Create an isolated Python environment. Do not install cocotb globally:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-verification.txt
make rtl-verify
```

Direct equivalent:

```bash
.venv/bin/python verification/run_link_verify.py --random-cases 120
```

Expected result:

- 6/6 cocotb test groups passed;
- 120/120 deterministic randomized fault cases passed;
- `results/link_results.xml` records zero failures.

The base seed is `20261206`. A different case count or base seed can be supplied:

```bash
.venv/bin/python verification/run_link_verify.py --random-seed 20261206 --random-cases 120
```

## 4. Two-NPU integration

```bash
make dual-verify
```

Direct equivalent:

```bash
.venv/bin/python verification/run_dual_npu_verify.py
```

Expected result: 16/16 NPU1 outputs match exact Python matrix multiplication, with four packets and zero retries.

## 5. Regenerate tables and graphs

```bash
make summarize
```

Direct equivalent:

```bash
python3 scripts/summarize_results.py
```

Expected outputs:

- `results/link_metrics.csv`
- `results/summary_metrics.json`
- `results/link_performance.svg`
- `results/reliability_counts.svg`

## 6. Complete regression

After the Python and Verilator setup:

```bash
make all
```

`make clean` removes generated build products only; it does not delete source, vectors, documentation, or saved result evidence.
