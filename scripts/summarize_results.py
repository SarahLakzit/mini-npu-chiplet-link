#!/usr/bin/env python3
"""Summarize Project 2 simulation metrics and create lightweight SVG graphs."""

import csv
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
LINK_JSON = RESULTS / "link_metrics.json"
DUAL_JSON = RESULTS / "dual_npu_metrics.json"


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bar_chart(path, title, rows, value_key, y_label, color="#2f6fdd"):
    width = 920
    left = 170
    right = 40
    top = 58
    row_height = 34
    height = top + row_height * len(rows) + 58
    chart_width = width - left - right
    maximum = max(float(row[value_key]) for row in rows) if rows else 1.0
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{width/2}" y="30" text-anchor="middle" font-family="Arial" font-size="20" font-weight="700">{esc(title)}</text>',
        f'<text x="18" y="{height-16}" font-family="Arial" font-size="12" fill="#555">Simulated RTL results; not real-chip seconds or manufactured throughput.</text>',
    ]
    for index, row in enumerate(rows):
        y = top + index * row_height
        value = float(row[value_key])
        bar_width = 0 if maximum == 0 else (value / maximum) * chart_width
        parts.extend(
            [
                f'<text x="{left-10}" y="{y+19}" text-anchor="end" font-family="Arial" font-size="13">{esc(row["label"])}</text>',
                f'<rect x="{left}" y="{y+4}" width="{bar_width:.2f}" height="22" rx="3" fill="{color}"/>',
                f'<text x="{left+bar_width+8:.2f}" y="{y+20}" font-family="Arial" font-size="13">{value:.3g}</text>',
            ]
        )
    parts.append(f'<text x="{left+chart_width/2}" y="{height-34}" text-anchor="middle" font-family="Arial" font-size="13" fill="#444">{esc(y_label)}</text>')
    parts.append("</svg>\n")
    path.write_text("\n".join(parts), encoding="utf-8")


def main():
    records = json.loads(LINK_JSON.read_text(encoding="utf-8"))
    dual = json.loads(DUAL_JSON.read_text(encoding="utf-8"))
    if not records:
        raise SystemExit("link_metrics.json is empty; run make rtl-verify first")

    fieldnames = [
        "name", "messages", "words", "packets", "cycles", "link_stall_cycles",
        "output_stall_cycles", "tx_packets_accepted", "tx_frame_attempts",
        "tx_retransmissions", "rx_packets_accepted", "rx_duplicates_suppressed",
        "rx_crc_errors", "rx_invalid_headers", "rx_delivered_words", "words_per_simulated_cycle",
    ]
    for record in records:
        record["words_per_simulated_cycle"] = record["words"] / record["cycles"]

    with (RESULTS / "link_metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    random_records = [record for record in records if record["name"].startswith("random_")]
    directed_records = [record for record in records if not record["name"].startswith("random_")]
    totals = {
        "simulation_scope": "Digital RTL simulation only; no real-chip seconds, frequency, power, area, or manufactured performance.",
        "link_cases": len(records),
        "directed_cases": len(directed_records),
        "randomized_cases": len(random_records),
        "total_words_delivered": sum(record["words"] for record in records),
        "total_packets": sum(record["packets"] for record in records),
        "total_frame_attempts": sum(record["tx_frame_attempts"] for record in records),
        "total_retransmissions": sum(record["tx_retransmissions"] for record in records),
        "total_duplicates_suppressed": sum(record["rx_duplicates_suppressed"] for record in records),
        "total_crc_errors_injected": sum(record["rx_crc_errors"] for record in records),
        "total_invalid_headers": sum(record["rx_invalid_headers"] for record in records),
        "total_simulated_cycles": sum(record["cycles"] for record in records),
        "total_link_stall_cycles": sum(record["link_stall_cycles"] for record in records),
        "total_output_stall_cycles": sum(record["output_stall_cycles"] for record in records),
        "randomized_average_words_per_simulated_cycle": statistics.mean(
            record["words_per_simulated_cycle"] for record in random_records
        ) if random_records else 0,
        "dual_npu": {
            "outputs_checked": 16,
            "packets": dual["tx_packets_accepted"],
            "retransmissions": dual["tx_retransmissions"],
            "crc_errors": dual["rx_crc_errors"],
            "cycles_after_start": dual["cycles_after_start"],
        },
    }
    (RESULTS / "summary_metrics.json").write_text(
        json.dumps(totals, indent=2) + "\n", encoding="utf-8"
    )

    selected_names = [
        "clean_nine_word_boundaries",
        "directed_loss_corruption_retry_duplicate",
        "backpressure_and_delayed_ack",
        "kv_cache_and_moe_faults",
        "heavy_burst_backpressure",
        "sequence_wraparound_256_packets",
    ]
    selected = [record for name in selected_names for record in records if record["name"] == name]
    cycle_rows = [
        {"label": record["name"].replace("_", " "), "value": record["cycles"] / record["packets"]}
        for record in selected
    ]
    cycle_rows.append(
        {
            "label": "120 randomized cases average",
            "value": statistics.mean(record["cycles"] / record["packets"] for record in random_records),
        }
    )
    bar_chart(
        RESULTS / "link_performance.svg",
        "Reliable-link simulated cost per packet",
        cycle_rows,
        "value",
        "Simulated cycles per packet (lower is better)",
    )

    reliability_rows = [
        {"label": "Frame retransmissions", "value": totals["total_retransmissions"]},
        {"label": "Duplicates suppressed", "value": totals["total_duplicates_suppressed"]},
        {"label": "CRC rejections", "value": totals["total_crc_errors_injected"]},
        {"label": "Invalid headers", "value": totals["total_invalid_headers"]},
        {"label": "Delivered words", "value": totals["total_words_delivered"]},
    ]
    bar_chart(
        RESULTS / "reliability_counts.svg",
        "Fault recovery and delivery counts",
        reliability_rows,
        "value",
        "Count across the saved regression",
        color="#26805c",
    )

    print(f"cases={totals['link_cases']} randomized={totals['randomized_cases']}")
    print(f"words={totals['total_words_delivered']} packets={totals['total_packets']}")
    print(f"retries={totals['total_retransmissions']} duplicates={totals['total_duplicates_suppressed']}")
    print("wrote link_metrics.csv, summary_metrics.json, link_performance.svg, reliability_counts.svg")


if __name__ == "__main__":
    main()
