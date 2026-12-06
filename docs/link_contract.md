# Reliable chiplet-link contract

This document is the fixed delivery rulebook for Project 2. The Python golden model and the SystemVerilog RTL implement this contract.

The design is **UCIe-inspired, not UCIe-compliant**. It models the digital packet and reliability layer only; it does not model physical electrical signaling.

## 1. Application stream

The sender accepts one 32-bit data word at a time using valid/ready handshakes. `app_last` marks the last word of a logical message.

The receiver emits the same words in the original order. Its `app_last` is high only with the final word of the original logical message.

## 2. Packet format

A packet contains one to four 32-bit payload words. Every packet is transmitted as six 32-bit frame beats:

| Beat | Field | Meaning |
|---:|---|---|
| 0 | Header | Sequence number, payload length, and message-last flag |
| 1 | Payload word 0 | First application word |
| 2 | Payload word 1 | Second word, or zero padding |
| 3 | Payload word 2 | Third word, or zero padding |
| 4 | Payload word 3 | Fourth word, or zero padding |
| 5 | CRC | 32-bit beat whose low 16 bits contain CRC-16-CCITT |

Header bit fields:

| Bits | Field | Width | Meaning |
|---|---|---:|---|
| 31:24 | `sequence` | 8 | Packet number modulo 256 |
| 23:21 | `payload_length` | 3 | Number of valid payload words, 1 through 4 |
| 20 | `message_last` | 1 | High only when this packet ends a logical message |
| 19:0 | reserved | 20 | Must be zero |

Unused payload beats are zero and are included in the CRC.

## 3. CRC rule

CRC-16-CCITT is calculated over the header and all four payload beats, including zero padding.

- Polynomial: `0x1021`
- Initial value: `0xFFFF`
- Input: 32 bits per beat, most-significant bit first
- Output: 16 bits, transmitted in frame beat 5 bits 15:0
- The CRC beat itself is not included in the calculation

A receiver silently discards a frame with a CRC mismatch or invalid reserved header fields. It sends no ACK for that frame.

## 4. Sequence, acknowledgement, and retry

- The sender starts with sequence number 0 and increments modulo 256 after each accepted ACK.
- Only one packet is outstanding at a time.
- The receiver expects exactly one sequence number. A new in-order packet is buffered and delivered.
- A correct packet whose sequence equals the previous expected sequence is a duplicate. It is ACKed again but not delivered again.
- A packet with any other sequence is not ACKed and is not delivered.
- After the final frame beat is accepted by the receiver, the sender waits up to 16 cycles for an ACK. If no matching ACK arrives, it retransmits the identical frame.
- A lost ACK therefore causes a retransmission; the receiver suppresses the duplicate.
- The simple ACK return path carries `ack_valid` and `ack_seq`. Fault tests may delay or drop ACKs.

## 5. Buffers and backpressure

- Sender payload buffer: four 32-bit words.
- Sender retransmission buffer: one complete six-beat frame.
- Receiver packet buffer: four 32-bit payload words.
- Outstanding packets: one.
- If the receiver is checking, acknowledging, or delivering a packet, its link `frame_ready` is low. This is link backpressure.
- If the receiving application is not ready, the receiver holds the current output word stable until it is accepted. This is application backpressure.

## 6. Correctness guarantees under tested faults

For the tested digital faults, every accepted message must be delivered:

1. Exactly once.
2. Without changed bits.
3. In the original order.
4. With the original logical message boundary.

Tested faults include frame loss, payload or CRC corruption, duplicated frames, lost ACKs, delayed ACKs, application stalls, link backpressure, and traffic bursts.

## 7. Explicit limits

- This is a learning-scale serial 32-bit link, not a UCIe implementation.
- The ACK return path is represented by direct control signals.
- One outstanding packet prioritizes clarity and exact verification over bandwidth.
- Simulated cycle counts are not real-chip seconds, frequency, throughput, power, area, or manufactured performance.
