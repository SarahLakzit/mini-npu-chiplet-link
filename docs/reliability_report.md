# Reliability report

## Requirement

Under tested digital faults, the link must deliver every message:

- exactly once;
- without changed bits;
- in the original order;
- with the original message boundary.

## Faults tested

| Fault or pressure | Test method | Required behavior |
|---|---|---|
| Lost frame | Testbench consumes frame without giving it to RX | Timeout and retransmission |
| Corrupted frame | Flip one payload bit | CRC rejection and retransmission |
| Duplicate frame | Replay an accepted six-beat frame | ACK but suppress duplicate delivery |
| Lost ACK | Do not return one ACK | Sender retries; RX suppresses duplicate |
| Delayed ACK | Delay ACK within timeout | No unnecessary retry |
| Link backpressure | Hold frame ready low | Frame data remains stable |
| Output backpressure | Hold application ready low | Output word remains stable |
| Heavy burst | Send alternating short and medium messages | No loss or reordering |
| Sequence wrap | Send 256 packets | Sequence 255 followed by 0 works |

## Saved results

From `results/summary_metrics.json`:

| Metric | Result |
|---|---:|
| Link cases | 127 |
| Directed cases | 7 |
| Randomized fault cases | 120 |
| Delivered words | 6,138 |
| Packets | 1,687 |
| Frame attempts | 1,968 |
| Retransmissions | 281 |
| Duplicates suppressed | 141 |
| CRC rejections | 97 |
| Invalid headers | 0 |
| Link stall cycles | 3,030 |
| Output stall cycles | 2,539 |

Every test compared the delivered stream with the Python golden model. The final two-NPU test also compared all 16 NPU1 outputs with exact integer matrix multiplication.

## Interpretation

The higher frame-attempt count (1,968 attempts for 1,687 packets) is expected because the fault injector intentionally drops and corrupts frames and ACKs. Retries are evidence that recovery happened; they are not presented as a performance improvement.

## Limits

The randomized tests are deterministic and reproducible, but they are not mathematical proof for every possible schedule. The ACK return path is a direct control signal. A production link would need more complete channel modeling, bidirectional testing, timing analysis, and physical-layer validation.
