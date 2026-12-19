import re
import shutil
import sys
import zipfile

TARGET = 8640000  # 24 cm in EMU


def scale(m):
    cx, cy = int(m.group(2)), int(m.group(3))
    if cx < 6000000:
        return m.group(0)
    k = TARGET / cx
    return f'{m.group(1)} cx="{TARGET}" cy="{round(cy * k)}"'


for path in sys.argv[1:]:
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                s = data.decode("utf-8")
                s = re.sub(r'(<wp:extent|<a:ext) cx="(\d+)" cy="(\d+)"', scale, s)
                data = s.encode("utf-8")
            zout.writestr(item, data)
    shutil.move(tmp, path)
    print("widened", path)
