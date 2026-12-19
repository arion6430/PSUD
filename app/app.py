"""Веб-интерфейс информационной системы «ЛигаСпорт» (ПР № 10).

Запуск: python app.py  (параметры подключения см. config.py и README.md).
Все операции выполняются в базе от имени вошедшего пользователя: интерфейс
скрывает недоступные роли действия, а окончательную проверку прав
выполняет СУБД (роли, привилегии, RLS, процедуры и триггеры ПР № 8–9).
"""
import secrets
from datetime import date
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)

import config
import db
from db import DbError

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.teardown_appcontext(db.close)

# Сеансы хранятся на сервере: в cookie браузера только случайный токен,
# пароль пользователя СУБД в браузер не передаётся.
SESSIONS = {}

ROLE_TITLES = {"organizer": "Организатор турнира", "referee": "Судья", "captain": "Капитан команды"}

STATUS = {
    "tournament": {"draft": "черновик", "registration": "приём заявок", "in_progress": "идёт",
                   "finished": "завершён", "cancelled": "отменён"},
    "application": {"draft": "черновик", "submitted": "на рассмотрении", "approved": "одобрена",
                    "rejected": "отклонена"},
    "match": {"scheduled": "запланирован", "played": "сыгран", "confirmed": "утверждён",
              "postponed": "отложен", "cancelled": "отменён", "under_review": "на рассмотрении"},
    "protocol": {"draft": "заполняется", "sent": "ожидает подтверждения", "disputed": "оспорен",
                 "approved": "утверждён", "annulled": "аннулирован"},
}
FORMATS = {"round_robin": "круговой", "knockout": "на выбывание", "mixed": "смешанный"}
EVENTS = {"goal": "гол", "own_goal": "автогол", "assist": "передача", "yellow_card": "жёлтая карточка",
          "red_card": "красная карточка", "substitution": "замена"}


@app.context_processor
def inject():
    return dict(user=g.get("user"), ROLE_TITLES=ROLE_TITLES, STATUS=STATUS,
                FORMATS=FORMATS, EVENTS=EVENTS)


@app.template_filter("dt")
def fmt_dt(v):
    return v.strftime("%d.%m.%Y %H:%M") if v else ""


@app.template_filter("d")
def fmt_d(v):
    return v.strftime("%d.%m.%Y") if v else ""


# ---------------------------------------------------------------------------
# Пользовательский контекст
# ---------------------------------------------------------------------------

