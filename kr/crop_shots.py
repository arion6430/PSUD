"""Готовит фрагменты высоких скриншотов для курсовой (docs/screenshots/kr_*.png).

Обрезка выполняется по ближайшей к заданной высоте пустой строке пикселей,
чтобы граница не проходила через текст. Исходные скриншоты не изменяются.
"""
import os
from PIL import Image, ImageStat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "docs", "screenshots")
CROPS = {"18_protocol_send_error": 625, "44_dispute_resolved": 845, "54_open_match_own_goal": 650}

for name, target in CROPS.items():
    im = Image.open(os.path.join(SHOTS, name + ".png")).convert("RGB")
    def spread(y):
        row = im.crop((0, y, im.width, y + 1)).convert("L")
        return ImageStat.Stat(row).stddev[0]
    best = min(range(max(1, target - 40), min(im.height - 1, target + 40)), key=lambda y: (spread(y), abs(y - target)))
    im.crop((0, 0, im.width, best + 6)).save(os.path.join(SHOTS, "kr_" + name + ".png"))
    print(name, "->", best + 6)
