"""Доводка вёрстки курсовой. Текст таблиц (стиль «Текст таблицы внутри ПМ»): выравнивание влево вместо по ширине
и возможность переноса длинных идентификаторов после символа «_» (невидимый пробел нулевой ширины).
Листинги имеют другой стиль и не затрагиваются."""
import re, shutil, sys, tempfile, zipfile

path = sys.argv[1]
ZW = "\u200b"
tmp = tempfile.mktemp(suffix=".docx")
with zipfile.ZipFile(path) as zin:
    st = zin.read("word/styles.xml").decode("utf-8")
    sid = re.search(r'<w:style [^>]*w:styleId="([^"]+)"[^>]*>\s*<w:name w:val="Текст таблицы внутри ПМ"', st).group(1)
    def style_left(m):
        s = m.group(0)
        s = re.sub(r'<w:jc w:val="[^"]*"\s*/>', "", s)
        return s.replace("<w:pPr>", '<w:pPr><w:jc w:val="left"/>', 1) if "<w:pPr>" in s else s.replace("</w:name>", '</w:name>', 1)
    st = re.sub(r'<w:style [^>]*w:styleId="%s".*?</w:style>' % sid, style_left, st, count=1, flags=re.S)
    doc = zin.read("word/document.xml").decode("utf-8")
    def para(m):
        p = m.group(0)
        if '<w:pStyle w:val="%s"' % sid not in p:
            return p
        p = re.sub(r'<w:jc w:val="both"\s*/>', '<w:jc w:val="left"/>', p)
        return re.sub(r"(<w:t[^>]*>)([^<]*)(</w:t>)", lambda t: t.group(1) + t.group(2).replace("_", "_" + ZW) + t.group(3), p)
    doc = re.sub(r"<w:p>.*?</w:p>|<w:p .*?</w:p>", para, doc, flags=re.S)
    # пустые ячейки получают от pandoc стиль Compact (14 пт) и раздувают высоту строки
    doc = re.sub(r"<w:tc>.*?</w:tc>", lambda c: c.group(0).replace('<w:pStyle w:val="Compact" />', '<w:pStyle w:val="%s" />' % sid), doc, flags=re.S)
    # подзаголовки групп списка источников не отрываются от первого источника группы
    def keep(m):
        p = m.group(0)
        txt = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p))
        if txt.startswith("К разделу ") and "<w:keepNext/>" not in p:
            p = re.sub(r"<w:pPr>", "<w:pPr><w:keepNext/>", p, count=1)
        return p
    doc = re.sub(r"<w:p>.*?</w:p>|<w:p .*?</w:p>", keep, doc, flags=re.S)
    # номер рисунка, таблицы или листинга не отрывается от слова при переносе строки или страницы
    doc = re.sub(r"(<w:t[^>]*>)([^<]*)(</w:t>)", lambda t: t.group(1) + re.sub(r"(Рисун(?:ок|ке|ка)|Таблиц[аеыу]|Листинг[еа]?|Продолжение Таблицы|Продолжение Листинга) (?=[0-9А-Г])", "\\1\u00a0", t.group(2)) + t.group(3), doc)
    # словарь данных (приложение В): минимальная высота строк, чтобы таблица равномерно занимала страницы
    a = doc.find(">ПРИЛОЖЕНИЕ В<"); b = doc.find(">ПРИЛОЖЕНИЕ Г<")
    if 0 < a < b:
        part = doc[a:b].replace("<w:trPr><w:cantSplit/>", '<w:trPr><w:cantSplit/><w:trHeight w:val="380" w:hRule="atLeast"/>')
        doc = doc[:a] + part + doc[b:]
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/styles.xml":
                data = st.encode("utf-8")
            elif item.filename == "word/document.xml":
                data = doc.encode("utf-8")
            zout.writestr(item, data)
shutil.move(tmp, path)
print("table text: left, breaks after _ ; style", sid)
