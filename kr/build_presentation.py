"""Презентация к защите курсовой: фон, макеты и титульный лист берутся из шаблона
(презентация-образец .pptx), слайды 2–13 строятся по плану приложения А.
Запуск: python kr/build_presentation.py <шаблон.pptx> [выход.pptx]"""
import copy
import sys
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Pt

ROOT = Path(__file__).resolve().parent.parent
DIA, SHOT = ROOT / "diagrams", ROOT / "docs" / "screenshots"
PINK, ROW, ROSE, INK, GREY = "E8BCC0", "F2F7FF", "B5485A", "262626", "595959"


def rgb(h):
    return RGBColor.from_string(h)


# ---------- примитивы ----------
def set_par(p, text, size=None, bold=None, color=None, bullet=False, level_indent=18, space_after=4, align=None):
    for r in list(p.runs)[1:]:
        r._r.getparent().remove(r._r)
    run = p.runs[0] if p.runs else p.add_run()
    run.text = text
    if size: run.font.size = Pt(size)
    if bold is not None: run.font.bold = bold
    if color: run.font.color.rgb = rgb(color)
    p.space_after = Pt(space_after)
    if align is not None: p.alignment = align
    pPr = p._p.get_or_add_pPr()
    for t in ("a:buNone", "a:buChar", "a:buFont"):
        for e in pPr.findall(qn(t)):
            pPr.remove(e)
    if bullet:
        pPr.set("marL", str(Pt(level_indent)))
        pPr.set("indent", str(-Pt(level_indent)))
        f = etree.SubElement(pPr, qn("a:buFont")); f.set("typeface", "Arial")
        c = etree.SubElement(pPr, qn("a:buChar")); c.set("char", "•")
    else:
        etree.SubElement(pPr, qn("a:buNone"))
    return run


def text(slide, x, y, w, h, items, size=18, color=INK, anchor=MSO_ANCHOR.TOP, name=None):
    """items: строка или список; элемент — строка, ('• ', текст) для пункта, или dict."""
    tb = slide.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
    if name: tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Pt(0)
    tf.margin_top = tf.margin_bottom = Pt(2)
    if isinstance(items, (str, dict)):
        items = [items]
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if isinstance(it, str):
            it = {"t": it}
        elif isinstance(it, tuple):
            it = {"t": it[1], "bullet": True}
        set_par(p, it["t"], size=it.get("size", size), bold=it.get("bold", False), color=it.get("color", color),
                bullet=it.get("bullet", False), space_after=it.get("after", 4), align=it.get("align"))
    return tb


def card(slide, x, y, w, h, fill=ROW, name=None):
    from pptx.enum.shapes import MSO_SHAPE
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Pt(x), Pt(y), Pt(w), Pt(h))
    s.adjustments[0] = 0.08
    s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    s.line.fill.background()
    s.shadow.inherit = False
    if name: s.name = name
    return s


def stat(slide, x, y, w, number, label, num_size=40):
    text(slide, x, y, w, num_size * 1.25, {"t": number, "size": num_size, "bold": True, "color": ROSE})
    text(slide, x, y + num_size * 1.25, w, 44, {"t": label, "size": 14, "color": GREY})


def picture(slide, path, x, y, w, h, align="center"):
    from PIL import Image
    iw, ih = Image.open(path).size
    k = min(w / iw, h / ih)
    pw, ph = iw * k, ih * k
    px = x + (w - pw) / 2 if align == "center" else x
    pic = slide.shapes.add_picture(str(path), Pt(px), Pt(y + (h - ph) / 2), Pt(pw), Pt(ph))
    ln = pic.line; ln.color.rgb = rgb("D9D9D9"); ln.width = Pt(0.75)
    return pic


def table(slide, x, y, colw, rows, size=13, row_h=22, first_col_bold=False):
    shp = slide.shapes.add_table(len(rows), len(colw), Pt(x), Pt(y), Pt(sum(colw)), Pt(row_h * len(rows)))
    tbl = shp.table
    for j, w in enumerate(colw):
        tbl.columns[j].width = Pt(w)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Pt(row_h)
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.margin_left = c.margin_right = Pt(5)
            c.margin_top = c.margin_bottom = Pt(2)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid(); c.fill.fore_color.rgb = rgb(PINK if i == 0 else ROW)
            p = c.text_frame.paragraphs[0]
            hdr = i == 0
            col = "FFFFFF" if hdr else INK
            if not hdr and val in ("да",): col = "2E7D32"
            if not hdr and val in ("нет",): col = "9E9E9E"
            set_par(p, val, size=size, bold=hdr or (first_col_bold and j == 0), color=col, space_after=0,
                    align=PP_ALIGN.CENTER if (hdr or j > 0) and len(colw) > 3 else None)
    return shp


