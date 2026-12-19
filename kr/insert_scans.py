"""Подписанные титульный лист и задание (сканы kr/scan_title.jpeg, kr/scan_task.jpeg) вместо пустого
первого листа, который оставляет build_word.ps1. Каждый скан ставится картинкой «за текстом» на всю
страницу, поэтому поля раздела остаются по ГОСТ, а номер страницы в этом разделе не печатается."""
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCANS = [("scan_title.jpeg", "Титульный лист"), ("scan_task.jpeg", "Задание на курсовую работу")]
EMU = 12700
W, H = round(578.16 * EMU), round(824.4 * EMU)            # размер скана
PAGE_W, PAGE_H = 11906 * 635, 16838 * 635                 # A4 в EMU (twip * 635)
OFF_X, OFF_Y = (PAGE_W - W) // 2, (PAGE_H - H) // 2
PLACEHOLDER = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def anchor(rid, n, name):
    return (
        '<w:r><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="1" '
        'behindDoc="1" locked="1" layoutInCell="1" allowOverlap="1">'
        '<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{OFF_X}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{OFF_Y}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{W}" cy="{H}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
        f'<wp:docPr id="{9000 + n}" name="{name}"/><wp:cNvGraphicFramePr/>'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:nvPicPr><pic:cNvPr id="{9000 + n}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{W}" cy="{H}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        '</a:graphicData></a:graphic></wp:anchor></w:drawing></w:r>'
    )


def main(path):
    path = Path(path)
    if not all((HERE / f).exists() for f, _ in SCANS):
        print("insert_scans: сканов титула и задания нет, первый лист остаётся пустым")
        return
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    doc = files["word/document.xml"].decode("utf-8")
    if not doc.startswith(PLACEHOLDER, doc.index("<w:body>") + len("<w:body>")):
        sys.exit("insert_scans: первый абзац документа не пустой лист под титул")
    rels = files["word/_rels/document.xml.rels"].decode("utf-8")
    paras = []
    for n, (fname, name) in enumerate(SCANS):
        rid = f"rIdScan{n}"
        files[f"word/media/{fname}"] = (HERE / fname).read_bytes()
        rels = rels.replace("</Relationships>",
                            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/'
                            f'2006/relationships/image" Target="media/{fname}"/></Relationships>')
        paras.append(f'<w:p>{anchor(rid, n, name)}<w:r><w:br w:type="page"/></w:r></w:p>')
    doc = doc.replace(PLACEHOLDER, "".join(paras), 1)
    ct = files["[Content_Types].xml"].decode("utf-8")
    if 'Extension="jpeg"' not in ct:
        ct = ct.replace("</Types>", '<Default Extension="jpeg" ContentType="image/jpeg"/></Types>')
    files["word/document.xml"] = doc.encode("utf-8")
    files["word/_rels/document.xml.rels"] = rels.encode("utf-8")
    files["[Content_Types].xml"] = ct.encode("utf-8")
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            z.writestr(n, data)
    tmp.replace(path)
    print(f"scans inserted -> {path}")


if __name__ == "__main__":
    main(sys.argv[1])
