"""Выполнение тест-кейсов системы «ЛигаСпорт» (ПР № 11, 13).

Скрипт разворачивает базу из sql/deploy.sql, выполняет тест-кейсы TC-01…TC-35
и сохраняет фактические результаты в tests/results/<метка>.json. По этим
результатам tests/build_test_cases.py формирует docs/test_cases.xlsx.

Предусловия: PostgreSQL с проверкой паролей, учётная запись администратора
(по умолчанию postgres без пароля через переменные PGUSER/PGPASSWORD),
приложение запущено (python app/app.py) и подключено к той же базе.
Запуск: python tests/run_tests.py <метка_прогона>
Переменные: LIGASPORT_DB_HOST, LIGASPORT_DB_PORT, LIGASPORT_DB_NAME,
LIGASPORT_APP_URL, PSQL (путь к psql.exe).
"""
import datetime
import json
import os
import subprocess
import sys
import threading
import time
import traceback

import psycopg2
import requests
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HOST = os.environ.get("LIGASPORT_DB_HOST", "localhost")
PORT = int(os.environ.get("LIGASPORT_DB_PORT", "5432"))
DB = os.environ.get("LIGASPORT_DB_NAME", "ligasport")
APP = os.environ.get("LIGASPORT_APP_URL", "http://127.0.0.1:5000")
PSQL = os.environ.get("PSQL", r"C:\Program Files\PostgreSQL\18\bin\psql.exe")
ADMIN = os.environ.get("PGUSER", "postgres")
PW = os.environ.get("LIGASPORT_TEST_PASSWORD", "ligasport_test")
LABEL = sys.argv[1] if len(sys.argv) > 1 else "run"

results = {}


def tc(case_id):
    def deco(fn):
        fn.case_id = case_id
        return fn
    return deco


def conn(user=None):
    c = psycopg2.connect(host=HOST, port=PORT, dbname=DB, user=user or ADMIN,
                         password=None if user is None else PW,
                         options="-c TimeZone=Europe/Moscow")
    return c


def attempt(c, sql, params=None):
    """Выполняет команду в транзакции, которая затем откатывается.
    Возвращает ('ok', rowcount) или ('error', sqlstate, сообщение)."""
    try:
        with c.cursor() as cur:
            cur.execute(sql, params)
            res = ("ok", cur.rowcount)
    except psycopg2.Error as e:
        res = ("error", e.pgcode, e.diag.message_primary)
    c.rollback()
    return res


def scalar(c, sql, params=None):
    with c.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()[0]


def check(cond, actual):
    return ("Passed" if cond else "Failed"), actual


# ---------------------------------------------------------------------------
# Ограничения и целостность БД
# ---------------------------------------------------------------------------

@tc("TC-01")
def t01():
    c = conn()
    r = attempt(c, """INSERT INTO tournaments (organizer_id, name, sport, format, start_date, end_date)
                      VALUES (1, 'Проверка', 'футбол', 'knockout', '2027-05-10', '2027-04-10')""")
    return check(r[0] == "error" and "ck_tournaments_dates" in r[2],
                 f"Вставка отклонена: {r[2]}" if r[0] == "error" else "Вставка выполнена")


@tc("TC-02")
def t02():
    c = conn()
    r = attempt(c, "INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (13, 34, 24)")
    return check(r[0] == "error" and "uq_roster_shirt_number" in r[2],
                 f"Вставка отклонена: {r[2]}" if r[0] == "error" else "Вставка выполнена")


@tc("TC-03")
def t03():
    c = conn()
    r = attempt(c, "DELETE FROM tournaments WHERE tournament_id = 2")
    return check(r[0] == "error" and r[1] in ("23001", "23503"),
                 f"Удаление отклонено ({r[1]}): {r[2]}" if r[0] == "error" else "Турнир удалён")


@tc("TC-04")
def t04():
    c = conn()
    out = {}
    for n in (0, 1, 99, 100):
        try:
            with c.cursor() as cur:
                # номер 1 занят вратарём: освобождаем его в той же откатываемой транзакции
                cur.execute("UPDATE roster_entries SET shirt_number = 2 WHERE application_id = 13 AND shirt_number = 1")
                cur.execute("INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (13, 35, %s)", (n,))
            out[n] = "принят"
        except psycopg2.Error:
            out[n] = "отклонён"
        c.rollback()
    exp = {0: "отклонён", 1: "принят", 99: "принят", 100: "отклонён"}
    return check(out == exp, "; ".join(f"номер {k}: {v}" for k, v in out.items()))


