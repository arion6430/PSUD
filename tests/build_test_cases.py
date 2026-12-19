"""Формирует docs/test_cases.xlsx из каталога тест-кейсов и результатов прогонов.

Запуск: python tests/build_test_cases.py run1 run2 [run3 …]
Последний прогон даёт столбцы «Фактический результат» и «Статус».
"""
import json
import os
import sys
from collections import Counter

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, os.path.dirname(__file__))
from test_catalog import CASES, COVERAGE, DEFECTS, RUN_NOTES  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
runs = [json.load(open(os.path.join(ROOT, "tests", "results", r + ".json"), encoding="utf-8")) for r in sys.argv[1:]]
last = runs[-1]["results"]

HEAD = PatternFill("solid", fgColor="1F6F5C")
PASS = PatternFill("solid", fgColor="E6F4EA")
FAIL = PatternFill("solid", fgColor="FBE9E7")
OPEN = PatternFill("solid", fgColor="FFF6DD")
thin = Side(style="thin", color="C5CED8")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
WRAP = Alignment(wrap_text=True, vertical="top")


def sheet(wb, title, header, rows, widths, status_col=None):
    ws = wb.create_sheet(title)
    ws.append(header)
    for r in rows:
        ws.append(list(r))
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEAD
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.border = BORDER
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = WRAP
            c.border = BORDER
        if status_col is not None:
            v = str(row[status_col].value or "")
            fill = PASS if v in ("Passed", "Исправлен", "Да") else FAIL if v in ("Failed", "Открыт") else \
                OPEN if v in ("Частично", "Не проверено") else None
            if fill:
                row[status_col].fill = fill
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    return ws


wb = Workbook()
wb.remove(wb.active)

run_cols = [f"Статус: {r['label']}" for r in runs]
rows = []
for c in CASES:
    cid = c[0]
    status, actual = last.get(cid, ("Не выполнялся", ""))
    rows.append([cid, c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8], actual, status, c[9]] +
                [r["results"].get(cid, ["—"])[0] for r in runs])
sheet(wb, "Test Cases",
      ["ID", "Требование", "Компонент", "Категория", "Наименование", "Предусловия", "Тестовые данные", "Шаги",
       "Ожидаемый результат", "Фактический результат", "Статус", "Defect ID"] + run_cols,
      rows, [8, 14, 16, 12, 30, 24, 22, 34, 32, 40, 10, 9] + [12] * len(runs), status_col=10)

sheet(wb, "Defects",
      ["ID", "Тест-кейс", "Название", "Описание", "Шаги воспроизведения", "Ожидаемо", "Фактически",
       "Серьёзность", "Статус", "Исправление", "Повторный тест"],
      DEFECTS, [8, 9, 28, 44, 32, 28, 28, 11, 11, 36, 18], status_col=8)

cov = []
for req, impl, tcs, note in COVERAGE:
    ids = [t.strip() for t in tcs.replace("–", ",").split(",") if t.strip().startswith("TC")]
    st = [last[i][0] for i in ids if i in last]
    res = "—" if not st else ("Passed" if all(s == "Passed" for s in st) else "Failed")
    cov.append((req, impl, tcs, res, note))
sheet(wb, "Coverage", ["Требование", "Реализовано", "Тест-кейсы", "Результат", "Примечание"], cov,
      [12, 14, 34, 11, 60], status_col=1)

srows = []
for r in runs:
    cnt = Counter(v[0] for v in r["results"].values())
    srows.append((r["label"], r["started"], len(r["results"]), cnt.get("Passed", 0), cnt.get("Failed", 0),
                  RUN_NOTES.get(r["label"], "")))
sheet(wb, "Runs", ["Прогон", "Начало", "Выполнено", "Passed", "Failed", "Примечание"], srows, [10, 20, 11, 9, 9, 90])

cat = Counter(c[3] for c in CASES)
comp = Counter(c[2].split(":")[0].split(" (")[0] for c in CASES)
summary = [("Всего тест-кейсов", len(CASES))] + [(f"Категория: {k}", v) for k, v in sorted(cat.items())] + \
          [(f"Область: {k}", v) for k, v in sorted(comp.items())] + \
          [("Passed в последнем прогоне", sum(1 for v in last.values() if v[0] == "Passed")),
           ("Failed в последнем прогоне", sum(1 for v in last.values() if v[0] == "Failed")),
           ("Дефектов найдено", len(DEFECTS)),
           ("Дефектов исправлено", sum(1 for d in DEFECTS if d[8] == "Исправлен"))]
sheet(wb, "Summary", ["Показатель", "Значение"], summary, [40, 12])
wb.move_sheet("Summary", offset=-4)

out = os.path.join(ROOT, "docs", "test_cases.xlsx")
wb.save(out)
print("saved", out, "| последний прогон:", runs[-1]["label"])
for k, v in summary:
    print(f"  {k}: {v}")