def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        token = session.get("token")
        user = SESSIONS.get(token) if token else None
        if not user:
            return redirect(url_for("login", next=request.path))
        g.user = user
        try:
            g.conn = db.open_for(user)
        except DbError as e:
            SESSIONS.pop(token, None)
            session.clear()
            flash(e.message, "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def load_identity(conn, login):
    """Определяет роль и участника по учётной записи СУБД."""
    row = db.one(conn, """
        SELECT pg_has_role('league_organizer', 'member') AS is_org,
               pg_has_role('league_referee', 'member')   AS is_ref,
               pg_has_role('league_captain', 'member')   AS is_cap,
               fn_my_organizer_id() AS organizer_id,
               fn_my_referee_id()   AS referee_id,
               fn_my_team_id()      AS team_id""")
    user = {"login": login, "organizer_id": row["organizer_id"],
            "referee_id": row["referee_id"], "team_id": row["team_id"]}
    if row["is_org"]:
        user["role"] = "organizer"
        r = db.one(conn, "SELECT full_name FROM organizers WHERE organizer_id = %s", (row["organizer_id"],))
    elif row["is_ref"]:
        user["role"] = "referee"
        r = db.one(conn, "SELECT full_name FROM referees WHERE referee_id = %s", (row["referee_id"],))
    elif row["is_cap"]:
        user["role"] = "captain"
        r = db.one(conn, """SELECT p.full_name, t.name AS team FROM teams t
                            JOIN players p ON p.player_id = t.captain_player_id
                            WHERE t.team_id = %s""", (row["team_id"],))
        if r:
            user["team"] = r["team"]
    else:
        return None
    user["name"] = r["full_name"] if r else login
    return user


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        login_ = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        if not login_ or not password:
            flash("Введите логин и пароль.", "error")
            return render_template("login.html", login=login_)
        try:
            conn = db.connect(login_, password)
        except Exception as e:  # psycopg2.OperationalError
            flash(db.explain(e), "error")
            return render_template("login.html", login=login_)
        try:
            user = load_identity(conn, login_)
        finally:
            conn.close()
        if not user:
            flash("Учётная запись не связана ни с одной ролью системы «ЛигаСпорт».", "error")
            return render_template("login.html", login=login_)
        user["password"] = password
        token = secrets.token_urlsafe(32)
        SESSIONS[token] = user
        session.clear()
        session["token"] = token
        return redirect(request.args.get("next") or url_for("index"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    SESSIONS.pop(session.get("token"), None)
    session.clear()
    flash("Вы вышли из системы.", "ok")
    return redirect(url_for("login"))


def run_action(sql, params, ok_message, zero_message=None):
    """Выполняет изменение и сообщает результат. Возвращает True при успехе."""
    try:
        count, rows = db.execute(g.conn, sql, params)
    except DbError as e:
        flash(e.message, "error")
        return False
    if count == 0 and zero_message:
        flash(zero_message, "error")
        return False
    flash(ok_message, "ok")
    return rows or True


def back(default):
    return redirect(request.form.get("back") or default)


# ---------------------------------------------------------------------------
# Главная страница
# ---------------------------------------------------------------------------

@app.route("/")
@login_required
def index():
    u, c = g.user, g.conn
    data = {}
    if u["role"] == "organizer":
        data["tournaments"] = db.query(c, """
            SELECT t.tournament_id, t.name, t.status, t.start_date, t.end_date,
                   COUNT(a.application_id) FILTER (WHERE a.status = 'submitted') AS pending
            FROM tournaments t LEFT JOIN applications a ON a.tournament_id = t.tournament_id
            WHERE t.organizer_id = %s
            GROUP BY t.tournament_id ORDER BY t.start_date DESC""", (u["organizer_id"],))
        data["open_protocols"] = db.query(c, """
            SELECT match_id, scheduled_at, home, away, tournament, protocol_status AS pstatus
            FROM v_open_protocols WHERE organizer_id = %s
            ORDER BY scheduled_at""", (u["organizer_id"],))
        data["referees"] = db.query(c, """
            SELECT r.full_name, r.qualification, COUNT(m.match_id) AS total,
                   COUNT(m.match_id) FILTER (WHERE m.status IN ('scheduled', 'postponed')) AS upcoming
            FROM referees r LEFT JOIN matches m ON m.referee_id = r.referee_id
            GROUP BY r.referee_id ORDER BY total DESC, r.full_name""")
    elif u["role"] == "referee":
        # FR-10: фильтр «без утверждённого протокола» (матч уже начался, протокол не утверждён)
        data["only_open"] = request.args.get("open") == "1"
        view = "v_open_protocols" if data["only_open"] else "v_match_calendar"
        data["matches"] = db.query(c, f"""
            SELECT match_id, scheduled_at, status, venue, tournament, home, away,
                   protocol_status AS pstatus
            FROM {view} WHERE referee_id = %s
            ORDER BY scheduled_at DESC""", (u["referee_id"],))
    else:
        data["awaiting"] = db.query(c, """
            SELECT p.protocol_id, m.match_id, m.scheduled_at, h.name AS home, a.name AS away,
                   p.home_score, p.away_score, p.status
            FROM protocols p JOIN matches m ON m.match_id = p.match_id
            JOIN teams h ON h.team_id = m.home_team_id JOIN teams a ON a.team_id = m.away_team_id
            WHERE p.status = 'sent' AND %(t)s IN (m.home_team_id, m.away_team_id)
              AND NOT EXISTS (SELECT 1 FROM protocol_confirmations c
                              WHERE c.protocol_id = p.protocol_id AND c.team_id = %(t)s)
            ORDER BY m.scheduled_at""", {"t": u["team_id"]})
        data["applications"] = my_applications(c, u["team_id"])
        data["open"] = db.query(c, """
            SELECT tournament_id, name, sport, start_date FROM tournaments
            WHERE registration_open AND status = 'registration' ORDER BY start_date""")
    return render_template("index.html", **data)


def my_applications(c, team_id):
    return db.query(c, """
        SELECT a.application_id, a.status, a.submitted_at, t.tournament_id, t.name AS tournament,
               (SELECT COUNT(*) FROM roster_entries r WHERE r.application_id = a.application_id) AS players
        FROM applications a JOIN tournaments t ON t.tournament_id = a.tournament_id
        WHERE a.team_id = %s ORDER BY t.start_date DESC""", (team_id,))


# ---------------------------------------------------------------------------
# Турниры: просмотр, поиск, создание, редактирование
# ---------------------------------------------------------------------------

@app.route("/tournaments")
@login_required
def tournaments():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    sport = request.args.get("sport", "")
    rows = db.query(g.conn, """
        SELECT t.tournament_id, t.name, t.sport, t.format, t.start_date, t.end_date, t.status,
               t.registration_open, o.full_name AS organizer, t.organizer_id,
               COUNT(a.application_id) FILTER (WHERE a.status = 'approved') AS teams
        FROM tournaments t JOIN organizers o ON o.organizer_id = t.organizer_id
        LEFT JOIN applications a ON a.tournament_id = t.tournament_id
        WHERE (%(q)s = '' OR t.name ILIKE '%%' || %(q)s || '%%')
          AND (%(status)s = '' OR t.status = %(status)s)
          AND (%(sport)s = '' OR t.sport = %(sport)s)
        GROUP BY t.tournament_id, o.full_name
        ORDER BY t.start_date DESC""", {"q": q, "status": status, "sport": sport})
    sports = [r["sport"] for r in db.query(g.conn, "SELECT DISTINCT sport FROM tournaments ORDER BY 1")]
    return render_template("tournaments.html", rows=rows, q=q, status=status, sport=sport, sports=sports)


def tournament_form_values():
    f = request.form
    return {"name": f.get("name", "").strip(), "sport": f.get("sport", "").strip(),
            "format": f.get("format", ""), "start_date": f.get("start_date") or None,
            "end_date": f.get("end_date") or None, "status": f.get("status", "draft"),
            "registration_open": f.get("registration_open") == "on"}


def validate_tournament(v):
    missing = [label for key, label in (("name", "название"), ("sport", "вид спорта"),
                                        ("start_date", "дата начала"), ("end_date", "дата окончания"))
               if not v[key]]
    if missing:
        flash("Заполните обязательные поля: " + ", ".join(missing) + ".", "error")
        return False
    return True


@app.route("/tournaments/new", methods=["GET", "POST"])
@login_required
def tournament_new():
    v = {"name": "", "sport": "футбол", "format": "round_robin", "start_date": "", "end_date": "",
         "status": "draft", "registration_open": False}
    if request.method == "POST":
        v = tournament_form_values()
        if validate_tournament(v):
            res = run_action("""
                INSERT INTO tournaments (organizer_id, name, sport, format, start_date, end_date,
                                         registration_open, status)
                VALUES (fn_my_organizer_id(), %(name)s, %(sport)s, %(format)s, %(start_date)s,
                        %(end_date)s, %(registration_open)s, %(status)s)
                RETURNING tournament_id""", v, f"Турнир «{v['name']}» создан.")
            if res:
                return redirect(url_for("tournament", tid=res[0]["tournament_id"]))
    return render_template("tournament_form.html", v=v, tid=None)


@app.route("/tournaments/<int:tid>/edit", methods=["GET", "POST"])
@login_required
def tournament_edit(tid):
    t = db.one(g.conn, "SELECT * FROM tournaments WHERE tournament_id = %s", (tid,))
    if not t:
        abort(404)
    v = dict(t)
    if request.method == "POST":
        v = tournament_form_values()
        if validate_tournament(v):
            v["tid"] = tid
            if run_action("""
                UPDATE tournaments SET name = %(name)s, sport = %(sport)s, format = %(format)s,
                       start_date = %(start_date)s, end_date = %(end_date)s,
                       registration_open = %(registration_open)s, status = %(status)s
                WHERE tournament_id = %(tid)s""", v, "Изменения турнира сохранены.",
                    "Изменения не сохранены: турнир принадлежит другому организатору."):
                return redirect(url_for("tournament", tid=tid))
    return render_template("tournament_form.html", v=v, tid=tid)


@app.route("/tournaments/<int:tid>")
@login_required
def tournament(tid):
    c = g.conn
    t = db.one(c, """SELECT t.*, o.full_name AS organizer FROM tournaments t
                     JOIN organizers o ON o.organizer_id = t.organizer_id WHERE t.tournament_id = %s""", (tid,))
    if not t:
        abort(404)
    matches = db.query(c, """
        SELECT match_id, round_no, scheduled_at, venue, status, postpone_reason, home, away, referee,
               home_score, away_score, protocol_status AS pstatus
        FROM v_match_calendar WHERE tournament_id = %s
        ORDER BY round_no, scheduled_at""", (tid,))
    table = db.query(c, "SELECT * FROM fn_tournament_table(%s)", (tid,))
    scorers = db.query(c, """
        SELECT player, team, goals, assists, yellow_cards, red_cards
        FROM v_player_stats WHERE tournament_id = %s AND goals > 0
        ORDER BY goals DESC, assists DESC, player LIMIT 10""", (tid,))
    apps = db.query(c, """
        SELECT a.application_id, a.status, a.submitted_at, tm.name AS team, tm.team_id,
               (SELECT COUNT(*) FROM roster_entries r WHERE r.application_id = a.application_id) AS players
        FROM applications a JOIN teams tm ON tm.team_id = a.team_id
        WHERE a.tournament_id = %s ORDER BY a.submitted_at""", (tid,))
    summary = tournament_summary(c, tid) if request.args.get("tab") == "summary" else None
    own = g.user["role"] == "organizer" and t["organizer_id"] == g.user["organizer_id"]
    my_app = next((a for a in apps if a["team_id"] == g.user.get("team_id")), None)
    tab = request.args.get("tab", "calendar")
    return render_template("tournament.html", t=t, matches=matches, table=table, scorers=scorers,
                           apps=apps, own=own, my_app=my_app, tab=tab, summary=summary)


def tournament_summary(c, tid):
    """FR-12: итоговый отчёт по турниру (запрос 12 ПР № 7 для одного турнира)."""
    return db.one(c, """
        WITH ms AS (
            SELECT COUNT(*) AS total_matches,
                   COUNT(*) FILTER (WHERE p.status = 'approved') AS approved_matches,
                   COUNT(*) FILTER (WHERE m.status IN ('scheduled', 'postponed')) AS upcoming,
                   COALESCE(SUM(p.home_score + p.away_score) FILTER (WHERE p.status = 'approved'), 0) AS goals,
                   ROUND(AVG(p.home_score + p.away_score) FILTER (WHERE p.status = 'approved'), 2) AS avg_goals
            FROM matches m LEFT JOIN protocols p ON p.match_id = m.match_id
            WHERE m.tournament_id = %(t)s),
        cs AS (
            SELECT COUNT(*) FILTER (WHERE e.event_type = 'yellow_card') AS yellow,
                   COUNT(*) FILTER (WHERE e.event_type = 'red_card') AS red
            FROM match_events e JOIN protocols p ON p.protocol_id = e.protocol_id AND p.status = 'approved'
            JOIN matches m ON m.match_id = p.match_id WHERE m.tournament_id = %(t)s),
        sc AS (
            SELECT pl.full_name, tm.name AS team, ps.goals
            FROM player_stats ps JOIN applications a ON a.application_id = ps.application_id
            JOIN players pl ON pl.player_id = ps.player_id JOIN teams tm ON tm.team_id = a.team_id
            WHERE a.tournament_id = %(t)s AND ps.goals > 0
            ORDER BY ps.goals DESC, ps.assists DESC, pl.full_name LIMIT 1),
        ld AS (SELECT team, points FROM fn_tournament_table(%(t)s) ORDER BY place, team LIMIT 1),
        big AS (
            SELECT h.name || ' – ' || a.name || ' ' || p.home_score || ':' || p.away_score AS match_text
            FROM matches m JOIN protocols p ON p.match_id = m.match_id AND p.status = 'approved'
            JOIN teams h ON h.team_id = m.home_team_id JOIN teams a ON a.team_id = m.away_team_id
            WHERE m.tournament_id = %(t)s
            ORDER BY p.home_score + p.away_score DESC, m.scheduled_at LIMIT 1)
        SELECT ms.*, cs.yellow, cs.red,
               (SELECT COUNT(*) FROM applications WHERE tournament_id = %(t)s AND status = 'approved') AS teams,
               (SELECT full_name || ', ' || team || ' (' || goals || ')' FROM sc) AS top_scorer,
               (SELECT team || ' (' || points || ' очк.)' FROM ld) AS leader,
               (SELECT match_text FROM big) AS biggest
        FROM ms, cs""", {"t": tid})


@app.route("/tournaments/<int:tid>/recalc", methods=["POST"])
@login_required
def tournament_recalc(tid):
    run_action("CALL sp_recalc_tournament_stats(%s)", (tid,),
               "Турнирная таблица и статистика игроков пересчитаны по утверждённым протоколам.")
    return redirect(url_for("tournament", tid=tid, tab="table"))


# ---------------------------------------------------------------------------
# Заявки: рассмотрение (организатор), подача и состав (капитан)
# ---------------------------------------------------------------------------

@app.route("/applications/<int:aid>/review", methods=["POST"])
@login_required
def application_review(aid):
    status = request.form.get("status")
    if status not in ("approved", "rejected"):
        abort(400)
    word = "одобрена" if status == "approved" else "отклонена"
    run_action("UPDATE applications SET status = %s WHERE application_id = %s", (status, aid),
               f"Заявка {word}. Изменение статуса записано в журнал.",
               "Заявка не изменена: она подана на турнир другого организатора.")
    return back(url_for("index"))


@app.route("/applications")
@login_required
def applications():
    if g.user["role"] != "captain":
        return redirect(url_for("tournaments"))
    return render_template("applications.html", rows=my_applications(g.conn, g.user["team_id"]))


@app.route("/applications/<int:aid>")
@login_required
def application(aid):
    c = g.conn
    a = db.one(c, """SELECT a.*, t.name AS tournament, t.start_date, tm.name AS team
                     FROM applications a JOIN tournaments t ON t.tournament_id = a.tournament_id
                     JOIN teams tm ON tm.team_id = a.team_id WHERE a.application_id = %s""", (aid,))
    if not a:
        abort(404)
    birth = ", pl.birth_date" if g.user["role"] != "referee" else ""
    roster = db.query(c, f"""
        SELECT r.player_id, r.shirt_number, pl.full_name, pl.position{birth}
        FROM roster_entries r JOIN players pl ON pl.player_id = r.player_id
        WHERE r.application_id = %s ORDER BY r.shirt_number""", (aid,))
    mine = g.user["role"] == "captain" and a["team_id"] == g.user["team_id"]
    candidates = []
    if mine and a["status"] in ("draft", "submitted"):
        candidates = free_players(c, a["tournament_id"], a["team_id"], exclude_app=aid)
    return render_template("application.html", a=a, roster=roster, mine=mine, candidates=candidates)


def free_players(c, tournament_id, team_id, exclude_app=None):
    """Игроки, которых команда может заявить: не заявлены другой командой турнира."""
    return db.query(c, """
        SELECT pl.player_id, pl.full_name, pl.position,
               EXISTS (SELECT 1 FROM roster_entries r JOIN applications a ON a.application_id = r.application_id
                       WHERE r.player_id = pl.player_id AND a.team_id = %(team)s) AS played_for_team
        FROM players pl
        WHERE NOT EXISTS (SELECT 1 FROM roster_entries r JOIN applications a ON a.application_id = r.application_id
                          WHERE r.player_id = pl.player_id AND a.tournament_id = %(t)s
                            AND a.status <> 'rejected'
                            AND (a.team_id <> %(team)s OR a.application_id = %(app)s))
        ORDER BY played_for_team DESC, pl.full_name""",
        {"team": team_id, "t": tournament_id, "app": exclude_app or 0})


@app.route("/applications/<int:aid>/roster/add", methods=["POST"])
@login_required
def roster_add(aid):
    pid = request.form.get("player_id", type=int)
    num = request.form.get("shirt_number", type=int)
    if not pid or num is None:
        flash("Выберите игрока и укажите игровой номер.", "error")
    else:
        run_action("INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (%s, %s, %s)",
                   (aid, pid, num), "Игрок добавлен в состав.")
    return redirect(url_for("application", aid=aid))


@app.route("/applications/<int:aid>/roster/<int:pid>/number", methods=["POST"])
@login_required
def roster_number(aid, pid):
    num = request.form.get("shirt_number", type=int)
    run_action("UPDATE roster_entries SET shirt_number = %s WHERE application_id = %s AND player_id = %s",
               (num, aid, pid), "Игровой номер изменён.",
               "Номер не изменён: заявка принадлежит другой команде.")
    return redirect(url_for("application", aid=aid))


@app.route("/applications/<int:aid>/roster/<int:pid>/delete", methods=["GET", "POST"])
@login_required
def roster_delete(aid, pid):
    row = db.one(g.conn, """SELECT r.shirt_number, pl.full_name, t.name AS tournament, a.status
                            FROM roster_entries r JOIN players pl ON pl.player_id = r.player_id
                            JOIN applications a ON a.application_id = r.application_id
                            JOIN tournaments t ON t.tournament_id = a.tournament_id
                            WHERE r.application_id = %s AND r.player_id = %s""", (aid, pid))
    if not row:
        abort(404)
    if request.method == "POST":
        run_action("DELETE FROM roster_entries WHERE application_id = %s AND player_id = %s", (aid, pid),
                   f"Игрок {row['full_name']} исключён из состава.",
                   "Игрок не исключён: заявка принадлежит другой команде.")
        return redirect(url_for("application", aid=aid))
    return render_template("confirm.html", title="Исключение игрока из состава",
                           text=f"Исключить игрока {row['full_name']} (№ {row['shirt_number']}) "
                                f"из заявки на турнир «{row['tournament']}»?",
                           action=url_for("roster_delete", aid=aid, pid=pid),
                           cancel=url_for("application", aid=aid), button="Исключить")


@app.route("/tournaments/<int:tid>/apply", methods=["GET", "POST"])
@login_required
def apply(tid):
    c = g.conn
    t = db.one(c, "SELECT * FROM tournaments WHERE tournament_id = %s", (tid,))
    if not t:
        abort(404)
    team = g.user.get("team_id") or 0
    candidates = free_players(c, tid, team)
    chosen = {}
    if request.method == "POST":
        ids, nums = [], []
        for p in candidates:
            if request.form.get(f"p{p['player_id']}") == "on":
                n = request.form.get(f"n{p['player_id']}", type=int)
                chosen[p["player_id"]] = n
                ids.append(p["player_id"])
                nums.append(n)
        if any(n is None for n in nums):
            flash("Укажите игровой номер для каждого выбранного игрока.", "error")
        else:
            res = run_action("CALL sp_submit_application(%s, %s, %s, NULL)", (tid, ids, nums),
                             "Заявка подана и передана организатору на рассмотрение.")
            if res:
                return redirect(url_for("application", aid=res[0]["p_application_id"]))
    return render_template("apply.html", t=t, candidates=candidates, chosen=chosen)


# ---------------------------------------------------------------------------
# Матчи: календарь, перенос, назначение судьи
# ---------------------------------------------------------------------------

@app.route("/tournaments/<int:tid>/matches/new", methods=["GET", "POST"])
@login_required
def match_new(tid):
    c = g.conn
    t = db.one(c, "SELECT * FROM tournaments WHERE tournament_id = %s", (tid,))
    if not t:
        abort(404)
    teams = db.query(c, """SELECT tm.team_id, tm.name FROM applications a JOIN teams tm ON tm.team_id = a.team_id
                           WHERE a.tournament_id = %s AND a.status = 'approved' ORDER BY tm.name""", (tid,))
    referees = db.query(c, "SELECT referee_id, full_name, qualification FROM referees ORDER BY full_name")
    v = dict(request.form) if request.method == "POST" else {}
    if request.method == "POST":
        f = request.form
        if not all(f.get(k) for k in ("home", "away", "referee", "scheduled_at", "venue", "round_no")):
            flash("Заполните все поля матча.", "error")
        else:
            if run_action("""INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id,
                                                  scheduled_at, venue, round_no)
                             VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                          (tid, f["referee"], f["home"], f["away"], f["scheduled_at"], f["venue"], f["round_no"]),
                          "Матч добавлен в календарь."):
                return redirect(url_for("tournament", tid=tid))
    return render_template("match_form.html", t=t, teams=teams, referees=referees, v=v)


def load_match(mid):
    m = db.one(g.conn, """
        SELECT m.*, t.name AS tournament, t.organizer_id, h.name AS home, a.name AS away,
               r.full_name AS referee
        FROM matches m JOIN tournaments t ON t.tournament_id = m.tournament_id
        JOIN teams h ON h.team_id = m.home_team_id JOIN teams a ON a.team_id = m.away_team_id
        JOIN referees r ON r.referee_id = m.referee_id WHERE m.match_id = %s""", (mid,))
    if not m:
        abort(404)
    return m


@app.route("/matches/<int:mid>")
@login_required
def match(mid):
    c, u = g.conn, g.user
    m = load_match(mid)
    p = db.one(c, "SELECT * FROM protocols WHERE match_id = %s", (mid,))
    events, confirmations, players = [], [], []
    if p:
        events = db.query(c, """
            SELECT e.event_id, e.event_type, e.minute, e.comment, pl.full_name,
                   (SELECT tm.name FROM roster_entries r JOIN applications a ON a.application_id = r.application_id
                    JOIN teams tm ON tm.team_id = a.team_id
                    WHERE r.player_id = e.player_id AND a.tournament_id = %(t)s
                      AND a.team_id IN (%(h)s, %(a)s) LIMIT 1) AS team
            FROM match_events e JOIN players pl ON pl.player_id = e.player_id
            WHERE e.protocol_id = %(p)s ORDER BY e.minute, e.event_id""",
            {"p": p["protocol_id"], "t": m["tournament_id"], "h": m["home_team_id"], "a": m["away_team_id"]})
        confirmations = db.query(c, """SELECT c.*, tm.name AS team FROM protocol_confirmations c
                                       JOIN teams tm ON tm.team_id = c.team_id
                                       WHERE c.protocol_id = %s ORDER BY c.decided_at""", (p["protocol_id"],))
    own_ref = u["role"] == "referee" and m["referee_id"] == u["referee_id"]
    own_org = u["role"] == "organizer" and m["organizer_id"] == u["organizer_id"]
    if own_ref:
        players = db.query(c, """
            SELECT r.player_id, pl.full_name, r.shirt_number, tm.name AS team
            FROM roster_entries r JOIN applications a ON a.application_id = r.application_id
            JOIN players pl ON pl.player_id = r.player_id JOIN teams tm ON tm.team_id = a.team_id
            WHERE a.tournament_id = %s AND a.team_id IN (%s, %s) AND a.status = 'approved'
            ORDER BY tm.name, r.shirt_number""", (m["tournament_id"], m["home_team_id"], m["away_team_id"]))
    can_decide = (u["role"] == "captain" and p is not None and p["status"] == "sent"
                  and u["team_id"] in (m["home_team_id"], m["away_team_id"])
                  and not any(cf["team_id"] == u["team_id"] for cf in confirmations))
    history = []
    if u["role"] == "organizer":
        history = db.query(c, """SELECT * FROM status_history
                                 WHERE (entity_type = 'match' AND entity_id = %s)
                                    OR (entity_type = 'protocol' AND entity_id = %s)
                                 ORDER BY history_id""", (mid, p["protocol_id"] if p else 0))
    referees = db.query(c, "SELECT referee_id, full_name FROM referees ORDER BY full_name") if own_org else []
    return render_template("match.html", m=m, p=p, events=events, confirmations=confirmations,
                           players=players, own_ref=own_ref, own_org=own_org, can_decide=can_decide,
                           history=history, referees=referees)


@app.route("/matches/<int:mid>/reschedule", methods=["GET", "POST"])
@login_required
def match_reschedule(mid):
    m = load_match(mid)
    if request.method == "POST":
        f = request.form
        mode = f.get("mode")
        new_time = f.get("new_time") or None if mode == "move" else None
        if mode == "move" and not new_time:
            flash("Укажите новую дату и время матча.", "error")
        else:
            words = {"move": "Матч перенесён", "postpone": "Матч отложен", "cancel": "Матч отменён"}
            if run_action("CALL sp_reschedule_match(%s, %s, %s, %s)",
                          (mid, new_time, f.get("reason", ""), mode == "cancel"),
                          words.get(mode, "Готово") + ". Изменение записано в журнал статусов."):
                return redirect(url_for("match", mid=mid))
    return render_template("reschedule.html", m=m)


@app.route("/matches/<int:mid>/referee", methods=["POST"])
@login_required
def match_referee(mid):
    run_action("UPDATE matches SET referee_id = %s WHERE match_id = %s",
               (request.form.get("referee_id", type=int), mid), "Судья матча изменён.",
               "Судья не изменён: матч относится к турниру другого организатора.")
    return redirect(url_for("match", mid=mid))


# ---------------------------------------------------------------------------
# Протокол матча (судья) и решение капитана
# ---------------------------------------------------------------------------

@app.route("/matches/<int:mid>/protocol", methods=["POST"])
@login_required
def protocol_create(mid):
    run_action("INSERT INTO protocols (match_id, home_score, away_score) VALUES (%s, 0, 0)", (mid,),
               "Черновик протокола создан.")
    return redirect(url_for("match", mid=mid))


@app.route("/protocols/<int:pid>/score", methods=["POST"])
@login_required
def protocol_score(pid):
    mid = request.form.get("match_id", type=int)
    run_action("UPDATE protocols SET home_score = %s, away_score = %s WHERE protocol_id = %s",
               (request.form.get("home_score", type=int), request.form.get("away_score", type=int), pid),
               "Счёт сохранён.", "Счёт не сохранён: протокол относится к матчу другого судьи.")
    return redirect(url_for("match", mid=mid))


@app.route("/protocols/<int:pid>/events", methods=["POST"])
@login_required
def event_add(pid):
    f = request.form
    mid = f.get("match_id", type=int)
    if not f.get("player_id") or f.get("minute", "") == "":
        flash("Выберите игрока и укажите минуту события.", "error")
    else:
        run_action("""INSERT INTO match_events (protocol_id, player_id, event_type, minute, comment)
                      VALUES (%s, %s, %s, %s, NULLIF(%s, ''))""",
                   (pid, f["player_id"], f["event_type"], f["minute"], f.get("comment", "")),
                   "Событие добавлено в протокол.")
    return redirect(url_for("match", mid=mid))


@app.route("/events/<int:eid>/delete", methods=["GET", "POST"])
@login_required
def event_delete(eid):
    e = db.one(g.conn, """SELECT e.*, pl.full_name, p.match_id FROM match_events e
                          JOIN players pl ON pl.player_id = e.player_id
                          JOIN protocols p ON p.protocol_id = e.protocol_id WHERE e.event_id = %s""", (eid,))
    if not e:
        abort(404)
    if request.method == "POST":
        run_action("DELETE FROM match_events WHERE event_id = %s", (eid,), "Событие удалено из протокола.",
                   "Событие не удалено: протокол относится к матчу другого судьи.")
        return redirect(url_for("match", mid=e["match_id"]))
    return render_template("confirm.html", title="Удаление события матча",
                           text=f"Удалить событие «{EVENTS[e['event_type']]}» игрока {e['full_name']} "
                                f"на {e['minute']}-й минуте?",
                           action=url_for("event_delete", eid=eid),
                           cancel=url_for("match", mid=e["match_id"]), button="Удалить")


@app.route("/protocols/<int:pid>/send", methods=["POST"])
@login_required
def protocol_send(pid):
    run_action("CALL sp_send_protocol(%s)", (pid,), "Протокол отправлен командам на подтверждение.")
    return redirect(url_for("match", mid=request.form.get("match_id", type=int)))


@app.route("/protocols/<int:pid>/decision", methods=["POST"])
@login_required
def protocol_decision(pid):
    f = request.form
    decision = f.get("decision")
    comment = f.get("comment", "").strip() or None
    ok = "Протокол подтверждён." if decision == "confirmed" else "Протокол оспорен, матч передан на рассмотрение."
    run_action("CALL sp_confirm_protocol(%s, %s, %s)", (pid, decision, comment), ok)
    return redirect(url_for("match", mid=f.get("match_id", type=int)))


@app.route("/protocols/<int:pid>/resolve", methods=["POST"])
@login_required
def protocol_resolve(pid):
    f = request.form
    uphold = f.get("decision") == "uphold"
    ok = ("Спор решён в пользу результата: протокол утверждён, таблица пересчитана."
          if uphold else "Протокол возвращён судье на исправление.")
    run_action("CALL sp_resolve_dispute(%s, %s, %s)", (pid, uphold, f.get("comment", "")), ok)
    return redirect(url_for("match", mid=f.get("match_id", type=int)))


# ---------------------------------------------------------------------------
# Журнал статусов (организатор)
# ---------------------------------------------------------------------------

@app.route("/history")
@login_required
def history():
    kind = request.args.get("kind", "")
    try:
        rows = db.query(g.conn, """SELECT * FROM status_history
                                   WHERE %(k)s = '' OR entity_type = %(k)s
                                   ORDER BY history_id DESC LIMIT 200""", {"k": kind})
    except Exception as e:
        g.conn.rollback()
        flash(db.explain(e), "error")
        rows = None
    return render_template("history.html", rows=rows, kind=kind)


@app.errorhandler(404)
def not_found(_e):
    return render_template("message.html", title="Не найдено",
                           text="Запрошенная запись не существует."), 404


if __name__ == "__main__":
    print(f"ЛигаСпорт: http://{config.APP_HOST}:{config.APP_PORT}  (БД {config.DB_HOST}:{config.DB_PORT}/{config.DB_NAME})")
    app.run(host=config.APP_HOST, port=config.APP_PORT, debug=False)