@tc("TC-05")
def t05():
    c = conn()
    out = {}
    for n in (-1, 0, 150, 151):
        r = attempt(c, """INSERT INTO match_events (protocol_id, player_id, event_type, minute)
                          VALUES (14, 31, 'substitution', %s)""", (n,))
        out[n] = "принято" if r[0] == "ok" else "отклонено"
    exp = {-1: "отклонено", 0: "принято", 150: "принято", 151: "отклонено"}
    return check(out == exp, "; ".join(f"минута {k}: {v}" for k, v in out.items()))


@tc("TC-06")
def t06():
    cmd = [PSQL, "-h", HOST, "-p", str(PORT), "-U", ADMIN, "-d", DB, "-q", "-v", "ON_ERROR_STOP=1",
           "-f", "deploy.sql"]
    r = subprocess.run(cmd, cwd=os.path.join(ROOT, "sql"), capture_output=True, text=True, encoding="utf-8")
    c = conn()
    counts = scalar(c, """SELECT format('%s таблиц, %s строк данных, %s триггеров, %s политик',
        (SELECT count(*) FROM pg_tables WHERE schemaname = 'public'),
        (SELECT sum(n) FROM (SELECT count(*) n FROM matches UNION ALL SELECT count(*) FROM players
                             UNION ALL SELECT count(*) FROM match_events) x),
        (SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal),
        (SELECT count(*) FROM pg_policy))""")
    return check(r.returncode == 0, f"Повторное развёртывание deploy.sql: код {r.returncode}; {counts}")


# ---------------------------------------------------------------------------
# Функции и процедуры
# ---------------------------------------------------------------------------

@tc("TC-07")
def t07():
    c = conn()
    with c.cursor() as cur:
        cur.execute("SELECT team, points FROM fn_tournament_table(2) ORDER BY place, team")
        got = cur.fetchall()
    exp = [("Северный ветер", 4), ("Торпедо-Любитель", 4), ("Звезда", 3), ("Метеор", 1), ("Атлант", 1)]
    return check(got == exp, "; ".join(f"{t} {p}" for t, p in got))


@tc("TC-08")
def t08():
    c = conn("cap_novikov")
    try:
        with c.cursor() as cur:
            cur.execute("CALL sp_submit_application(3, %s, %s, NULL)", ([8, 9, 10, 11, 12], [1, 4, 5, 8, 10]))
            aid = cur.fetchone()[0]
            cur.execute("SELECT status, (SELECT count(*) FROM roster_entries WHERE application_id = %s) FROM applications WHERE application_id = %s", (aid, aid))
            st, n = cur.fetchone()
        res = check(st == "submitted" and n == 5, f"Создана заявка {aid}: статус {st}, игроков {n}")
    finally:
        c.rollback()
    return res


@tc("TC-09")
def t09():
    c = conn("cap_romanov")
    r = attempt(c, "CALL sp_submit_application(2, %s, %s, NULL)", ([15, 16, 17, 18, 19], [1, 2, 3, 4, 5]))
    return check(r[0] == "error" and "закрыт" in r[2], f"Отказ: {r[2]}" if r[0] == "error" else "Заявка создана")


@tc("TC-10")
def t10():
    c = conn("cap_gusev")
    try:
        with c.cursor() as cur:
            cur.execute("CALL sp_confirm_protocol(13, 'confirmed', NULL)")
            cur.execute("SELECT p.status, m.status FROM protocols p JOIN matches m USING (match_id) WHERE protocol_id = 13")
            ps, ms = cur.fetchone()
            cur.execute("SELECT points FROM fn_tournament_table(2) WHERE team = 'Торпедо-Любитель'")
            pts = cur.fetchone()[0]
        res = check(ps == "approved" and ms == "confirmed" and pts == 7,
                    f"Протокол {ps}, матч {ms}, очки «Торпедо-Любителя» {pts}")
    finally:
        c.rollback()
    return res


