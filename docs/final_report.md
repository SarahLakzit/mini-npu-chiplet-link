# Project 2 Final Report: Reliable Chiplet Link for AI Traffic

**Project:** Mini-NPU Chiplet Link  
**Result:** A SystemVerilog reliable digital link connects two Project 1 Mini-NPUs and delivers packetized data exactly once, uncorrupted, and in order under directed and deterministic-random faults.  
**Scope:** UCIe-inspired digital packet logic only; not UCIe-compliant and no physical electrical signaling layer.

## 1. Executive summary

Project 2 proves the communication step in the three-project roadmap: Project 1 built the small accelerator, and Project 2 makes data movement between two accelerators reliable.

The implemented link divides application data into packets containing one to four 32-bit words. Each packet carries an 8-bit sequence number, a message-boundary flag, and CRC-16-CCITT protection. The sender retries after a 16-cycle ACK timeout. The receiver checks CRC, accepts only the expected sequence, suppresses duplicates, preserves message boundaries, and applies backpressure when it cannot accept more data.

The final evidence includes:

- **18/18** standard-library golden-model tests passed.
- Clean Verilator lint for both RTL tops.
- **6/6** reliable-link cocotb groups passed.
- **120/120** deterministic randomized fault cases passed.
- A 256-packet sequence-number wraparound case passed.
- **16/16** exact outputs passed in the two-Mini-NPU integration test.
- AI-style KV-cache and Mixture-of-Experts traffic passed with injected faults and backpressure.

## 2. Problem

A chiplet system is useful only if chips can exchange information reliably. AI traffic can arrive in bursts: saved attention state may move between chips, and Mixture-of-Experts routing can send uneven traffic toward selected experts.

A simple wire is not enough. The connection must handle:

- lost packets;
- damaged packets;
- duplicated packets;
- missing acknowledgements;
- delayed acknowledgements;
- full receiver buffers;
- sudden traffic bursts;
- packet sequence-number wraparound.

The project question was:

> Can two Mini-NPUs exchange packetized AI data without losing, repeating, damaging, or reordering that data under these faults?

## 3. Delivery contract

The fixed contract is documented in `docs/link_contract.md` and implemented independently in Python and SystemVerilog.

### Packet

Each packet is transmitted as six 32-bit beats:

1. Header.
2. Payload word 0.
3. Payload word 1.
4. Payload word 2.
5. Payload word 3.
6. CRC beat.

The header contains:

- 8-bit packet sequence number;
- 3-bit payload length, from one to four words;
- 1-bit logical-message-last flag;
- 20 zero reserved bits.

Unused payload beats are zero and included in the CRC.

### CRC

The design uses CRC-16-CCITT:

- polynomial `0x1021`;
- initial value `0xFFFF`;
- 32-bit beats processed most-significant bit first;
- CRC transmitted in the low 16 bits of beat five.

A CRC mismatch causes the receiver to discard the frame without an ACK. The sender then retries.

### Retry and ordering

The sender uses stop-and-wait delivery: only one packet is outstanding. It waits 16 cycles after a frame is accepted. If the matching ACK does not arrive, it retransmits the identical frame.

The receiver expects one sequence number. A new in-order packet is delivered. A packet with the previous sequence is ACKed again but not delivered again. Other sequence numbers are not ACKed.

### Backpressure

The receiver deasserts link `frame_ready` while checking, acknowledging, or delivering a packet. Its application output also holds the current word stable until the receiver application accepts it.

## 4. Implementation

### Python golden model

`golden_model/link.py` implements the trusted software answer key using only the Python standard library. It provides:

- packetization;
- header encoding and decoding;
- CRC-16-CCITT;
- exact frame generation;
- CRC and reserved-bit validation;
- deterministic fault simulation;
- duplicate suppression;
- delivery-order checking;
- sequence wraparound.

Six human-readable JSON vectors cover a full packet, a nine-word packet boundary, a known CRC frame, fault recovery, sequence wraparound, and AI-traffic packet manifests.

### Reliable-link RTL

`rtl/reliable_link_tx.sv` contains:

- a four-word payload buffer;
- packet header generation;
- CRC calculation;
- one-packet retransmission state;
- a 16-cycle timeout;
- sequence advancement after matching ACK;
- counters for accepted packets, frame attempts, and retransmissions.

`rtl/reliable_link_rx.sv` contains:

- a six-beat frame parser;
- reserved-header validation;
- CRC checking;
- expected-sequence checking;
- duplicate detection;
- a four-word delivery buffer;
- application backpressure;
- counters for accepted packets, duplicates, CRC errors, invalid headers, and delivered words.

### Two-NPU system

`rtl/dual_mini_npu_system.sv` connects:

```text
Project 1 NPU0 output -> reliable sender -> reliable receiver -> Project 1 NPU1 A input
```

The Project 1 RTL files under `rtl/npu/` are unchanged. The demonstration uses NPU0’s 4×4 output as NPU1’s 4×4 A matrix. A small adapter counts 16 received words and generates the tile-boundary signal expected by NPU1.

The test data keeps NPU0’s output inside signed INT8 range before it is reused as NPU1’s INT8 input. This is a selected demonstration, not a claim about general model quantization.

## 5. Verification method

### Software tests

The software suite contains 18 tests covering:

