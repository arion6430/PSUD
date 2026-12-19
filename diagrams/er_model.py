import os
import sys

# Актуальная модель (после ПР № 8): db_login и журнал статусов.
# С ключом --pr5 строится исходный вариант ПР № 5 в diagrams/archive.
V8 = "--pr5" not in sys.argv
DL = [("AK", "db_login")] if V8 else []

OUT = os.path.dirname(os.path.abspath(__file__))
S = 'stroke="#000000" stroke-width="1.5"'
o = []
W, H = 2260, 1110
o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Arial, sans-serif">')
o.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>')

BW = 290
C = {0: 175, 1: 555, 2: 935, 3: 1315, 4: 1695, 5: 2075}
R = {1: 125, 2: 410, 3: 705, 4: 985}
box = {}


def txt(x, y, t, size=12, anchor="middle", extra=""):
    o.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" {extra}>{t}</text>')


def ent(key, title, col, row, rows):
    cx, cy = C[col], R[row]
    keys = [r for r in rows if "PK" in r[0] or "FK" in r[0]]
    rest = [r for r in rows if r not in keys]
    rows = keys + rest
    h = 30 + 18 * len(rows) + 20
    x, y = cx - BW / 2, cy - h / 2
    o.append(f'<rect x="{x}" y="{y}" width="{BW}" height="{h}" fill="#ffffff" {S}/>')
    o.append(f'<line x1="{x}" y1="{y+30}" x2="{x+BW}" y2="{y+30}" {S}/>')
    ysep = y + 30 + 18 * len(keys) + 8
    o.append(f'<line x1="{x}" y1="{ysep}" x2="{x+BW}" y2="{ysep}" {S}/>')
    o.append(f'<line x1="{x+62}" y1="{y+30}" x2="{x+62}" y2="{y+h}" stroke="#000000" stroke-width="1"/>')
    txt(cx, y + 20, title, 13, extra='font-weight="bold"')
    for i, (k, a) in enumerate(rows):
        yy = y + 48 + i * 18 + (8 if i >= len(keys) else 0)
        txt(x + 8, yy, k, 11, "start", 'font-weight="bold"')
        under = ' text-decoration="underline"' if "PK" in k else ""
        txt(x + 70, yy, a, 12, "start", under)
    box[key] = (x, y, x + BW, y + h, cx, cy)


ent("org", "Организатор (organizer)", 1, 1, [("PK", "organizer_id"), ("", "full_name"), ("", "phone"), ("AK", "email"), ("", "organization")] + DL)
ent("ref", "Судья (referee)", 3, 1, [("PK", "referee_id"), ("", "full_name"), ("", "phone"), ("AK", "email"), ("", "qualification")] + DL)
ent("tour", "Турнир (tournament)", 1, 2, [("PK", "tournament_id"), ("FK", "organizer_id"), ("AK", "name"), ("", "sport"),
    ("", "format"), ("AK", "start_date"), ("", "end_date"), ("", "registration_open"), ("", "status")])
ent("match", "Матч (match)", 3, 2, [("PK", "match_id"), ("FK", "tournament_id"), ("FK", "referee_id"), ("FK", "home_team_id"),
    ("FK", "away_team_id"), ("", "scheduled_at"), ("", "venue"), ("", "round_no"), ("", "status"), ("", "postpone_reason")])
ent("prot", "Протокол (protocol)", 4, 2, [("PK", "protocol_id"), ("FK, AK", "match_id"), ("", "home_score"), ("", "away_score"),
    ("", "status"), ("", "filled_at")])
ent("ev", "Событие матча (match_event)", 5, 2, [("PK", "event_id"), ("FK", "protocol_id"), ("FK", "player_id"), ("", "event_type"),
    ("", "minute"), ("", "comment")])
ent("stand", "Строка таблицы (standing)", 0, 3, [("PK, FK", "application_id"), ("", "won"), ("", "drawn"), ("", "lost"),
    ("", "goals_for"), ("", "goals_against")])
ent("app", "Заявка (application)", 1, 3, [("PK", "application_id"), ("FK, AK", "tournament_id"), ("FK, AK", "team_id"),
    ("", "submitted_at"), ("", "status")])
ent("team", "Команда (team)", 3, 3, [("PK", "team_id"), ("FK, AK", "captain_player_id"), ("AK", "name"), ("", "city"), ("", "created_date")])
ent("conf", "Подтверждение (protocol_confirmation)", 4, 3, [("PK", "confirmation_id"), ("FK, AK", "protocol_id"), ("FK, AK", "team_id"),
    ("", "decision"), ("", "comment"), ("", "decided_at")])
ent("pstat", "Статистика игрока (player_stats)", 0, 4, [("PK, FK", "application_id"), ("PK, FK", "player_id"), ("", "matches_played"),
    ("", "goals"), ("", "assists"), ("", "yellow_cards"), ("", "red_cards")])
ent("roster", "Состав заявки (roster_entry)", 1, 4, [("PK, FK", "application_id"), ("PK, FK", "player_id"), ("AK", "shirt_number")])
ent("player", "Игрок (player)", 2, 4, [("PK", "player_id"), ("", "full_name"), ("", "birth_date"), ("", "position")] + DL)
if V8:
    ent("hist", "Журнал статусов (status_history)", 0, 1, [("PK", "history_id"), ("", "entity_type"), ("", "entity_id"),
        ("", "old_status"), ("", "new_status"), ("", "changed_by"), ("", "changed_at"), ("", "comment")])


