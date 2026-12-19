"""Одинарный интервал строк оглавления (стили TOC1–TOC3), чтобы СОДЕРЖАНИЕ помещалось на одну страницу."""
import re, shutil, sys, tempfile, zipfile

path = sys.argv[1]
line = sys.argv[2] if len(sys.argv) > 2 else "310"
tmp = tempfile.mktemp(suffix=".docx")
with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == "word/styles.xml":
            st = data.decode("utf-8")
            for sid in ("TOC1", "TOC2", "TOC3"):
                st = re.sub(r'(<w:style [^>]*w:styleId="%s"[^>]*>.*?<w:pPr>)' % sid,
                            r'\1<w:spacing w:before="0" w:after="0" w:line="%s" w:lineRule="exact"/>' % line, st, count=1, flags=re.S)
            data = st.encode("utf-8")
        zout.writestr(item, data)
shutil.move(tmp, path)
print("toc spacing", line)