@tc("TC-11")
def t11():
    c = conn()
    with c.cursor() as cur:
        cur.execute("UPDATE protocols SET home_score = 2 WHERE protocol_id = 14")
    c.commit()
    r = attempt(conn("ref_orlov"), "CALL sp_send_protocol(14)")
    with c.cursor() as cur:
        cur.execute("UPDATE protocols SET home_score = 1 WHERE protocol_id = 14")
        cur.execute("SELECT status FROM protocols WHERE protocol_id = 14")
        st = cur.fetchone()[0]
    c.commit()
    return check(r[0] == "error" and "не совпадает" in r[2] and st == "draft",
                 (f"Отказ: {r[2]}" if r[0] == "error" else "Протокол отправлен") + f"; статус протокола {st}")


# ---------------------------------------------------------------------------
# Триггеры
# ---------------------------------------------------------------------------

@tc("TC-12")
def t12():
    c = conn("org_ivanov")
    try:
        with c.cursor() as cur:
            cur.execute("CALL sp_reschedule_match(16, '2026-12-12 13:00+03', 'Покрытие отремонтировано', FALSE)")
            cur.execute("""SELECT old_status, new_status, changed_by, comment FROM status_history
                           WHERE entity_type = 'match' AND entity_id = 16 ORDER BY history_id DESC LIMIT 1""")
            row = cur.fetchone()
        res = check(row is not None and row[0] == "postponed" and row[1] == "scheduled" and row[2] == "org_ivanov"
                    and "12.12.2026 13:00" in row[3],
                    f"Запись журнала: {row[0]} -> {row[1]}, {row[2]}, «{row[3]}»" if row else "Записи нет")
    finally:
        c.rollback()
    return res


@tc("TC-13")
def t13():
    c = conn()
    r = attempt(c, "UPDATE matches SET status = 'scheduled' WHERE match_id = 7")
    return check(r[0] == "error" and "Недопустимый переход" in r[2], f"Отказ: {r[2]}" if r[0] == "error" else "Статус изменён")


@tc("TC-14")
def t14():
    c = conn()
    r = attempt(c, "INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (12, 1, 77)")
    return check(r[0] == "error" and "уже заявлен" in r[2], f"Отказ: {r[2]}" if r[0] == "error" else "Игрок добавлен")


@tc("TC-15")
def t15():
    c = conn("org_ivanov")
    r = attempt(c, """INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id, scheduled_at, venue, round_no)
                      VALUES (2, 5, 2, 2, '2026-12-14 11:00+03', 'Поле', 6)""")
    ok = r[0] == "error" and ("сама с собой" in r[2] or "ck_matches_teams_differ" in r[2])
    return check(ok, f"Отказ: {r[2]}" if r[0] == "error" else "Матч создан")


@tc("TC-16")
def t16():
    c = conn("org_ivanov")
    r = attempt(c, "UPDATE tournaments SET end_date = '2026-11-01' WHERE tournament_id = 2")
    return check(r[0] == "error", f"Отказ: {r[2]}" if r[0] == "error"
                 else "Сроки изменены: матчи 28.11–05.12.2026 оказались вне сроков турнира")


# ---------------------------------------------------------------------------
# Роли и права
# ---------------------------------------------------------------------------

@tc("TC-17")
def t17():
    r = attempt(conn("cap_gusev"), "CALL sp_reschedule_match(15, NULL, 'Попытка капитана', TRUE)")
    return check(r[0] == "error" and r[1] == "42501", f"Отказ ({r[1]}): {r[2]}" if r[0] == "error" else "Матч отменён")


@tc("TC-18")
def t18():
    r = attempt(conn("ref_sidorov"), "UPDATE protocols SET home_score = 5 WHERE protocol_id = 14")
    own = attempt(conn("ref_orlov"), "UPDATE protocols SET home_score = 1 WHERE protocol_id = 14")
    return check(r == ("ok", 0) and own == ("ok", 1),
                 f"Чужой судья: изменено строк {r[1] if r[0] == 'ok' else r}; судья матча: изменено строк {own[1] if own[0] == 'ok' else own}")


