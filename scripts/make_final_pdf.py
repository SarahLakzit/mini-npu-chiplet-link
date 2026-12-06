#!/usr/bin/env python3
"""Create a compact PDF version of the Project 2 final report.

This script uses reportlab when available. The source of truth remains
docs/final_report.md; the PDF is a readable review copy.
"""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/final_report.md"
TARGET = ROOT / "docs/final_report.pdf"

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib import colors
except ImportError as error:
    raise SystemExit("reportlab is required to regenerate the PDF") from error


def clean_inline(text):
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return text


def paragraph(text, style):
    return Paragraph(clean_inline(text), style)


def main():
    styles = getSampleStyleSheet()
    styles["Title"].fontSize = 18
    styles["Title"].leading = 23
    styles["Heading1"].fontSize = 14
    styles["Heading1"].spaceBefore = 12
    styles["Heading2"].fontSize = 12
    styles["Heading2"].spaceBefore = 10
    styles["BodyText"].fontSize = 9.2
    styles["BodyText"].leading = 12.5
    styles["Bullet"].fontSize = 9.2
    styles["Bullet"].leading = 12

    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    story = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith("```"):
            code = []
            index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                code.append(lines[index])
                index += 1
            index += 1
            story.append(Paragraph("<font face='Courier'>" + "<br/>".join(code) + "</font>", styles["BodyText"]))
            story.append(Spacer(1, 0.08 * inch))
            continue
        if line.startswith("|"):
            table_lines = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index].strip())
                index += 1
            rows = []
            for row_index, table_line in enumerate(table_lines):
                cells = [cell.strip() for cell in table_line.strip("|").split("|")]
                if row_index == 1 and all(set(cell) <= {"-", ":", " "} for cell in cells):
                    continue
                rows.append([Paragraph(clean_inline(cell), styles["BodyText"]) for cell in cells])
            table = Table(rows, repeatRows=1)
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#9ca3af")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eefc")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 0.1 * inch))
            continue
        if line.startswith("# "):
            story.append(Paragraph(clean_inline(line[2:]), styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(clean_inline(line[3:]), styles["Heading1"]))
        elif line.startswith("### "):
            story.append(Paragraph(clean_inline(line[4:]), styles["Heading2"]))
        elif line.startswith("- "):
            story.append(Paragraph("• " + clean_inline(line[2:]), styles["Bullet"]))
        elif re.match(r"^\d+\. ", line):
            story.append(Paragraph(clean_inline(line), styles["Bullet"]))
        else:
            story.append(paragraph(line, styles["BodyText"]))
        story.append(Spacer(1, 0.035 * inch))
        index += 1

    document = SimpleDocTemplate(
        str(TARGET),
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.62 * inch,
        bottomMargin=0.62 * inch,
        title="Project 2 Final Report: Reliable Chiplet Link",
        author="Sarah Lakzit",
    )
    document.build(story)
    print(TARGET)


if __name__ == "__main__":
    main()
