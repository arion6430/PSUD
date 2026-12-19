"""Слой работы с базой данных.

Каждый HTTP-запрос открывает отдельное соединение с PostgreSQL под учётной
записью вошедшего пользователя, поэтому права ролей и политики построчного
доступа (ПР № 9) применяются СУБД к каждой операции интерфейса.
Соединение закрывается в конце запроса (teardown).
"""
import re

import psycopg2
import psycopg2.extras
from flask import g

import config


class DbError(Exception):
    """Ошибка БД, переведённая в сообщение для пользователя."""

    def __init__(self, message, sqlstate=None):
        super().__init__(message)
        self.message = message
        self.sqlstate = sqlstate


def connect(login, password):
    return psycopg2.connect(
        host=config.DB_HOST, port=config.DB_PORT, dbname=config.DB_NAME,
        user=login, password=password, connect_timeout=5,
        options=f"-c TimeZone={config.TIMEZONE}",
        application_name="ligasport-gui",
    )


def open_for(user):
    """Соединение текущего запроса (создаётся при первом обращении)."""
    if "db" not in g:
        try:
            g.db = connect(user["login"], user["password"])
        except psycopg2.Error as e:
            raise DbError(explain(e), getattr(e, "pgcode", None))
    return g.db


def close(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(conn, sql, params=None):
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def one(conn, sql, params=None):
    rows = query(conn, sql, params)
    return rows[0] if rows else None


def execute(conn, sql, params=None):
    """Выполняет изменяющую команду в отдельной транзакции.

    Возвращает число затронутых строк и результат RETURNING (если есть).
    При ошибке транзакция откатывается и возбуждается DbError с понятным
    пользователю текстом.
    """
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            rows = cur.fetchall() if cur.description else []
            count = cur.rowcount
        conn.commit()
        return count, rows
    except psycopg2.Error as e:
        conn.rollback()
        raise DbError(explain(e), e.pgcode)


# ---------------------------------------------------------------------------
# Перевод ошибок СУБД в сообщения для пользователя
# ---------------------------------------------------------------------------

CONSTRAINT_MESSAGES = {
    "ck_tournaments_dates": "дата окончания турнира не может быть раньше даты начала",
    "uq_tournaments_name_start": "турнир с таким названием и датой начала уже существует",
    "ck_tournaments_format": "недопустимый формат турнира",
    "uq_roster_shirt_number": "этот игровой номер уже занят другим игроком заявки",
    "ck_roster_shirt_number": "игровой номер должен быть от 1 до 99",
    "pk_roster_entries": "игрок уже включён в состав этой заявки",
    "ck_matches_teams_differ": "команда не может играть сама с собой",
    "uq_matches_home_time": "команда хозяев уже играет в это время",
    "uq_matches_away_time": "команда гостей уже играет в это время",
    "ck_matches_round": "номер тура должен быть больше нуля",
    "ck_protocols_scores": "счёт не может быть отрицательным",
    "uq_protocols_match": "протокол этого матча уже создан",
    "ck_events_minute": "минута события должна быть от 0 до 150",
    "ck_confirmations_dispute_comment": "при оспаривании протокола необходимо указать обоснование",
    "uq_confirmations_protocol_team": "команда уже приняла решение по этому протоколу",
}

TABLE_NAMES = {
    "tournaments": "турниры", "matches": "матчи", "applications": "заявки",
    "roster_entries": "составы заявок", "protocols": "протоколы",
    "match_events": "события матчей", "protocol_confirmations": "подтверждения протоколов",
    "standings": "турнирная таблица", "player_stats": "статистика игроков",
    "status_history": "журнал статусов", "players": "игроки",
    "organizers": "организаторы", "referees": "судьи", "teams": "команды",
}


def explain(e):
    """Возвращает текст ошибки для пользователя по исключению psycopg2."""
    code = getattr(e, "pgcode", None)
    diag = getattr(e, "diag", None)
    msg = (diag.message_primary if diag and diag.message_primary else str(e)).strip()
    constraint = diag.constraint_name if diag else None

    if isinstance(e, psycopg2.OperationalError) and code is None:
        if "password authentication failed" in msg or "authentication failed" in msg:
            return "Неверный логин или пароль."
        if "permission denied for database" in msg:
            return "У учётной записи нет права подключения к базе «ЛигаСпорт»."
        return "Нет соединения с сервером базы данных. Проверьте, что PostgreSQL запущен."
    if code == "28P01":
        return "Неверный логин или пароль."
    if code == "42501":
        if "row-level security" in msg:
            return ("Операция отклонена СУБД: запись относится к другому участнику "
                    "(политика построчного доступа).")
        m = re.search(r"permission denied for (table|procedure|function|database) (\w+)", msg)
        if m:
            kind, name = m.groups()
            if kind == "table":
                return f"Операция отклонена СУБД: у вашей роли нет права на это действие с таблицей «{TABLE_NAMES.get(name, name)}»."
            if kind in ("procedure", "function"):
                return f"Операция отклонена СУБД: вашей роли запрещено выполнять {name}."
        return "Операция отклонена СУБД: " + msg[0].lower() + finish(msg)[1:]
    if constraint and constraint in CONSTRAINT_MESSAGES:
        return "Данные не сохранены: " + CONSTRAINT_MESSAGES[constraint] + "."
    if code == "23502":
        col = diag.column_name if diag else ""
        return f"Данные не сохранены: не заполнено обязательное поле «{col}»."
    if code == "23503":
        return "Данные не сохранены: связанная запись не найдена или запись используется в других данных."
    if code == "22001":
        m = re.search(r"varying\((\d+)\)", msg)
        limit = f" (не более {m.group(1)} символов)" if m else ""
        return f"Данные не сохранены: введённое значение слишком длинное{limit}."
    if code in ("22007", "22008", "22P02"):
        return "Данные не сохранены: значение указано в неверном формате."
    # Сообщения триггеров и процедур уже сформулированы на русском языке;
    # приводятся к единому виду: с заглавной буквы и с точкой в конце.
    return finish(msg) if msg else "Ошибка базы данных."


def finish(text):
    text = text[0].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."