@tc("TC-19")
def t19():
    r = attempt(conn("org_ivanov"), "UPDATE applications SET status = 'approved' WHERE application_id = 12")
    own = attempt(conn("org_belova"), "UPDATE applications SET status = 'approved' WHERE application_id = 12")
    return check(r == ("ok", 0) and own == ("ok", 1),
                 f"Чужой организатор: изменено строк {r[1] if r[0] == 'ok' else r}; организатор турнира: {own[1] if own[0] == 'ok' else own}")


@tc("TC-20")
def t20():
    c = conn()
    c.autocommit = True
    with c.cursor() as cur:
        cur.execute("DROP ROLE IF EXISTS tc_outsider")
        cur.execute("CREATE ROLE tc_outsider LOGIN PASSWORD %s", (PW,))
    try:
        psycopg2.connect(host=HOST, port=PORT, dbname=DB, user="tc_outsider", password=PW).close()
        res = check(False, "Подключение выполнено")
    except psycopg2.OperationalError as e:
        line = next((l for l in str(e).splitlines() if "FATAL" in l), str(e).strip())
        res = check("permission denied for database" in str(e), "Подключение отклонено: " + line.strip())
    with c.cursor() as cur:
        cur.execute("DROP ROLE tc_outsider")
    return res


@tc("TC-29")
def t29():
    """Рассмотрение спора организатором: обе ветви и отказ чужому организатору (ПР № 13, З-01)."""
    out = []
    c = conn("org_ivanov")
    try:
        with c.cursor() as cur:
            cur.execute("CALL sp_resolve_dispute(12, TRUE, 'Видеозапись подтверждает гол')")
            cur.execute("SELECT p.status, m.status FROM protocols p JOIN matches m USING (match_id) WHERE protocol_id = 12")
            ps, ms = cur.fetchone()
            cur.execute("SELECT points FROM fn_tournament_table(2) WHERE team = 'Звезда'")
            pts = cur.fetchone()[0]
            cur.execute("SELECT comment FROM status_history WHERE entity_type = 'protocol' AND entity_id = 12 ORDER BY history_id DESC LIMIT 1")
            note = cur.fetchone()[0]
        out.append(ps == "approved" and ms == "confirmed" and pts == 6 and "Видеозапись" in (note or ""))
        a1 = f"утверждение: протокол {ps}, матч {ms}, очки «Звезды» {pts}"
    finally:
        c.rollback()
    try:
        with c.cursor() as cur:
            cur.execute("CALL sp_resolve_dispute(12, FALSE, 'Гол засчитан после свистка')")
            cur.execute("SELECT p.status, m.status FROM protocols p JOIN matches m USING (match_id) WHERE protocol_id = 12")
            ps2, ms2 = cur.fetchone()
        out.append(ps2 == "draft" and ms2 == "under_review")
        a2 = f"возврат: протокол {ps2}, матч {ms2}"
    finally:
        c.rollback()
    r = attempt(conn("org_belova"), "CALL sp_resolve_dispute(12, TRUE, 'чужой турнир')")
    out.append(r[0] == "error" and r[1] == "42501")
    return check(all(out), f"{a1}; {a2}; чужой организатор: {'отказ' if r[0] == 'error' else 'выполнено'}")


@tc("TC-35")
def t35():
    """NFR-03: резервная копия pg_dump и восстановление pg_restore в новую базу."""
    import tempfile
    bindir = os.path.dirname(PSQL)
    dump = os.path.join(tempfile.gettempdir(), "ligasport_tc35.dump")
    base = ["-h", HOST, "-p", str(PORT), "-U", ADMIN]
    t0 = time.perf_counter()
    r1 = subprocess.run([os.path.join(bindir, "pg_dump"), *base, "-Fc", "-f", dump, DB], capture_output=True, text=True)
    t_dump = time.perf_counter() - t0
    subprocess.run([PSQL, *base, "-d", "postgres", "-q", "-c", "DROP DATABASE IF EXISTS ligasport_restore",
                    "-c", "CREATE DATABASE ligasport_restore"], capture_output=True, text=True)
    t0 = time.perf_counter()
    r2 = subprocess.run([os.path.join(bindir, "pg_restore"), *base, "-d", "ligasport_restore", dump],
                        capture_output=True, text=True)
    t_restore = time.perf_counter() - t0
    q = ("SELECT format('%s|%s|%s|%s|%s', (SELECT count(*) FROM matches), (SELECT count(*) FROM match_events), "
         "(SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal), (SELECT count(*) FROM pg_policy), "
         "(SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE nspname = 'public'))")
    src = scalar(conn(), q)
    c2 = psycopg2.connect(host=HOST, port=PORT, dbname="ligasport_restore", user=ADMIN)
    dst = scalar(c2, q)
    c2.close()
    subprocess.run([PSQL, *base, "-d", "postgres", "-q", "-c", "DROP DATABASE ligasport_restore"], capture_output=True)
    size = os.path.getsize(dump) // 1024
    os.remove(dump)
    return check(r1.returncode == 0 and r2.returncode == 0 and src == dst,
                 f"Копия {size} КБ создана за {t_dump:.1f} с, восстановлена за {t_restore:.1f} с; "
                 f"матчи|события|триггеры|политики|функции: исходная {src}, восстановленная {dst}")