- exact packet frames;
- packet boundaries;
- known CRC behavior;
- corrupted-frame rejection;
- exact-once recovery;
- duplicate suppression;
- lost-ACK behavior;
- sequence wraparound;
- AI-traffic manifests;
- invalid packet and header handling;
- the reused exact matrix multiplier.

### Directed RTL tests

The cocotb testbench injects faults between sender and receiver. It verifies:

- clean one-packet transfer;
- a nine-word message split into three packets;
- corrupted frame followed by retry;
- dropped frame followed by retry;
- lost ACK followed by retry and duplicate suppression;
- explicitly duplicated frame;
- delayed ACK without unnecessary retry;
- link and application backpressure;
- heavy traffic bursts;
- 256-packet sequence wraparound.

### Randomized RTL tests

The final regression ran **120 deterministic randomized cases** from base seed `20261206`. Each case generated random messages and word values. The harness randomly applied frame drops, corruption, lost ACKs, duplicate frames, link stalls, and output stalls using recorded seeds.

The delivered stream was compared against the exact expected stream for every case. A failing cocotb test causes a failing, nonzero command status.

### Two-NPU integration

The integration test calculates:

1. `C0 = A0 × B0` on NPU0.
2. Sends all 16 `C0` values through the reliable link.
3. Uses received `C0` as NPU1’s A matrix.
4. Calculates `C1 = C0 × B1` on NPU1.
5. Compares all 16 `C1` outputs with exact Python matrix multiplication.

Actual result: **16/16 outputs exact, four packets, zero retries, zero CRC errors**.

## 6. Simulation results

The following results come from `results/summary_metrics.json` and `results/link_metrics.csv`.

| Metric | Result |
|---|---:|
| Total link cases | 127 |
| Directed cases | 7 |
| Randomized fault cases | 120 |
| Delivered words | 6,138 |
| Packets | 1,687 |
| Frame attempts | 1,968 |
| Retransmissions | 281 |
| Duplicates suppressed | 141 |
| CRC rejections | 97 |
| Invalid headers | 0 |
| Total simulated cycles | 31,770 |
| Link stall cycles | 3,030 |
| Output stall cycles | 2,539 |
| Randomized average words per simulated cycle | 0.1761 |

The frame-attempt count is intentionally higher than the packet count because the tests inject faults. Retransmissions show recovery behavior; they are not presented as a speed advantage.

### Graphs

- `results/link_performance.svg`: simulated cycles per packet for selected workloads.
- `results/reliability_counts.svg`: retry, duplicate, CRC, and delivery counts.

All performance numbers are simulated digital-cycle observations. They are not real-chip seconds, throughput, frequency, power, area, or manufactured performance.

## 7. AI-style traffic results

The directed KV-cache and Mixture-of-Experts traffic case used nine messages and 68 words. It included one corruption, one lost ACK, one explicit duplicate, and output backpressure.

Result:

- **68/68 words delivered exactly**;
- **17 packets**;
- **19 frame attempts**;
- **2 retransmissions**;
- **2 duplicates suppressed**;
- **1 CRC rejection**;
- **0 invalid headers**.

The traffic is synthetic and deterministic. It exercises communication behavior without downloading model weights or datasets.

## 8. Design decision

The project deliberately uses one outstanding packet.

### Advantages

- Small sender and receiver buffers.
- Simple timeout and retry behavior.
- Straightforward duplicate detection.
- Exact sequence reasoning.
- Easier directed and randomized verification.

### Cost

- Lower link utilization than a pipelined protocol.
- A full six-beat frame carries at most four payload words.
- ACK waiting adds simulated cycles.

This is the correct scope for Project 2 because the primary goal is reliable delivery evidence. A pipelined sliding-window protocol would be a separate architecture comparison, not a silent change to this verified baseline.

## 9. Development issues found and corrected

Verification initially exposed three testbench issues:

1. Reset was changed during the simulator read-only phase.
2. The duplicate-frame replay could lose its first beat in a rare overlap.
3. The two-NPU harness initially fed B tiles in the wrong order.

These were harness issues, not changes to the accepted Project 1 NPU RTL. They were fixed, the failing seeds were rerun, and the complete regression passed. No expected answer was changed to make a result pass.

## 10. Limitations

- The design is UCIe-inspired, not UCIe-compliant.
- The physical electrical signaling layer is not modeled.
- One outstanding packet limits bandwidth.
- The ACK return path is direct control signaling, not a separate CRC-protected packet channel.
- Only one data direction plus ACK return is tested.
- Simultaneous bidirectional traffic is not tested.
- The two-NPU demonstration uses one small 4×4 result tile.
- KV-cache and MoE traffic are synthetic, not captured from a real model.
- Randomized testing is not exhaustive mathematical proof.
- No physical layout, timing closure, frequency, power, area, or manufactured-chip claim is made.

## 11. Conclusion

Project 2 meets its goal. The link survived the required difficult conditions and preserved exact data order, content, and message boundaries. The final two-NPU test demonstrates that a real Project 1 accelerator result can cross the reliable link and drive a second unchanged accelerator correctly.

The project now provides the communication evidence needed for a later system-level exploration. Project 3 should not begin automatically; it should compare complete system choices using the verified Project 1 computation and Project 2 communication behavior.

## 12. Reproduction

See `docs/reproduction.md`. The main commands are:

```bash
make test
make lint
make rtl-verify
make dual-verify
make summarize
```

The full regression is:

```bash
make all
```
