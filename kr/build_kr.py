"""Собирает report_kr.md (курсовая работа) из kr_body.md.

Метки {src:ключ} заменяются ссылками [N.M] по нормоконтролю: N — номер главы,
M — порядковый номер источника внутри главы в порядке первого упоминания.
Формирует список источников по главам и приложения Б, В, Г.
Запуск: python kr/build_kr.py [аннотация.txt]
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ACC = "дата обращения: 18.12.2026"

SOURCES = {
    # --- глава 1 -------------------------------------------------------------
    "mff": (1, f"Московская федерация футбола: информационная система для всех видов футбола [Электронный ресурс] // Workspace. — Режим доступа: https://workspace.ru/cases/moskovskaya-federaciya-futbola/ ({ACC})."),
    "dama": (1, "DAMA-DMBOK: Свод знаний по управлению данными. Второе издание / DAMA International ; пер. с англ. Г. Агафонова. — М. : Олимп-Бизнес, 2020. — 828 с."),
    "watson": (1, "Watson R. T. Data Management. — Athens : University of Georgia, 2022. — 619 p."),
    "leagueapps": (1, f"LeagueApps. Sports management software [Электронный ресурс]. — Режим доступа: https://leagueapps.com/ ({ACC})."),
    "challonge": (1, f"Challonge. Tournament brackets and management [Электронный ресурс]. — Режим доступа: https://challonge.com/ ({ACC})."),
    "opensports": (1, f"OpenSports: leagues, tournaments and pickup [Электронный ресурс] // App Store. — Режим доступа: https://apps.apple.com/ru/app/opensports/id1056940981 ({ACC})."),
    "ligahub": (1, f"Слепил небольшой сервис для оргов футбольных лиг и турниров [Электронный ресурс] // Spark.ru. — Режим доступа: https://spark.ru/startup/ligahub/blog/355280/slepil-nebolshoj-servis-dlya-orgov-futbolnih-lig-i-turnirov ({ACC})."),
    "gost34602": (1, "ГОСТ 34.602–2020. Информационные технологии. Комплекс стандартов на автоматизированные системы. Техническое задание на создание автоматизированной системы. — Введ. 2022-01-01."),
    "gostr59793": (1, "ГОСТ Р 59793–2021. Информационные технологии. Комплекс стандартов на автоматизированные системы. Автоматизированные системы. Стадии создания. — Введ. 2022-04-30."),
    "iso25010": (1, "ISO/IEC 25010:2023. Systems and software engineering. Systems and software Quality Requirements and Evaluation (SQuaRE). Product quality model. — Geneva : ISO, 2023."),
    "iso29148": (1, "ISO/IEC/IEEE 29148:2018. Systems and software engineering. Life cycle processes. Requirements engineering. — Geneva : ISO, 2018."),
    # --- глава 2 -------------------------------------------------------------
    "ananchenko": (2, "Ананченко И. В., Войтюк Т. Е., Марченко Е. В. Архитектура информационных систем. — СПб. : Университет ИТМО, 2024. — 57 с."),
    "bpmn": (2, "Business Process Model and Notation (BPMN). Version 2.0.2. — Needham : Object Management Group, 2014. — 532 p."),
    "uml": (2, "OMG Unified Modeling Language (OMG UML). Version 2.5.1. — Needham : Object Management Group, 2017. — 796 p."),
    "coronel": (2, "Coronel C., Morris S. Database Systems: Design, Implementation, & Management. 13th ed. — Boston : Cengage Learning, 2019. — 906 p."),
    "osipov": (2, "Осипов Д. Л. Технологии проектирования баз данных. — М. : ДМК Пресс, 2019. — 498 с."),
    "burtseva": (2, "Бурцева Е. В. [и др.] Базы данных : учебное пособие. — Тамбов : Издательский центр ФГБОУ ВО «ТГТУ», 2023."),
    "novikov": (2, "Новиков Б. А., Горшкова Е. А., Графеева Н. Г. Основы технологий баз данных : учебное пособие / под ред. Е. В. Рогова. — 2-е изд. — М. : ДМК Пресс, 2020. — 582 с."),
    "vanina": (2, "PostgreSQL. Разработка баз данных : учебник / М. Ф. Ванина, А. Г. Ерохин, Н. В. Тутова [и др.]. — М. : Русайнс, 2023."),
    "mamedli": (2, "Мамедли Р. Э. Системы управления базами данных : учебное пособие. — Нижневартовск : НВГУ, 2021. — 124 с."),
    "pg_index": (2, f"PostgreSQL 18 Documentation. Indexes [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/indexes.html ({ACC})."),
    "pg_view": (2, f"PostgreSQL 18 Documentation. CREATE VIEW [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/sql-createview.html ({ACC})."),
    "statsbomb": (2, f"StatsBomb Open Data [Электронный ресурс] : открытые данные футбольных матчей. — Режим доступа: https://github.com/statsbomb/open-data ({ACC})."),
    "pg_trig": (2, f"PostgreSQL 18 Documentation. Triggers [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/triggers.html ({ACC})."),
    "pg_plpgsql": (2, f"PostgreSQL 18 Documentation. PL/pgSQL — SQL Procedural Language [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/plpgsql.html ({ACC})."),
    "pg_constr": (2, f"PostgreSQL 18 Documentation. Constraints [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/ddl-constraints.html ({ACC})."),
    "pg_tx": (2, f"PostgreSQL 18 Documentation. Transaction Isolation [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/transaction-iso.html ({ACC})."),
    "pg_grant": (2, f"PostgreSQL 18 Documentation. GRANT [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/sql-grant.html ({ACC})."),
    "pg_rls": (2, f"PostgreSQL 18 Documentation. Row Security Policies [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/ddl-rowsecurity.html ({ACC})."),
    # --- глава 3 -------------------------------------------------------------
    "flask": (3, f"Flask Documentation (3.1.x) [Электронный ресурс]. — Режим доступа: https://flask.palletsprojects.com/ ({ACC})."),
    "grinberg": (3, "Grinberg M. Flask Web Development: Developing Web Applications with Python. 2nd ed. — Sebastopol : O'Reilly Media, 2018. — 312 p."),
    "jinja": (3, f"Jinja Documentation (3.1.x) [Электронный ресурс]. — Режим доступа: https://jinja.palletsprojects.com/ ({ACC})."),
    "psycopg": (3, f"Psycopg 2.9 documentation [Электронный ресурс]. — Режим доступа: https://www.psycopg.org/docs/ ({ACC})."),
    "python": (3, f"Python 3.11 Documentation [Электронный ресурс]. — Режим доступа: https://docs.python.org/3.11/ ({ACC})."),
    "pg_auth": (3, f"PostgreSQL 18 Documentation. Client Authentication [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/client-authentication.html ({ACC})."),
    "owasp": (3, f"OWASP Cheat Sheet Series. SQL Injection Prevention Cheat Sheet [Электронный ресурс]. — Режим доступа: https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html ({ACC})."),
    "playwright": (3, f"Playwright for Python. Documentation [Электронный ресурс]. — Режим доступа: https://playwright.dev/python/ ({ACC})."),
    "pg_dump": (3, f"PostgreSQL 18 Documentation. pg_dump [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/app-pgdump.html ({ACC})."),
    "pg_backup": (3, f"PostgreSQL 18 Documentation. Backup and Restore [Электронный ресурс]. — Режим доступа: https://www.postgresql.org/docs/18/backup.html ({ACC})."),
    "kleppmann": (3, "Kleppmann M. Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems. — Sebastopol : O'Reilly Media, 2017. — 616 p."),
}
GROUP_TITLES = {1: "К разделу 1. Аналитическая часть", 2: "К разделу 2. Проектная часть",
                3: "К разделу 3. Реализация интерфейса и демонстрация работы"}

text = open(os.path.join(HERE, "kr_body.md"), encoding="utf-8").read()

# --- нумерация ссылок по главам --------------------------------------------------
order = {1: [], 2: [], 3: []}
chapter = 0
out_lines = []
for line in text.split("\n"):
    if re.match(r"^# (?!.*\{-\})", line):
        chapter += 1
    def sub(m):
        key = m.group(1)
        grp, _ = SOURCES[key]
        if grp != chapter:
            raise SystemExit(f"источник {key} группы {grp} упомянут в главе {chapter}")
        if key not in order[grp]:
            order[grp].append(key)
        return f"[{grp}.{order[grp].index(key) + 1}]"
    line = re.sub(r"\{src:(\w+)\}", sub, line)
    # ссылки оставляются раздельными: check.py нормоконтроля распознаёт только [N.M]
    pass
    out_lines.append(line)
text = "\n".join(out_lines)
unused = [k for k, (g, _) in SOURCES.items() if k not in order[g]]
if unused:
    raise SystemExit(f"не процитированы: {unused}")

src_md = []
for g in (1, 2, 3):
    src_md.append(f"## {GROUP_TITLES[g]} {{-}}\n")
    src_md += [f"{i + 1}. {SOURCES[k][1]}" for i, k in enumerate(order[g])]
    src_md.append("")
text = text.replace("%%SOURCES%%", "\n".join(src_md).strip())

# --- приложение Б: атрибуты и ключи сущностей ----------------------------------
er = open(os.path.join(ROOT, "diagrams", "er_model.py"), encoding="utf-8").read()
rows_b = []
for m in re.finditer(r'ent\("(\w+)", "([^"]+)", \d+, \d+, (\[.*?\])(?: \+ DL)?\)', er, re.S):
    title, attrs = m.group(2), eval(m.group(3))
    if "(" in title and m.group(0).endswith("+ DL)"):
        attrs = attrs + [("AK", "db_login")]
    pk = [a for k, a in attrs if "PK" in k]
    fk = [a for k, a in attrs if "FK" in k]
    ak = [a for k, a in attrs if "AK" in k]
    other = [a for k, a in attrs if not k]
    keys = [f"{n}: {', '.join(v)}" for n, v in (("PK", pk), ("FK", fk), ("AK", ak)) if v]
    rows_b.append((title, "; ".join(keys), ", ".join(other) or "—"))
app_b = ["Атрибуты сущностей приведены в @tbl:app_b: PK первичный, FK внешний, AK альтернативный ключ.", "",
         "| Сущность | Ключевые атрибуты | Неключевые атрибуты |", "|---|---|---|"]
app_b += [f"| {' | '.join(r)} |" for r in rows_b]
app_b += ["", ": Атрибуты и ключи сущностей {#tbl:app_b}", "",
          "Физические типы атрибутов приведены в приложении В."]
text = text.replace("%%APP_B%%", "\n".join(app_b))

# --- приложение В: словарь данных -------------------------------------------------
dict_rows = [l.split("|") for l in open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "dict.txt"), encoding="utf-8").read().strip().split("\n")]
app_v = ["Физический словарь данных получен из системного каталога PostgreSQL развёрнутой базы и приведён в @tbl:app_v.", "",
         "| Таблица | Столбец | Тип | NULL | Ключ |", "|---|---|---|---|---|"]
prev = None
for t, c, typ, null, key in dict_rows:
    app_v.append(f"| {t if t != prev else ''} | {c} | {typ} | {null} | {key} |")
    prev = t
app_v += ["", ": Физические столбцы таблиц {#tbl:app_v}", "",
          "Столбцы с типом IDENTITY заполняются СУБД автоматически; NULL «да» означает, что значение необязательно."]
text = text.replace("%%APP_V%%", "\n".join(app_v))

# --- приложение Г: процедуры -------------------------------------------------------
def listing(path, label):
    src = open(os.path.join(ROOT, path), encoding="utf-8").read()
    m = re.search(r"```sql \{#lst:" + label + r" caption=\"[^\"]*\"\}\n(.*?)```", src, re.S)
    return m.group(1).replace("%%pagebreak%%\n", "")
app_g = ["Процедура sp_confirm_protocol вызывается капитаном команды и выполняет следующие шаги:", "",
         "- определяет команду пользователя функцией fn_my_team_id и проверяет, что команда участвует в матче;",
         "- проверяет, что протокол находится в статусе «отправлен» и команда ещё не принимала по нему решения;",
         "- записывает решение команды в таблицу подтверждений; при оспаривании ограничение таблицы требует обоснования;",
         "- при оспаривании переводит протокол в статус «оспорен», а матч в статус «на рассмотрении»;",
         "- при подтверждении обеими командами утверждает протокол, переводит матч в статус «подтверждён» и пересчитывает турнирную таблицу и статистику.", "",
         "Процедура sp_resolve_dispute вызывается организатором турнира и выполняет следующие шаги:", "",
         "- проверяет, что пользователь является организатором турнира, протокол оспорен, а обоснование не пустое;",
         "- при решении в пользу результата утверждает протокол и пересчитывает таблицу, иначе возвращает протокол судье в статус черновика;",
         "- добавляет обоснование решения к записи журнала статусов.", "",
         "Код процедур приведён в @lst:app_confirm и @lst:app_resolve.", "",
         '```sql {#lst:app_confirm caption="Процедура sp_confirm_protocol"}', listing("report_pr8.md", "confirm").rstrip(), "```", "",
         '```sql {#lst:app_resolve caption="Процедура sp_resolve_dispute"}', listing("report_pr13.md", "resolve").rstrip(), "```", "",
         "Полный код всех функций, процедур и триггеров содержится в файлах sql/04_functions.sql, sql/05_procedures.sql и sql/06_triggers.sql проекта."]
text = text.replace("%%APP_G%%", "\n".join(app_g))

ann_path = os.path.join(HERE, "annotation.md")
ann = open(ann_path, encoding="utf-8").read().strip() if os.path.exists(ann_path) else "Аннотация будет сформирована после сборки."
text = text.replace("%%ANNOTATION%%", ann)

out = os.path.join(ROOT, "report_kr.md")
open(out, "w", encoding="utf-8").write(text)
print("written", out, {g: len(order[g]) for g in order})
