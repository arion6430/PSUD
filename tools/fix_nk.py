"""Post-build normokontrol fixes:
1) a real centered "СОДЕРЖАНИЕ" level-1 heading before the TOC field (excluded from the TOC itself);
2) heading paragraphs get the 1.25 cm first-line indent and left alignment (numbering is text, so the style's numbering indent is lost);
3) bulleted list gets a working bullet numbering definition (marker at 1.25 cm, text at 2.25 cm).
"""
import re
import shutil
import sys
import zipfile

HEADINGS = ("a", "a0", "a1")
BULLET_STYLE = "a3"
BULLET_NUM = "9700"

BULLET_ABSTRACT = (
    f'<w:abstractNum w:abstractNumId="{BULLET_NUM}"><w:multiLevelType w:val="singleLevel"/>'
    '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/>'
    f'<w:pStyle w:val="{BULLET_STYLE}"/><w:lvlText w:val=""/><w:lvlJc w:val="left"/>'
    '<w:pPr><w:tabs><w:tab w:val="num" w:pos="1276"/></w:tabs><w:ind w:left="1276" w:hanging="567"/></w:pPr>'
    '<w:rPr><w:rFonts w:ascii="Symbol" w:hAnsi="Symbol" w:hint="default"/></w:rPr></w:lvl></w:abstractNum>'
)
BULLET_NUM_XML = f'<w:num w:numId="{BULLET_NUM}"><w:abstractNumId w:val="{BULLET_NUM}"/></w:num>'


def fix_document(xml):
    toc = re.search(r'<w:p><w:pPr><w:pStyle w:val="(a)"/><w:jc w:val="center"/><w:numPr>.*?</w:numPr></w:pPr>'
                    r'(<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText[^>]*> TOC .*?</w:p>)', xml, re.S)
    if toc:
        heading = ('<w:p><w:pPr><w:pStyle w:val="a"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="0"/></w:numPr>'
                   '<w:ind w:left="0" w:firstLine="0"/><w:jc w:val="center"/><w:outlineLvl w:val="9"/></w:pPr>'
                   '<w:r><w:t>СОДЕРЖАНИЕ</w:t></w:r></w:p>')
        body = re.sub(r'(<w:fldChar w:fldCharType="separate"/></w:r>)<w:r><w:t[^>]*>[^<]*</w:t></w:r>', lambda m: m.group(1), toc.group(2), count=1)
        field = '<w:p><w:pPr><w:pStyle w:val="TOC1"/></w:pPr>' + body
        xml = xml[:toc.start()] + heading + field + xml[toc.end():]

    def heading_indent(m):
        p = m.group(0)
        if 'СОДЕРЖАНИЕ' in p or '<w:ind ' in p.split('</w:pPr>')[0]:
            return p
        return p.replace('</w:pPr>', '<w:ind w:left="0" w:firstLine="709"/><w:jc w:val="left"/></w:pPr>', 1)
    xml = re.sub(r'<w:p><w:pPr><w:pStyle w:val="(?:%s)"\s*/>.*?</w:p>' % "|".join(HEADINGS), heading_indent, xml, flags=re.S)

    def bullet(m):
        p = m.group(0)
        if '<w:numPr>' in p:
            return p
        return re.sub(r'(<w:pStyle w:val="%s"\s*/>)' % BULLET_STYLE,
                      r'\1<w:numPr><w:ilvl w:val="0"/><w:numId w:val="%s"/></w:numPr>' % BULLET_NUM, p, count=1)
    return re.sub(r'<w:p><w:pPr><w:pStyle w:val="%s"\s*/>.*?</w:p>' % BULLET_STYLE, bullet, xml, flags=re.S)


def fix_numbering(xml):
    if f'w:abstractNumId="{BULLET_NUM}"' in xml:
        return xml
    first_num = xml.find('<w:num ')
    xml = xml[:first_num] + BULLET_ABSTRACT + xml[first_num:]
    return xml.replace('</w:numbering>', BULLET_NUM_XML + '</w:numbering>')


def fix_styles(xml):
    return re.sub(r'(w:styleId="%s".*?<w:numId w:val=")\d+(")' % BULLET_STYLE, r'\g<1>%s\2' % BULLET_NUM, xml, count=1, flags=re.S)


FIXERS = {"word/document.xml": fix_document, "word/numbering.xml": fix_numbering, "word/styles.xml": fix_styles}

for path in sys.argv[1:]:
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in FIXERS:
                data = FIXERS[item.filename](data.decode("utf-8")).encode("utf-8")
            zout.writestr(item, data)
    shutil.move(tmp, path)
    print("nk-fixed", path)