# ---------- сборка ----------
class Deck:
    def __init__(self, template):
        self.prs = Presentation(template)
        sld = self.prs.slides._sldIdLst
        for sid in list(sld)[1:]:                      # оставляем только титульный слайд образца
            self.prs.part.drop_rel(sid.rId)
            sld.remove(sid)
        self.layout = self.prs.slide_layouts[1]          # «Заголовок и объект», как в образце
        self.n = 1

    def slide(self, title):
        s = self.prs.slides.add_slide(self.layout)
        self.n += 1
        for ph in list(s.placeholders):
            if ph.placeholder_format.type != 1:        # оставляем только заголовок
                ph._element.getparent().remove(ph._element)
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Pt(66), Pt(22), Pt(828), Pt(70)
        t.text = title
        t.text_frame.paragraphs[0].runs[0].font.size = Pt(36)
        text(s, 921, 511, 30, 22, {"t": str(self.n), "size": 12, "align": PP_ALIGN.RIGHT}, name="Номер слайда")
        return s


def title_slide(deck):
    s = deck.prs.slides[0]
    by = {}
    for sh in s.shapes:
        if sh.has_text_frame:
            by.setdefault(sh.name, []).append(sh)
    tb14 = by["TextBox 14"][0].text_frame.paragraphs
    tb14[0].runs[0].text = "Курсовая работа по дисциплине «Проектирование систем управления данными» по теме:"
    for r in tb14[0].runs[1:]: r.text = ""
    tb14[1].runs[1].text = "Проектирование информационной системы управления любительскими спортивными турнирами и лигами «ЛигаСпорт»"
    for r in tb14[1].runs[3:]: r.text = ""
    p = by["TextBox 9"][0].text_frame.paragraphs
    p[0].runs[0].text = "Автор: студент группы ИНБО-20-23"
    for r in p[0].runs[1:]: r.text = ""
    p[1].runs[0].text = "Мнацаканян Артем Андреевич"
    p[1].runs[1].text = "Руководитель: к.т.н., доцент кафедры прикладной математики"
    for r in p[1].runs[2:]: r.text = ""
    p[2].runs[0].text = "Парамонов А.А."
    for r in p[2].runs[1:]: r.text = ""
    for sh in by["Google Shape;173;p1"]:
        sh.text_frame.paragraphs[0].runs[0].text = "Москва 2026"


