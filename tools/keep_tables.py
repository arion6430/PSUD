"""Post-build fix for Word pagination: keep captions with their tables, keep each table chunk on one page,
and forbid splitting a row (a listing is one tall row) across pages."""
import re
import shutil
import sys
import zipfile

CAPTION = re.compile(r'^(Таблица \d|Продолжение Таблицы|Листинг |Продолжение Листинга)')


def para_text(p):
    return "".join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', p))


def add_keep_next(p):
    if '<w:keepNext/>' in p:
        return p
    if '<w:pPr>' in p:
        return p.replace('<w:pPr>', '<w:pPr><w:keepNext/>', 1)
    if '<w:pPr ' in p:
        return re.sub(r'(<w:pPr [^>]*>)', r'\1<w:keepNext/>', p, count=1)
    return re.sub(r'(<w:p(?: [^>]*)?>)', r'\1<w:pPr><w:keepNext/></w:pPr>', p, count=1)


def fix_paragraphs(xml, pred):
    return re.sub(r'<w:p(?: [^>]*)?>.*?</w:p>', lambda m: add_keep_next(m.group(0)) if pred(m.group(0)) else m.group(0), xml, flags=re.S)


def cant_split(row):
    if '<w:cantSplit/>' in row:
        return row
    if '<w:trPr>' in row:
        return row.replace('<w:trPr>', '<w:trPr><w:cantSplit/>', 1)
    return re.sub(r'(<w:tr(?: [^>]*)?>)', lambda m: m.group(1) + '<w:trPr><w:cantSplit/></w:trPr>', row, count=1)


def fix_table(tbl):
    rows = re.findall(r'<w:tr(?: [^>]*)?>.*?</w:tr>', tbl, flags=re.S)
    for r in rows:
        tbl = tbl.replace(r, cant_split(r), 1)
    rows = re.findall(r'<w:tr(?: [^>]*)?>.*?</w:tr>', tbl, flags=re.S)
    for r in rows[:-1]:
        tbl = tbl.replace(r, fix_paragraphs(r, lambda p: True), 1)
    return tbl


def process(xml):
    xml = fix_paragraphs(xml, lambda p: '<w:tbl>' not in p and bool(CAPTION.match(para_text(p).strip())))
    return re.sub(r'<w:tbl>.*?</w:tbl>', lambda m: fix_table(m.group(0)), xml, flags=re.S)


for path in sys.argv[1:]:
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                data = process(data.decode("utf-8")).encode("utf-8")
            zout.writestr(item, data)
    shutil.move(tmp, path)
    print("kept", path)
