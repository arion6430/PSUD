#!/usr/bin/env bash
# Сборка курсовой: report_kr.md -> report_kr.docx, проверка нормоконтроля и переносов таблиц.
set -e
OUT="${OUT:-report_kr.docx}"
cd "$(dirname "$0")/.."
PY=/c/Users/arion/AppData/Local/Programs/Python/Python311/python.exe
$PY kr/crop_shots.py > /dev/null
PYTHONIOENCODING=utf-8 $PY kr/build_kr.py
$PY tools/set_widths.py report_kr.md problems=30,30,36 compare=24,15,15,15,15,16 fr=9,55,17,19 nfr=12,48,40 tables=24,26,46 indexes=27,35,34 volume=40,25,25 triggers=26,24,46 routines=28,14,38,20 access=36,20,18,18 screens=20,42,34 crud=14,40,40 app_b=26,37,37 app_a=6,30,60 app_v=22,22,25,9,22 app_d=22,74 > /dev/null
[ -f kr/pagebreaks.py ] && $PY kr/pagebreaks.py report_kr.md
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/build_word.ps1 -InputPath report_kr.md -OutputPath "$OUT" > /dev/null
$PY kr/toc_style.py "$OUT" > /dev/null
$PY kr/table_fix.py "$OUT" > /dev/null
$PY kr/insert_scans.py "$OUT" > /dev/null
$PY "D:/Создание отчетов/check.py" "$OUT" 2>&1 | tail -1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/word_pages.ps1 -Path "$OUT" > kr/pages.txt
grep -c BREAK kr/pages.txt || true