# ---------------------------------------------------------------------------
# GUI и сквозные сценарии (Playwright)
# ---------------------------------------------------------------------------

def gui_login(page, user, password=PW):
    page.goto(APP + "/logout")
    page.fill("#login", user)
    page.fill("#password", password)
    page.click("button[type=submit]")


def flash(page, kind):
    return " | ".join(page.locator(f".flash.{kind}").all_inner_texts())


def gui_cases(page):
    out = {}
    # TC-21 неверный пароль
    gui_login(page, "org_ivanov", "wrong")
    e = flash(page, "error")
    out["TC-21"] = check("Неверный логин или пароль" in e and page.url.endswith("/login"), f"Остался на странице входа, сообщение «{e}»")
    # TC-22 поиск и фильтр
    gui_login(page, "org_ivanov")
    page.goto(APP + "/tournaments?q=кубок&status=in_progress")
    names = page.locator("table tr td:first-child a").all_inner_texts()
    out["TC-22"] = check(names == ["Осенний кубок 2026"], "Найдено: " + ", ".join(names))
    # TC-23 создание и редактирование турнира
    page.goto(APP + "/tournaments/new")
    page.fill("#name", "Тестовый кубок ТК-23")
    page.fill("#sport", "футбол")
    page.fill("#start_date", "2027-06-01")
    page.fill("#end_date", "2027-06-20")
    page.click("text=Сохранить")
    ok1 = flash(page, "ok")
    page.click("text=Редактировать")
    page.select_option("#status", "registration")
    page.click("text=Сохранить")
    ok2 = flash(page, "ok")
    badge = page.locator("h1 .badge").inner_text()
    out["TC-23"] = check("создан" in ok1 and "сохранены" in ok2 and badge == "приём заявок",
                         f"«{ok1}»; «{ok2}»; статус на странице: {badge}")
    # TC-25 граничное значение длины названия: ограничение поля и перевод ошибки СУБД
    page.goto(APP + "/tournaments/new")
    page.fill("#name", "Т" * 160)
    typed = len(page.input_value("#name"))
    sess = requests.Session()
    sess.post(APP + "/login", data={"login": "org_ivanov", "password": PW})
    html = sess.post(APP + "/tournaments/new", data={"name": "Т" * 160, "sport": "футбол", "format": "knockout",
                                                     "start_date": "2027-06-01", "end_date": "2027-06-20",
                                                     "status": "draft"}).text
    import re as _re
    e = " | ".join(_re.findall(r'class="flash error">([^<]*)', html))
    ru = "не более 150 символов" in e and "Value too long" not in e
    out["TC-25"] = check(typed == 150 and ru,
                         f"Поле формы приняло {typed} символов из 160; запрос в обход формы: «{e or 'нет сообщения'}»")
    # TC-24 удаление игрока из состава с подтверждением
    gui_login(page, "cap_medvedev")
    page.goto(APP + "/applications/13")
    before = page.locator("table tr").count()
    page.locator("tr", has_text="Баранов").get_by_role("link", name="Исключить").click()
    confirm_shown = page.locator("h1").inner_text()
    page.click("button:has-text('Исключить')")
    after = page.locator("table tr").count()
    out["TC-24"] = check(confirm_shown == "Исключение игрока из состава" and after == before - 1 and "исключён" in flash(page, "ok"),
                         f"Страница подтверждения: «{confirm_shown}»; строк в составе было {before - 1}, стало {after - 1}")
    # TC-26 ошибка процедуры показывается пользователю, приложение продолжает работу
    gui_login(page, "ref_orlov")
    page.goto(APP + "/matches/14")
    page.fill("input[name=home_score]", "3")
    page.click("text=Сохранить счёт")
    page.click("text=Отправить протокол командам")
    e = flash(page, "error")
    still = page.locator("text=Отправить протокол командам").count() == 1
    page.fill("input[name=home_score]", "1")
    page.click("text=Сохранить счёт")
    out["TC-26"] = check("не совпадает" in e and still, f"Сообщение «{e}»; форма протокола доступна: {'да' if still else 'нет'}")
    # TC-30 назначение судьи на матч (FR-05)
    gui_login(page, "org_ivanov")
    page.goto(APP + "/matches/15")
    page.select_option("#referee_id", label="Семёнова Дарья Николаевна")
    page.click("text=Назначить")
    ok = flash(page, "ok")
    sub = page.locator("p.sub").inner_text()
    out["TC-30"] = check("Судья матча изменён" in ok and "Семёнова" in sub, f"«{ok}»; в карточке матча: {sub}")
    # TC-31 перечень матчей судьи без утверждённого протокола (FR-10)
    gui_login(page, "ref_sidorov")
    page.goto(APP + "/")
    page.click("text=Только без утверждённого протокола")
    rows = page.locator("table tr td:nth-child(2) a").all_inner_texts()
    out["TC-31"] = check(rows == ["Северный ветер – Звезда"], "Матчи в перечне: " + (", ".join(rows) or "нет"))
    # TC-32 итоговый отчёт по турниру (FR-12)
    page.goto(APP + "/tournaments/1?tab=summary")
    kv = page.locator(".kv").inner_text()
    out["TC-32"] = check("Северный ветер (9 очк.)" in kv and "16" in kv and "Захаров" in kv,
                         " ".join(kv.split())[:200])
    # TC-27 сквозной: протокол судьи -> подтверждение капитанами -> таблица -> журнал
    gui_login(page, "ref_orlov")
    page.goto(APP + "/matches/14")
    page.click("text=Отправить протокол командам")
    s1 = flash(page, "ok")
    gui_login(page, "cap_romanov")
    page.goto(APP + "/matches/14")
    page.click("text=Подтвердить протокол")
    gui_login(page, "cap_medvedev")
    page.goto(APP + "/matches/14")
    page.click("text=Подтвердить протокол")
    s2 = flash(page, "ok")
    page.goto(APP + "/tournaments/2?tab=table")
    star = page.locator("tr", has_text="Звезда").locator("td").nth(8).inner_text()
    gui_login(page, "org_ivanov")
    page.goto(APP + "/history?kind=protocol")
    hist = page.locator("tr", has_text="Протокол 14").count()
    out["TC-27"] = check("отправлен" in s1 and "подтверждён" in s2 and star == "6" and hist >= 2,
                         f"«{s1}»; «{s2}»; очки «Звезды» {star}; записей журнала по протоколу 14: {hist}")
    # TC-28 сквозной: заявка капитана -> одобрение организатором -> команда в таблице
    gui_login(page, "cap_novikov")
    page.goto(APP + "/tournaments/3/apply")
    for pid, num in ((8, 1), (9, 4), (10, 5), (11, 8), (12, 10)):
        page.check(f"input[name=p{pid}]")
        page.fill(f"input[name=n{pid}]", str(num))
    page.click("text=Подать заявку >> nth=-1")
    s1 = flash(page, "ok")
    gui_login(page, "org_belova")
    page.goto(APP + "/tournaments/3?tab=apps")
    page.locator("tr", has_text="Торпедо-Любитель").get_by_role("button", name="Одобрить").click()
    s2 = flash(page, "ok")
    page.goto(APP + "/tournaments/3?tab=table")
    in_table = page.locator("tr", has_text="Торпедо-Любитель").count()
    out["TC-28"] = check("подана" in s1 and "одобрена" in s2 and in_table == 1,
                         f"«{s1}»; «{s2}»; команда в турнирной таблице: {'да' if in_table else 'нет'}")
    return out