def end_mark(x, y, dx, dy, kind):
    px, py = -dy, dx

    def P(t, s=0):
        return x - dx * t + px * s, y - dy * t + py * s

    def bar(t):
        a, b = P(t, 8), P(t, -8)
        o.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" {S}/>')

    def circ(t):
        c = P(t)
        o.append(f'<circle cx="{c[0]}" cy="{c[1]}" r="5" fill="#ffffff" {S}/>')

    def foot():
        tip = P(14)
        for s in (-9, 0, 9):
            e = P(0, s)
            o.append(f'<line x1="{tip[0]}" y1="{tip[1]}" x2="{e[0]}" y2="{e[1]}" {S}/>')

    if kind == "1":
        bar(8); bar(14)
    elif kind == "01":
        bar(8); circ(20)
    elif kind == "1N":
        foot(); bar(20)
    elif kind == "0N":
        foot(); circ(25)


def rel(pts, a_kind, b_kind, label=None, lpos=None, anchor="middle"):
    p = " ".join(f"{x},{y}" for x, y in pts)
    o.append(f'<polyline points="{p}" fill="none" {S}/>')

    def unit(p1, p2):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        n = (dx * dx + dy * dy) ** 0.5
        return dx / n, dy / n
    d = unit(pts[1], pts[0]); end_mark(pts[0][0], pts[0][1], d[0], d[1], a_kind)
    d = unit(pts[-2], pts[-1]); end_mark(pts[-1][0], pts[-1][1], d[0], d[1], b_kind)
    if label:
        txt(lpos[0], lpos[1], label, 11, anchor, 'font-style="italic"')


b = box
org, ref, tour, match, prot, ev = b["org"], b["ref"], b["tour"], b["match"], b["prot"], b["ev"]
stand, app, team, conf, pstat, roster, player = b["stand"], b["app"], b["team"], b["conf"], b["pstat"], b["roster"], b["player"]

rel([(org[4], org[3]), (org[4], tour[1])], "1", "0N", "организует", (org[4] - 10, (org[3] + tour[1]) / 2 + 4), "end")
rel([(ref[4], ref[3]), (ref[4], match[1])], "1", "0N", "обслуживает", (ref[4] - 10, (ref[3] + match[1]) / 2 + 4), "end")
rel([(tour[2], tour[5]), (match[0], tour[5])], "1", "0N", "включает", ((tour[2] + match[0]) / 2, tour[5] - 8))
rel([(match[2], match[5]), (prot[0], match[5])], "1", "01", "имеет", ((match[2] + prot[0]) / 2, match[5] - 8))
rel([(prot[2], prot[5]), (ev[0], prot[5])], "1", "0N", "содержит", ((prot[2] + ev[0]) / 2, prot[5] - 8))
rel([(prot[4], prot[3]), (prot[4], conf[1])], "1", "0N", "подтверждается", (prot[4] + 10, (prot[3] + conf[1]) / 2 + 4), "start")
rel([(team[2], team[5]), (conf[0], team[5])], "1", "0N", "даёт", ((team[2] + conf[0]) / 2, team[5] - 8))
hx, ax = match[4] - 60, match[4] + 60
rel([(hx, team[1]), (hx, match[3])], "1", "0N", "хозяева", (hx - 8, (match[3] + team[1]) / 2 + 4), "end")
rel([(ax, team[1]), (ax, match[3])], "1", "0N", "гости", (ax + 8, (match[3] + team[1]) / 2 + 4), "start")
rel([(tour[4], tour[3]), (tour[4], app[1])], "1", "0N", "принимает", (tour[4] - 10, (tour[3] + app[1]) / 2 + 4), "end")
rel([(team[0], app[5]), (app[2], app[5])], "1", "0N", "подаёт", ((team[0] + app[2]) / 2, app[5] - 8))
rel([(app[0], app[5]), (stand[2], app[5])], "1", "01", "итоги", ((app[0] + stand[2]) / 2, app[5] - 8))
rel([(app[4], app[3]), (app[4], roster[1])], "1", "1N", "включает", (app[4] - 10, (app[3] + roster[1]) / 2 + 4), "end")
rel([(player[0], roster[5]), (roster[2], roster[5])], "1", "0N", "входит", ((player[0] + roster[2]) / 2, roster[5] - 8))
rel([(roster[0], roster[5]), (pstat[2], roster[5])], "1", "01", "показатели", ((roster[0] + pstat[2]) / 2, roster[5] - 8))
kx = team[4] - 70
rel([(player[2], player[5] - 15), (kx, player[5] - 15), (kx, team[3])], "1", "01", "капитан", (kx + 8, (team[3] + player[5]) / 2), "start")
rel([(player[2], player[5] + 15), (ev[4], player[5] + 15), (ev[4], ev[3])], "1", "0N", "участник", (ev[4] - 8, (ev[3] + player[5]) / 2), "end")

o.append('</svg>')
open(os.path.join(OUT, "er_model.svg") if V8 else os.path.join(OUT, "archive", "er_model_pr5.svg"), "w", encoding="utf-8").write("\n".join(o))
