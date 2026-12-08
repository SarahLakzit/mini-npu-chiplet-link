# Mini-NPU Chiplet Link

## 🎬 Demo Video

▶ **Watch the 1-minute video intro (Chinese narration):** [YouTube — How two AI chips talk reliably | Chiplet link open-source project](https://youtu.be/2NCEtjtBeG4)


A tested, UCIe-inspired reliable digital link that lets two Project 1 Mini-NPUs exchange packetized AI data **without loss, duplication, corruption, or reordering**.

**Result:** the SystemVerilog link passed directed fault tests, **120 deterministic randomized fault cases**, AI-style KV-cache and Mixture-of-Experts traffic, and an end-to-end test in which NPU0’s exact 4×4 result drove NPU1 through the link.

This is a learning-scale digital design. It is **not UCIe-compliant**, does not model physical electrical signaling, and does not claim real-chip speed, power, area, timing closure, or manufactured performance.

## Quick demonstration

Software answer-key tests need only Python 3:

```bash
make test
```

For RTL simulation, install Verilator separately and create an isolated Python environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-verification.txt
make lint
make rtl-verify
make dual-verify
make summarize
```

Or run everything after setup:

```bash
make all
```

The complete regression writes `results/link_metrics.csv`, `results/summary_metrics.json`, and SVG graphs.

## What was built

- Six-beat 32-bit packet frame with an 8-bit sequence number.
- One to four 32-bit payload words per packet.
- CRC-16-CCITT damage detection over the header and padded payload.
- ACK, 16-cycle timeout, and identical-frame retransmission.
- Duplicate suppression and in-order delivery.
- Sender, receiver, retransmission, and payload buffers.
- Valid/ready backpressure on the link and application output.
- Directed fault injection for loss, corruption, duplicates, delayed ACKs, and lost ACKs.
- Synthetic KV-cache and Mixture-of-Experts traffic.
- End-to-end connection of two unchanged Project 1 4×4 Mini-NPU instances.

## Architecture

```text
Application words
      |
      v
+-------------+     six 32-bit beats      +-------------+
| Link sender | ------------------------> | Link receiver |
| packet/CRC  |                           | CRC/order   |
| retry buffer| <-------- ACK ------------| duplicate    |
+-------------+                           | suppression  |
      ^                                   +-------------+
      |                                            |
Project 1 NPU0                              Project 1 NPU1
```

The link is one data direction plus a direct ACK return path. The same sender and receiver modules could be instantiated again for the opposite direction; simultaneous bidirectional traffic is outside this project’s tested scope.

## Correctness evidence

| Evidence | Actual result |
|---|---:|
| Standard-library golden-model tests | **18/18 passed** |
| Clean Verilator lint, both RTL tops | **Zero warnings/errors** |
| Link cocotb test groups | **6/6 passed** |
| Deterministic randomized fault cases | **120/120 passed** |
| Sequence wraparound case | **256 packets, 255 → 0, passed** |
| Two-NPU integration outputs | **16/16 exact** |
| Two-NPU packets / retries / CRC errors | **4 / 0 / 0** |

Fault testing deliberately injected dropped frames, corrupted frames, duplicated frames, delayed ACKs, lost ACKs, link stalls, output stalls, and traffic bursts. The receiver output was checked word-for-word and boundary-for-boundary against the Python golden model.

## Simulation results

Across the saved link regression:

| Metric | Result |
|---|---:|
| Total test cases | **127** (7 directed + 120 randomized) |
| Delivered words | **6,138** |
| Packets | **1,687** |
| Frame attempts | **1,968** |
| Retransmissions | **281** |
| Duplicates suppressed | **141** |
| CRC rejections | **97** |
| Invalid headers | **0** |
| Link stall cycles | **3,030** |
| Output stall cycles | **2,539** |

![Simulated cycles per packet](results/link_performance.svg)

![Fault recovery counts](results/reliability_counts.svg)

These are **digital RTL simulation measurements only**. They are not real-chip seconds, throughput, frequency, power, area, or manufactured performance.

## AI-style traffic

The KV-cache and Mixture-of-Experts traffic is synthetic and deterministic. It exercises message lengths, bursts, ordering, and fault recovery without downloading model weights, datasets, or using an API.

The AI-style directed case delivered **68 words in 17 packets** while including one corruption, one lost ACK, one duplicate, and output backpressure. All 68 words matched the expected order.

## Design decision

The project uses a **stop-and-wait link** with one outstanding packet. This is slower than a pipelined link, but it is much easier to verify exactly:

- one sender retransmission buffer;
- one receiver packet buffer;
- one expected sequence number;
- simple duplicate detection;
- direct evidence for every retry and duplicate.

That is the right learning-scale choice for Project 2 because the goal is proven reliable delivery under faults, not maximum bandwidth.

## Honest limits

- UCIe-inspired only; no UCIe compliance claim.
- No physical electrical signaling layer.
- One outstanding packet limits bandwidth.
- ACK is a direct control path, not a second CRC-protected packet channel.
- Only one data direction plus ACK return is tested.
- The two-NPU demonstration transfers one small 4×4 INT8-compatible result tile.
- AI traffic is synthetic and does not represent a complete model.
- No physical layout, timing closure, power, area, frequency, or manufactured-chip result is claimed.

## Documentation

- [Link contract](docs/link_contract.md)
- [Architecture](docs/architecture.md)
- [Reliability report](docs/reliability_report.md)
- [Final report](docs/final_report.md) · [PDF](docs/final_report.pdf)
- [中文总结](docs/final_summary_zh.md)
- [Reproduction instructions](docs/reproduction.md)
- [Project structure](docs/project_structure.md)
- [Raw metrics](results/link_metrics.csv)
- [Summary metrics](results/summary_metrics.json)

## Project 1 boundary

The files under `rtl/npu/` are copied unchanged from the accepted Project 1 Mini-NPU baseline. Project 1 itself is not modified by this repository.