def nfr01():
    """TC-33: время отклика основных страниц при 50 одновременных пользователях (NFR-01)."""
    pages = ["/", "/tournaments", "/tournaments/2", "/tournaments/2?tab=table", "/matches/14", "/history"]
    sess = requests.Session()
    sess.post(APP + "/login", data={"login": "org_ivanov", "password": PW})
    single = []
    for path in pages:
        t0 = time.perf_counter()
        r = sess.get(APP + path)
        single.append(time.perf_counter() - t0)
        assert r.status_code == 200
    times, errors = [], []
    lock = threading.Lock()

    def user(k):
        s = requests.Session()
        s.cookies.update(sess.cookies)
        for path in pages:
            t0 = time.perf_counter()
            try:
                code = s.get(APP + path, timeout=30).status_code
            except Exception as e:  # noqa: BLE001
                code = str(e)
            dt = time.perf_counter() - t0
            with lock:
                times.append(dt)
                if code != 200:
                    errors.append(code)
    threads = [threading.Thread(target=user, args=(k,)) for k in range(50)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    total = time.perf_counter() - t0
    times.sort()
    p95 = times[int(len(times) * 0.95) - 1]
    return check(not errors and p95 <= 2.0,
                 f"Один пользователь: до {max(single):.2f} с; 50 одновременных пользователей, {len(times)} запросов "
                 f"за {total:.1f} с: медиана {times[len(times) // 2]:.2f} с, 95-й процентиль {p95:.2f} с, "
                 f"максимум {times[-1]:.2f} с, ошибок {len(errors)}")


def nfr04(p):
    """TC-34: работа интерфейса в браузерах Chrome и Edge (NFR-04)."""
    out = []
    for channel, name in (("chrome", "Chrome"), ("msedge", "Edge")):
        try:
            b = p.chromium.launch(channel=channel)
            pg = b.new_page(viewport={"width": 1280, "height": 800})
            gui_login(pg, "cap_gusev")
            pg.goto(APP + "/tournaments/2?tab=table")
            rows = pg.locator("table tr").count() - 1
            ver = b.version
            b.close()
            out.append((name, ver, rows == 5))
        except Exception as e:  # noqa: BLE001
            out.append((name, str(e).splitlines()[0], False))
    return check(all(o[2] for o in out),
                 "; ".join(f"{n} {v}: вход и турнирная таблица {'отображаются' if ok else 'не отображаются'}"
                           for n, v, ok in out) + "; Firefox не установлен, не проверялся")


def main():
    started = datetime.datetime.now().isoformat(timespec="seconds")
    db_tests = [t06, t01, t02, t03, t04, t05, t07, t08, t09, t10, t11, t12, t13, t14, t15, t16,
                t17, t18, t19, t20, t29, t35]
    for fn in db_tests:
        try:
            results[fn.case_id] = fn()
        except Exception as e:  # тест не должен прерывать прогон
            results[fn.case_id] = ("Failed", f"Исключение при выполнении: {e}")
            traceback.print_exc()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get("LIGASPORT_BROWSER", "chrome"))
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            results["TC-33"] = nfr01()
        except Exception as e:
            traceback.print_exc()
            results["TC-33"] = ("Failed", f"Исключение: {e}")
        try:
            results.update(gui_cases(page))
        except Exception as e:
            traceback.print_exc()
            results.setdefault("GUI", ("Failed", f"Исключение: {e}"))
        browser.close()
        try:
            results["TC-34"] = nfr04(p)
        except Exception as e:
            traceback.print_exc()
            results["TC-34"] = ("Failed", f"Исключение: {e}")
    os.makedirs(os.path.join(ROOT, "tests", "results"), exist_ok=True)
    path = os.path.join(ROOT, "tests", "results", LABEL + ".json")
    json.dump({"label": LABEL, "started": started, "results": results}, open(path, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    for k in sorted(results):
        print(k, results[k][0], "-", results[k][1])
    print("Passed:", sum(1 for v in results.values() if v[0] == "Passed"), "of", len(results))


if __name__ == "__main__":
    main()
