"""Sets relative column widths of pipe tables in a report .md.

Pandoc derives relative widths from the dash counts of the separator row only
when the separator line is longer than 72 characters, so the separator is
rebuilt with dash counts scaled to a total of at least 90.
Usage: python set_widths.py report.md label=w1,w2,... [label=...]
"""
import re
import sys

path = sys.argv[1]
widths = {}
for arg in sys.argv[2:]:
    label, ws = arg.split("=")
    widths[label] = [int(w) for w in ws.split(",")]

lines = open(path, encoding="utf-8").read().split("\n")
for i, line in enumerate(lines):
    m = re.match(r"^: .*\{#tbl:([\w-]+)\}\s*$", line)
    if not m or m.group(1) not in widths:
        continue
    j = i - 1
    while j >= 0 and not lines[j].startswith("|"):
        j -= 1
    while j >= 0 and lines[j].startswith("|"):
        j -= 1
    sep = j + 2  # header is j+1, separator j+2
    ws = widths[m.group(1)]
    cols = lines[sep].count("|") - 1
    if len(ws) != cols:
        raise SystemExit(f"{m.group(1)}: {cols} columns, {len(ws)} widths given")
    scale = max(1.0, 90 / sum(ws))
    lines[sep] = "|" + "|".join("-" * max(3, round(w * scale)) for w in ws) + "|"
open(path, "w", encoding="utf-8").write("\n".join(lines))
print("widths set:", ", ".join(widths))
