"""Вставляет маркеры %%pagebreak%% в большие таблицы report_kr.md.

Размеры частей подобраны по вёрстке Word (tools/word_pages.ps1): первая часть
помещается под заголовком приложения, остальные занимают по целой странице.
"""
import re
import sys

CHUNKS = {"screens": [6], "app_v": [24, 35]}

path = sys.argv[1]
lines = open(path, encoding="utf-8").read().split("\n")
for label, sizes in CHUNKS.items():
    cap = next(i for i, l in enumerate(lines) if re.match(r"^: .*\{#tbl:%s\}" % label, l))
    end = cap - 1
    while not lines[end].startswith("|"):
        end -= 1
    start = end
    while lines[start - 1].startswith("|"):
        start -= 1
    data = list(range(start + 2, end + 1))          # строки данных без заголовка и разделителя
    cols = lines[start].count("|") - 1
    marker = "| %%pagebreak%% " + "| " * (cols - 1) + "|"
    cut, acc = [], 0
    for n in sizes:
        acc += n
        if acc < len(data):
            cut.append(data[acc])
    for i in reversed(cut):
        lines.insert(i, marker)
open(path, "w", encoding="utf-8").write("\n".join(lines))
print("pagebreaks:", {k: v for k, v in CHUNKS.items()})