def build(template, out):
    d = Deck(template)
    title_slide(d)

    # 2 Актуальность и цель
    s = d.slide("Актуальность и цель работы")
    card(s, 66, 100, 400, 260)
    text(s, 84, 114, 366, 300, [
        {"t": "Как лиги работают сейчас", "bold": True, "size": 22, "after": 10},
        ("•", "заявки и составы — в мессенджерах, игрок может играть за две команды"),
        ("•", "протокол на бумаге, счёт расходится с голами"),
        ("•", "результат не подтверждается командами, споры не фиксируются"),
        ("•", "таблицу пересчитывают вручную, нет истории изменений"),
    ], size=19)
    text(s, 490, 100, 350, 330, [
        {"t": "Цель", "bold": True, "size": 20, "color": ROSE, "after": 4},
        {"t": "Спроектировать и реализовать ИС «ЛигаСпорт» с реляционной БД, серверной логикой и веб-интерфейсом "
              "для организатора, судьи и капитана", "size": 17, "after": 12},
        {"t": "Задачи", "bold": True, "size": 20, "color": ROSE, "after": 4},
        ("•", "анализ предметной области и аналогов, требования"),
        ("•", "архитектура, BPMN и UML-модели"),
        ("•", "логическая и физическая модели БД"),
        ("•", "триггеры, функции, процедуры, права доступа"),
        ("•", "интерфейс, наполнение данными, тестирование"),
    ], size=16)

    # 3 Аналоги
    s = d.slide("Анализ существующих решений")
    rows = [["Критерий", "LeagueApps", "Challonge", "OpenSports", "ЛигаХаб", "ЛигаСпорт"],
            ["Заявки и составы команд", "да", "нет", "да", "частично", "да"],
            ["Протокол с событиями матча", "нет", "нет", "нет", "нет", "да"],
            ["Подтверждение результата командами", "нет", "нет", "нет", "нет", "да"],
            ["Роли организатора, судьи, капитана", "частично", "нет", "частично", "нет", "да"],
            ["Журнал изменений статусов", "нет", "нет", "нет", "нет", "да"],
            ["Хранение данных", "у поставщика", "у поставщика", "у поставщика", "у поставщика", "своя СУБД"]]
    table(s, 66, 100, [268, 112, 112, 112, 112, 112], rows, size=15, row_h=38)
    text(s, 66, 382, 760, 60, "Ни одно решение не поддерживает полный цикл: судья заполняет протокол → команды "
         "подтверждают → организатор решает спор → таблица считается только по утверждённым результатам.", size=16)

    # 4 Требования
    s = d.slide("Требования к системе")
    roles = [("Организатор", ["турниры и календарь", "назначение судей", "заявки, переносы матчей", "решение споров"]),
             ("Судья", ["протокол матча: счёт и события", "отправка протокола командам", "матчи без протокола"]),
             ("Капитан", ["заявка и состав команды", "подтверждение или оспаривание протокола"])]
    for i, (role, items) in enumerate(roles):
        x = 66 + i * 196
        card(s, x, 100, 180, 236)
        text(s, x + 14, 112, 156, 220, [{"t": role, "bold": True, "size": 20, "color": ROSE, "after": 8}] +
             [("•", t) for t in items], size=16)
    text(s, 66, 352, 572, 80, [
        {"t": "13 функциональных требований", "bold": True, "size": 18, "after": 2},
        {"t": "Таблица и статистика считаются автоматически, итоговый отчёт и журнал статусов доступны по ролям.",
         "size": 16}])
    text(s, 664, 100, 190, 330, [
        {"t": "Нефункциональные", "bold": True, "size": 20, "after": 8},
        ("•", "отклик ≤ 2 с при 50 пользователях"),
        ("•", "доступность 99 %"),
        ("•", "резервная копия раз в сутки, восстановление ≤ 1 ч"),
        ("•", "Chrome, Firefox, Edge"),
    ], size=16)

    # 5 Архитектура
    s = d.slide("Архитектура системы")
    picture(s, DIA / "architecture.png", 66, 96, 560, 340, align="left")
    text(s, 646, 104, 200, 320, [
        {"t": "Три уровня", "bold": True, "size": 20, "color": ROSE, "after": 4},
        {"t": "браузер → Flask → PostgreSQL 18", "size": 17, "after": 14},
        {"t": "Вход под учётной записью СУБД", "bold": True, "size": 20, "color": ROSE, "after": 4},
        {"t": "приложение подключается к базе от имени пользователя, поэтому права и правила лиги проверяет "
              "сама СУБД, а не код интерфейса", "size": 17},
    ])

    # 6 BPMN
    s = d.slide("Модель процесса: фиксация результата матча")
    picture(s, DIA / "bpmn.png", 66, 88, 780, 330)
    text(s, 66, 426, 770, 44, "BPMN 2.0: судья заполняет протокол, оба капитана подтверждают или оспаривают, "
         "организатор утверждает протокол или решает спор, система пересчитывает таблицу.", size=16)

    # 7 UML
    s = d.slide("UML-модели системы")
    picture(s, DIA / "uml_class.png", 66, 96, 500, 300, align="left")
    text(s, 66, 400, 500, 26, {"t": "Классы: 14 классов с атрибутами и методами", "size": 14, "color": GREY})
    picture(s, DIA / "uml_use_case.png", 590, 96, 250, 120)
    text(s, 590, 218, 250, 40, {"t": "Варианты использования: 3 актора, 13 вариантов", "size": 14, "color": GREY})
    picture(s, DIA / "uml_sequence.png", 590, 266, 250, 140)
    text(s, 590, 408, 250, 26, {"t": "Последовательности: подтверждение протокола", "size": 14, "color": GREY})

    # 8 Модель данных
    s = d.slide("Модель данных")
    picture(s, DIA / "er_model.png", 66, 96, 600, 340, align="left")
    for i, (num, lab) in enumerate([("14", "сущностей, нотация Crow's Foot"), ("3НФ", "нормализация модели"),
                                     ("9", "дополнительных индексов"), ("3", "представления для интерфейса")]):
        stat(s, 690, 96 + i * 84, 150, num, lab, num_size=30)

    # 9 Серверная логика
    s = d.slide("Серверная логика на PL/pgSQL")
    for i, (num, lab) in enumerate([("10", "триггеров"), ("5", "функций"), ("6", "процедур")]):
        stat(s, 66 + i * 150, 96, 140, num, lab, num_size=44)
    steps = [("sp_send_protocol", "сверка счёта с голами, отправка командам"),
             ("sp_confirm_protocol", "решение капитана, утверждение при двух подтверждениях"),
             ("sp_resolve_dispute", "решение организатора по спору"),
             ("sp_recalc_tournament_stats", "таблица и статистика по утверждённым протоколам")]
    for i, (nm, d_) in enumerate(steps):
        x = 66 + i * 196
        card(s, x, 218, 180, 130)
        text(s, x + 12, 230, 158, 112, [{"t": nm, "bold": True, "size": 13, "color": ROSE, "after": 6},
                                       {"t": d_, "size": 15}])
        if i < 3:
            text(s, x + 180, 268, 16, 30, {"t": "→", "size": 18, "bold": True, "color": ROSE})
    text(s, 66, 362, 760, 70, "Триггеры проверяют правила лиги при любом изменении данных: переходы статусов, "
         "состав заявки, занятость команд и судьи, события только для игроков из состава.", size=17)

    # 10 Доступ
    s = d.slide("Разграничение доступа")
    rows = [["Операция", "Организатор", "Судья", "Капитан"],
            ["Чтение турниров, календаря, таблицы", "да", "да", "да"],
            ["Турниры, календарь, судьи, споры", "свои турниры", "нет", "нет"],
            ["Протокол и события матча", "нет", "свои матчи", "нет"],
            ["Заявка, состав, решение по протоколу", "нет", "нет", "своя команда"],
            ["Журнал статусов", "да", "нет", "нет"],
            ["Прямое изменение статистики и журнала", "нет", "нет", "нет"]]
    table(s, 66, 100, [350, 150, 130, 150], rows, size=16, row_h=38)
    text(s, 66, 382, 760, 56, "Групповые роли league_organizer, league_referee, league_captain; GRANT на процедуры "
         "и политики построчного доступа (RLS). Проверено 29 сценариев доступа.", size=17)

    # 11 Интерфейс
    s = d.slide("Интерфейс системы")
    picture(s, SHOT / "21_captain_protocol.png", 66, 96, 420, 250)
    picture(s, SHOT / "22_table_recalculated.png", 500, 96, 344, 250)
    text(s, 66, 350, 420, 24, {"t": "Капитан подтверждает протокол", "size": 13, "color": GREY, "align": PP_ALIGN.CENTER})
    text(s, 500, 350, 344, 24, {"t": "Таблица пересчитана после утверждения", "size": 13, "color": GREY,
                                "align": PP_ALIGN.CENTER})
    text(s, 66, 386, 760, 50, "15 экранов на Flask, набор действий зависит от роли. Ошибки ограничений и триггеров "
         "СУБД показываются пользователю понятным сообщением.", size=17)

    # 12 Данные и тестирование
    s = d.slide("Данные и тестирование")
    picture(s, SHOT / "52_open_table.png", 66, 92, 600, 232, align="left")
    text(s, 66, 328, 600, 24, {"t": "Группа A Кубка Америки 2024 по открытым данным StatsBomb совпадает "
                                    "с реальными итогами", "size": 13, "color": GREY})
    for i, (num, lab) in enumerate([("2200", "записей, из них 1807 — открытый набор"),
                                     ("35", "автоматизированных тест‑кейсов"),
                                     ("0,87 с", "отклик для 95 % запросов при 50 пользователях"),
                                     ("pg_dump", "копия восстанавливается в новую базу")]):
        stat(s, 66 + i * 192, 360, 176, num, lab, num_size=28)

    # 13 Заключение
    s = d.slide("Заключение")
    text(s, 66, 96, 470, 340, [
        {"t": "Результаты", "bold": True, "size": 22, "color": ROSE, "after": 8},
        ("•", "система «ЛигаСпорт» реализует полный цикл фиксации и подтверждения результата матча"),
        ("•", "правила лиги и права пользователей проверяет СУБД"),
        ("•", "14 сущностей в 3НФ, 10 триггеров, 5 функций, 6 процедур, 3 роли"),
        ("•", "требования к функциям, отклику и резервному копированию выполнены"),
    ], size=18)
    card(s, 560, 100, 284, 225)
    text(s, 578, 114, 252, 230, [
        {"t": "Развитие", "bold": True, "size": 22, "color": ROSE, "after": 8},
        ("•", "регистрация пользователей через интерфейс"),
        ("•", "уведомления участникам"),
        ("•", "мобильная версия"),
        ("•", "турниры на выбывание с автоматической сеткой"),
    ], size=17)

    d.prs.save(out)
    print("saved", out, "slides:", len(d.prs.slides))


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "presentation_kr.pptx"))  # шаблон: kr/presentation_template.pptx
