"""Диаграммы курсовой работы: архитектура, последовательность, навигация, Гант.

Запуск: python diagrams/kr_diagrams.py  (SVG в diagrams/, PNG делается LibreOffice)
"""
import datetime as dt
import os

HALO = 'paint-order="stroke" stroke="#ffffff" stroke-width="5"'

OUT = os.path.dirname(os.path.abspath(__file__))
FONT = 'font-family="Arial, sans-serif"'
S = 'stroke="#000000" stroke-width="1.5"'


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.o = w, h, []
        self.o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" {FONT}>')
        self.o.append('<defs><marker id="arr" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="9" markerHeight="9" '
                      'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#000"/></marker>'
                      '<marker id="open" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="9" markerHeight="9" '
                      'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10" fill="none" stroke="#000" stroke-width="1.3"/></marker></defs>')
        self.o.append(f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>')

    def text(self, x, y, t, size=13, anchor="middle", extra=""):
        t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.o.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" {extra}>{t}</text>')

    def lines(self, x, y, rows, size=13, anchor="middle", step=None, extra=""):
        step = step or size + 4
        for i, r in enumerate(rows):
            self.text(x, y + i * step, r, size, anchor, extra)

    def rect(self, x, y, w, h, fill="#ffffff", dash=False, rx=0):
        d = ' stroke-dasharray="6,4"' if dash else ""
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" {S}{d}/>')

    def line(self, x1, y1, x2, y2, arrow=True, dash=False, head="arr", width=1.5):
        d = ' stroke-dasharray="7,5"' if dash else ""
        m = f' marker-end="url(#{head})"' if arrow else ""
        self.o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#000" stroke-width="{width}"{d}{m}/>')

    def poly(self, pts, arrow=True, dash=False):
        d = ' stroke-dasharray="7,5"' if dash else ""
        m = ' marker-end="url(#arr)"' if arrow else ""
        p = " ".join(f"{x},{y}" for x, y in pts)
        self.o.append(f'<polyline points="{p}" fill="none" stroke="#000" stroke-width="1.5"{d}{m}/>')

    def save(self, name):
        self.o.append("</svg>")
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write("\n".join(self.o))


# ---------------------------------------------------------------------------
# 1. Архитектура системы
# ---------------------------------------------------------------------------
def architecture():
    s = Svg(1500, 860)
    # пользователи
    for i, (role, login) in enumerate([("Организатор", "org_*"), ("Судья", "ref_*"), ("Капитан", "cap_*")]):
        x = 140 + i * 170
        s.o.append(f'<circle cx="{x}" cy="60" r="16" fill="#fff" {S}/>')
        s.line(x, 76, x, 118, arrow=False)
        s.line(x - 22, 92, x + 22, 92, arrow=False)
        s.line(x, 118, x - 16, 145, arrow=False)
        s.line(x, 118, x + 16, 145, arrow=False)
        s.text(x, 170, role, 14)
        s.text(x, 188, login, 12, extra='font-style="italic"')
    # клиентский уровень
    s.rect(60, 215, 560, 140, rx=8)
    s.text(340, 245, "Клиентский уровень: веб-браузер", 15, extra='font-weight="bold"')
    s.lines(340, 275, ["Chrome, Edge (NFR-04)", "HTML-страницы, формы, вкладки турнира", "сеанс: случайный токен в cookie"], 13)
    for x in (140, 310, 480):
        s.line(x, 192, x, 215)
    # сервер приложения
    s.rect(60, 420, 560, 300, rx=8)
    s.text(340, 450, "Уровень приложения: Python 3.11, Flask 3", 15, extra='font-weight="bold"')
    boxes = [("app.py", ["маршруты экранов,", "пользовательские операции"]),
             ("templates/*.html", ["шаблоны Jinja2:", "15 экранов"]),
             ("db.py", ["соединение psycopg2,", "транзакции, перевод ошибок"]),
             ("config.py", ["параметры подключения", "(env / settings.ini)"])]
    for i, (t, rows) in enumerate(boxes):
        x, y = 85 + (i % 2) * 265, 475 + (i // 2) * 115
        s.rect(x, y, 245, 95)
        s.text(x + 122, y + 26, t, 14, extra='font-weight="bold"')
        s.lines(x + 122, y + 52, rows, 12)
    s.line(340, 355, 340, 420, head="arr")
    s.line(330, 420, 330, 355, head="arr")
    s.text(350, 393, "HTTP: GET-запросы, отправка форм (POST)", 12, "start", 'font-style="italic"')
    # СУБД
    s.rect(800, 215, 640, 505, rx=8)
    s.text(1120, 245, "Уровень данных: PostgreSQL 18, база ligasport", 15, extra='font-weight="bold"')
    db = [("Таблицы (14)", ["турниры, команды, игроки, заявки,", "матчи, протоколы, события,", "статистика, журнал статусов"]),
          ("Представления (3)", ["v_match_calendar, v_open_protocols,", "v_player_stats", "(security_invoker)"]),
          ("Функции и процедуры", ["5 функций, 6 процедур", "SECURITY DEFINER:", "заявка, протокол, спор, перенос"]),
          ("Триггеры (10)", ["переходы статусов, журнал,", "состав, события, расписание,", "сроки турнира"]),
          ("Роли и права", ["league_organizer, league_referee,", "league_captain; 13 учётных", "записей; GRANT / REVOKE"]),
          ("Политики RLS (17)", ["изменения только своих", "турниров, матчей,", "заявок команды"])]
    for i, (t, rows) in enumerate(db):
        x, y = 825 + (i % 2) * 305, 270 + (i // 2) * 145
        s.rect(x, y, 285, 125)
        s.text(x + 142, y + 28, t, 14, extra='font-weight="bold"')
        s.lines(x + 142, y + 56, rows, 12)
    s.line(620, 590, 800, 590)
    s.line(800, 610, 620, 610)
    s.lines(710, 545, ["psycopg2: соединение", "под учётной записью", "пользователя"], 12, extra='font-style="italic"')
    s.lines(710, 640, ["SELECT / INSERT / UPDATE /", "DELETE, CALL процедур;", "ошибки SQLSTATE"], 12, extra='font-style="italic"')
    # сопутствующие компоненты
    s.rect(60, 760, 430, 80, dash=True, rx=8)
    s.lines(275, 790, ["Скрипты развёртывания sql/01–07, deploy.sql", "резервное копирование pg_dump / pg_restore"], 13)
    s.rect(535, 760, 430, 80, dash=True, rx=8)
    s.lines(750, 790, ["Открытый набор StatsBomb Open Data", "tools/import_statsbomb.py → 02b_open_data.sql"], 13)
    s.rect(1010, 760, 430, 80, dash=True, rx=8)
    s.lines(1225, 790, ["Тесты: run_tests.py (35 тест-кейсов),", "gui_scenarios.py (Playwright)"], 13)
    s.line(275, 760, 900, 721, dash=True)
    s.line(750, 760, 1000, 721, dash=True)
    s.line(1225, 760, 1225, 721, dash=True)
    s.save("architecture.svg")


# ---------------------------------------------------------------------------
# 2. Диаграмма последовательностей: подтверждение протокола капитаном
# ---------------------------------------------------------------------------
def sequence():
    s = Svg(1560, 1060)
    heads = ["Капитан", "Веб-интерфейс\n(браузер)", "Приложение Flask\n(app.py, db.py)",
             "sp_confirm_protocol\n(PostgreSQL)", "Триггеры статусов", "Таблицы БД"]
    xs = [110, 330, 570, 830, 1110, 1380]
    top, bottom = 40, 1010
    for i, (h, x) in enumerate(zip(heads, xs)):
        if i == 0:
            s.o.append(f'<circle cx="{x}" cy="{top + 14}" r="13" fill="#fff" {S}/>')
            s.line(x, top + 27, x, top + 58, arrow=False)
            s.line(x - 18, top + 40, x + 18, top + 40, arrow=False)
            s.line(x, top + 58, x - 14, top + 80, arrow=False)
            s.line(x, top + 58, x + 14, top + 80, arrow=False)
            s.text(x, top + 100, "Капитан", 14, extra='font-weight="bold"')
            ly = top + 110
        else:
            s.rect(x - 100, top, 200, 70)
            s.lines(x, top + 30, h.split("\n"), 14, extra='font-weight="bold"')
            ly = top + 70
        s.line(x, ly, x, bottom, arrow=False, dash=True, width=1)
    # активации
    def act(x, y1, y2):
        s.rect(x - 7, y1, 14, y2 - y1)
    act(xs[1], 175, 945)
    act(xs[2], 215, 905)
    act(xs[3], 265, 800)
    act(xs[4], 525, 640)
    y = 180
    msgs = [
        (0, 1, "1: нажать «Подтвердить протокол»", False),
        (1, 2, "2: POST /protocols/13/decision", False),
        (2, 3, "3: CALL sp_confirm_protocol(13, 'confirmed')", False),
        (3, 3, "4: fn_my_team_id(): команда по session_user", False),
        (3, 3, "5: проверки: участник матча, статус sent, нет решения", False),
        (3, 5, "6: INSERT INTO protocol_confirmations", False),
        (3, 5, "7: UPDATE protocols, matches (статусы)", False),
        (5, 4, "8: BEFORE UPDATE: допустимый переход?", False),
        (4, 5, "9: AFTER UPDATE: INSERT INTO status_history", False),
        (3, 5, "10: CALL sp_recalc_tournament_stats: standings, player_stats", False),
        (3, 2, "11: CALL завершён", True),
        (2, 2, "12: COMMIT, сообщение об успехе", False),
        (2, 1, "13: перенаправление на страницу матча", True),
        (1, 0, "14: «Протокол подтверждён», обновлённые статусы", True),
    ]
    ys = [180, 220, 270, 320, 370, 420, 470, 530, 590, 680, 760, 815, 865, 925]
    for (a, b, t, ret), y in zip(msgs, ys):
        if a == b:
            x = xs[a] + 7
            s.poly([(x, y - 8), (x + 45, y - 8), (x + 45, y + 12), (x + 2, y + 12)])
            s.o.append(f'<rect x="{x + 52}" y="{y - 8}" width="{len(t) * 6.9 + 6}" height="18" fill="#ffffff"/>')
            s.text(x + 55, y + 6, t, 13, "start")
        else:
            x1 = xs[a] + (7 if b > a else -7)
            x2 = xs[b] - (7 if b > a else -7)
            s.line(x1, y, x2, y, dash=ret, head="open" if ret else "arr")
            wdt = len(t) * 6.9 + 6
            s.o.append(f'<rect x="{(x1 + x2) / 2 - wdt / 2}" y="{y - 21}" width="{wdt}" height="18" fill="#ffffff"/>')
            s.text((x1 + x2) / 2, y - 7, t, 13)
    # фрагмент alt
    s.o.append('<rect x="760" y="292" width="785" height="505" fill="none" stroke="#000" stroke-width="1.2" stroke-dasharray="4,3"/>')
    s.o.append('<path d="M1545,292 h-300 v24 h290 l10,-10 z" fill="#ffffff" stroke="#000" stroke-width="1.2"/>')
    s.text(1252, 309, "транзакция CALL: при ошибке откат 6–10", 12, "start", 'font-weight="bold"')
    s.save("uml_sequence.svg")


# ---------------------------------------------------------------------------
# 3. Схема навигации между экранами
# ---------------------------------------------------------------------------
def navigation():
    s = Svg(1500, 900)
    def box(x, y, t, sub=None, w=230, h=62, dash=False):
        s.rect(x, y, w, h, dash=dash, rx=6)
        s.text(x + w / 2, y + (26 if sub else 37), t, 14, extra='font-weight="bold"')
        if sub:
            s.text(x + w / 2, y + 47, sub, 12, extra='font-style="italic"')
        return (x, y, w, h)
    login = box(635, 20, "Вход", "логин и пароль СУБД")
    home = box(635, 140, "Главная", "своя для каждой роли")
    s.line(750, 82, 750, 140)
    tours = box(140, 290, "Турниры", "поиск и фильтры")
    apps = box(635, 290, "Заявки команды", "капитан")
    hist = box(1130, 290, "Журнал статусов", "организатор; ссылки на матч, заявку", w=300)
    for b in (tours, apps, hist):
        s.poly([(750, 202), (750, 245), (b[0] + b[2] / 2, 245), (b[0] + b[2] / 2, b[1])])
    tnew = box(20, 430, "Новый турнир", "организатор")
    tour = box(300, 430, "Турнир", "вкладки")
    s.poly([(255, 352), (255, 395), (135, 395), (135, 430)])
    s.poly([(255, 352), (255, 395), (415, 395), (415, 430)])
    s.rect(300, 505, 230, 125, dash=True)
    s.lines(415, 530, ["Календарь · Турнирная", "таблица · Бомбардиры ·", "Заявки · Итоги"], 13)
    s.text(415, 610, "(вкладки одного экрана)", 12, extra='font-style="italic"')
    tedit = box(20, 560, "Редактирование", "организатор турнира")
    s.poly([(300, 470), (260, 470), (260, 591), (250, 591)])
    mnew = box(20, 690, "Новый матч", "организатор турнира")
    s.poly([(300, 480), (275, 480), (275, 721), (250, 721)])
    match = box(600, 690, "Матч", "протокол, события, решения")
    s.poly([(470, 630), (470, 721), (600, 721)])
    apply = box(600, 560, "Подача заявки", "капитан")
    s.poly([(530, 455), (570, 455), (570, 591), (600, 591)])
    app = box(870, 430, "Заявка команды", "состав")
    s.line(865, 352, 960, 430)
    s.poly([(715, 560), (715, 515), (985, 515), (985, 492)])
    delr = box(1130, 430, "Подтверждение", "исключение игрока", dash=True)
    s.line(1100, 461, 1130, 461)
    resch = box(950, 690, "Перенос матча", "организатор")
    s.line(830, 721, 950, 721)
    dele = box(950, 800, "Подтверждение", "удаление события", dash=True)
    s.poly([(715, 752), (715, 831), (950, 831)])
    s.text(20, 880, "Сплошная рамка: экран; пунктирная: страница подтверждения удаления; подпись под названием: кому доступен переход.", 13, "start")
    s.save("navigation.svg")


# ---------------------------------------------------------------------------
# 4. Диаграмма Ганта
# ---------------------------------------------------------------------------
def gantt():
    tasks = [
        ("Выбор и согласование темы", "2026-09-01", "2026-09-21"),
        ("Анализ предметной области, ТЗ (ПР 1–2)", "2026-09-08", "2026-09-23"),
        ("Обзор существующих решений, глава 1", "2026-09-22", "2026-10-26"),
        ("Модель процесса BPMN, UML (ПР 3–4)", "2026-09-24", "2026-10-20"),
        ("Логическая и физическая модели БД (ПР 5–6)", "2026-10-14", "2026-11-06"),
        ("Наполнение, запросы, серверная логика (ПР 7–8)", "2026-11-07", "2026-11-23"),
        ("Разграничение доступа (ПР 9)", "2026-11-16", "2026-11-28"),
        ("Пользовательский интерфейс (ПР 10)", "2026-11-24", "2026-12-05"),
        ("Тестирование (ПР 11)", "2026-12-01", "2026-12-08"),
        ("Предзащита, устранение замечаний (ПР 12–13)", "2026-12-05", "2026-12-14"),
        ("Открытый набор данных, оформление записки", "2026-12-10", "2026-12-21"),
        ("Презентация и подготовка к защите", "2026-12-18", "2026-12-28"),
    ]
    marks = [("21.09 тема", "2026-09-21"), ("26.10 глава 1", "2026-10-26"),
             ("23.11 глава 2", "2026-11-23"), ("14.12 предзащита", "2026-12-14")]
    d0, d1 = dt.date(2026, 9, 1), dt.date(2026, 12, 31)
    left, top, rowh, width = 430, 90, 44, 1050
    days = (d1 - d0).days
    X = lambda d: left + (dt.date.fromisoformat(d) - d0).days * width / days if isinstance(d, str) else left + (d - d0).days * width / days
    h = top + rowh * len(tasks) + 60
    s = Svg(left + width + 40, h)
    # сетка по неделям и подписи месяцев
    d = d0
    while d <= d1:
        x = X(d)
        s.line(x, top - 10, x, top + rowh * len(tasks), arrow=False, width=0.6)
        s.text(x + 2, top - 16, d.strftime("%d.%m"), 11, "start")
        d += dt.timedelta(days=7)
    for m, name in [(9, "Сентябрь"), (10, "Октябрь"), (11, "Ноябрь"), (12, "Декабрь")]:
        a, b = dt.date(2026, m, 1), (dt.date(2026, m + 1, 1) if m < 12 else dt.date(2027, 1, 1))
        s.rect(X(a), 20, X(b) - X(a), 32)
        s.text((X(a) + X(b)) / 2, 42, name, 14, extra='font-weight="bold"')
    for i, (t, a, b) in enumerate(tasks):
        y = top + i * rowh
        s.line(20, y + rowh, left + width, y + rowh, arrow=False, width=0.5)
        s.text(25, y + 28, f"{i + 1}. {t}", 13, "start")
        s.o.append(f'<rect x="{X(a)}" y="{y + 11}" width="{max(4, X(b) - X(a))}" height="{rowh - 22}" '
                   f'fill="#9a9a9a" stroke="#000" stroke-width="1"/>')
    for t, d in marks:
        x = X(d)
        s.line(x, top - 6, x, top + rowh * len(tasks) + 8, arrow=False, dash=True, width=1.4)
        yb = top + rowh * len(tasks) + 14
        s.o.append(f'<path d="M{x},{yb} l7,9 l-7,9 l-7,-9 z" fill="#000"/>')
        s.text(x, yb + 34, t, 12, extra='font-weight="bold"')
    s.save("gantt.svg")


architecture()
sequence()
navigation()
gantt()
print("ok")
