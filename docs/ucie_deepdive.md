# UCIe deep-dive — how this project's link maps onto the real standard

This note connects Project 2's reliable link (`rtl/reliable_link_tx/rx.sv`)
to **UCIe** (Universal Chiplet Interconnect Express), the industry
standard for die-to-die links inside a package. Project 2 is *not* a
UCIe implementation — but every mechanism it builds exists in UCIe for
the same reasons. That mapping is the interview-worthy part.

## Layer mapping

| UCIe layer | What it does | Project 2 equivalent |
|---|---|---|
| Protocol layer (e.g., streaming/PCIe/CXL flits) | transaction semantics | matmul-tile transfer contract (`docs/link_contract.md`) |
| Die-to-die adapter | **CRC + retry** for reliable flit delivery | `reliable_link_tx/rx`: CRC-16 per packet, sequence numbers, ACK, retransmit |
| Physical layer | lanes, training, deskew | out of scope (simulated link, no PHY) |

## The three mechanisms that make a link "reliable"

1. **CRC per flit.** UCIe protects flits with CRC (16-bit on the
   standard's raw modes). Project 2 implements CRC-16 per packet — and
   earlier work in this portfolio (Project 5) *formally proved* the
   CRC-16 implementation and caught a real bug in it with k-induction.
2. **Sequence numbers + ACK.** The receiver must be able to say exactly
   which flit it needs again. Project 2: 8-bit sequence field, ACK with
   sequence echo. UCIe: same idea at flit granularity.
3. **Retry buffer.** The sender keeps unacknowledged flits until ACKed
   and retransmits on NACK/timeout. Project 2 implements retry with
   statistics counters (`stat_packets_accepted` etc.), so the cost of
   retries is *measurable*, exactly the analysis a chiplet architect
   runs: reliability vs. latency vs. buffer area.

## What UCIe adds beyond this project (honest gap list)

- **Credit-based flow control**: the receiver advertises buffer credits;
  the sender may only send while credits last. Project 2 uses
  ACK/ retry instead — functionally related, but credits avoid the
  retry traffic in the common case. Adding a credit mode is the planned
  extension.
- **PHY concerns**: lane repair, deskew, training sequences, sideband
  initialization — only meaningful on real silicon/SerDes.
- **Multi-protocol flit formats** (PCIe/CXL/streaming): Project 2 has
  one application contract.

## Why chiplets + reliability is the hot niche

Post-Moore scaling means big chips are assembled from small dies
(chiplets) on a package — AMD, Intel, NVIDIA all ship this. The link
between chiplets is *the* new boundary where correctness, latency, and
yield meet, and very few junior engineers have touched even a simulated
reliable link with CRC/retry semantics. This project + Project 5's
formally-proven CRC + this note's UCIe vocabulary is a coherent,
verifiable story.

## References

- UCIe Specification (ucieconsortium.org) — adapter layer chapters for
  CRC/retry, PHY chapters for the out-of-scope list.
- Project 5 (`mini-npu-proof`) — the formally verified CRC-16.
