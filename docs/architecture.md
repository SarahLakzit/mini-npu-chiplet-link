# Architecture

## Goal in simple words

Two Mini-NPUs need to exchange numbered parcels of data. A parcel can be delayed, lost, damaged, or sent again. The receiver must still deliver the original data exactly once and in the original order.

A parcel is a **packet**. A damage-detection code is a **CRC** (cyclic redundancy check). A receiver pause signal is **backpressure**.

## Sender

`rtl/reliable_link_tx.sv` implements:

1. Accept up to four 32-bit application words.
2. Add an 8-bit sequence number and message-boundary flag.
3. Calculate CRC-16-CCITT.
4. Send one six-beat frame.
5. Store the packet until a matching ACK arrives.
6. Retransmit after 16 cycles without the matching ACK.

The sender accepts only one outstanding packet. This makes retry state small and easy to audit.

## Receiver

`rtl/reliable_link_rx.sv` implements:

1. Receive six frame beats.
2. Check reserved header bits and payload length.
3. Recalculate and compare CRC.
4. Accept only the expected sequence number.
5. ACK a duplicate sequence but do not deliver it again.
6. Deliver payload words in order with application backpressure.

## Buffers

| Buffer | Size | Purpose |
|---|---:|---|
| Sender payload | 4 × 32 bits | Build one packet |
| Sender retransmission state | 1 frame | Repeat after timeout |
| Receiver payload | 4 × 32 bits | Hold one checked packet |
| Outstanding packets | 1 | Simplify exact verification |

## Two-NPU connection

`rtl/dual_mini_npu_system.sv` connects:

```text
NPU0 matrix output -> link sender -> link receiver -> NPU1 A input
```

NPU0 and NPU1 use the unchanged Project 1 `mini_npu_top` modules. A small adapter counts 16 received words and generates the A-tile `last` signal expected by NPU1.

The demonstration constrains NPU0’s output to signed INT8 range before it is used as NPU1’s INT8 A input. This is a test-data choice, not a general quantization claim.

## AI traffic

Synthetic KV-cache traffic stands for saved attention state. Synthetic Mixture-of-Experts traffic stands for selected-expert bursts. The traffic changes message sizes and burst pressure only; no model weights or datasets are used.

## Limits

The design is UCIe-inspired, not UCIe-compliant. It does not implement the physical electrical layer. One outstanding packet favors correctness and clarity over bandwidth. Only one data direction plus its ACK return path is tested.
