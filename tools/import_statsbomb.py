"""Формирует sql/02b_open_data.sql из открытого набора StatsBomb Open Data.

Источник: https://github.com/statsbomb/open-data (групповой этап Copa America 2024),
файлы сохранены в data/statsbomb: matches_223_282.json, lineups/*.json,
events_min/*.json (из событий отобраны голы, автоголы, голевые передачи,
карточки и замены). Каждая группа загружается отдельным турниром с круговой
системой. Запуск: python tools/import_statsbomb.py
"""
import collections
import datetime as dt
import glob
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "data", "statsbomb")
OUT = os.path.join(ROOT, "sql", "02b_open_data.sql")
MSK = dt.timezone(dt.timedelta(hours=3))

# Смещения идентификаторов: тестовый набор 02_insert_data.sql занимает малые номера.
ID = {"referee": 100, "tournament": 100, "team": 100, "player": 1000, "application": 100,
      "match": 1000, "protocol": 1000}
ORGANIZER_ID = 3  # организатор без собственных турниров в тестовом наборе

TEAM_RU = {"Argentina": "Аргентина", "Canada": "Канада", "Chile": "Чили", "Peru": "Перу",
           "Mexico": "Мексика", "Venezuela": "Венесуэла", "Ecuador": "Эквадор", "Jamaica": "Ямайка",
           "United States": "США", "Uruguay": "Уругвай", "Panama": "Панама", "Bolivia": "Боливия",
           "Brazil": "Бразилия", "Colombia": "Колумбия", "Paraguay": "Парагвай", "Costa Rica": "Коста-Рика"}


def q(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, int):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def position_ru(pos):
    if not pos:
        return None
    if "Goalkeeper" in pos:
        return "вратарь"
    if "Back" in pos:
        return "защитник"
    if "Midfield" in pos:
        return "полузащитник"
    return "нападающий"


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


matches = [m for m in load(os.path.join(SRC, "matches_223_282.json"))
           if m["competition_stage"]["name"] == "Group Stage"]
matches.sort(key=lambda m: (m["match_date"], m["kick_off"]))


def kickoff(m):
    """StatsBomb указывает дату и время начала в UTC."""
    t = dt.datetime.fromisoformat(f"{m['match_date']}T{m['kick_off'][:8]}").replace(tzinfo=dt.timezone.utc)
    return t


# --- группы: связные компоненты графа «команда сыграла с командой» -------------
adj = collections.defaultdict(set)
for m in matches:
    h, a = m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]
    adj[h].add(a)
    adj[a].add(h)
groups, seen = [], set()
for t in sorted(adj, key=lambda t: min(kickoff(m) for m in matches if t in (m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]))):
    if t in seen:
        continue
    comp, stack = set(), [t]
    while stack:
        x = stack.pop()
        if x not in comp:
            comp.add(x)
            stack.extend(adj[x] - comp)
    seen |= comp
    groups.append(comp)
letters = "ABCD"
group_of = {t: letters[i] for i, g in enumerate(groups) for t in g}

# --- составы ------------------------------------------------------------------
squad = collections.defaultdict(dict)        # команда -> {player_id: запись}
starts = collections.Counter()
for m in matches:
    for t in load(os.path.join(SRC, "lineups", f"{m['match_id']}.json")):
        for p in t["lineup"]:
            rec = squad[t["team_name"]].setdefault(p["player_id"], {
                "name": p["player_nickname"] or p["player_name"], "full": p["player_name"],
                "jersey": p["jersey_number"], "pos": None})
            if p["positions"] and not rec["pos"]:
                rec["pos"] = position_ru(p["positions"][0]["position"])
            if p["positions"] and p["positions"][0].get("start_reason") == "Starting XI":
                starts[p["player_id"]] += 1

team_ids, player_ids = {}, {}
for i, name in enumerate(sorted(squad, key=lambda n: (group_of[n], TEAM_RU[n]))):
    team_ids[name] = ID["team"] + i + 1
n = 0
for team in sorted(squad, key=lambda t: team_ids[t]):
    for pid in sorted(squad[team], key=lambda p: (squad[team][p]["jersey"], p)):
        n += 1
        player_ids[pid] = ID["player"] + n
captain = {}
for team, ps in squad.items():
    # открытый набор не указывает капитана: условно назначается полевой игрок
    # с наибольшим числом выходов в стартовом составе (при равенстве: меньший номер)
    cand = [p for p in ps if ps[p]["pos"] != "вратарь"]
    captain[team] = player_ids[min(cand, key=lambda p: (-starts[p], ps[p]["jersey"]))]

# --- судьи, турниры, матчи ----------------------------------------------------
ref_ids = {}
for m in matches:
    r = m["referee"]["name"]
    if r not in ref_ids:
        ref_ids[r] = ID["referee"] + len(ref_ids) + 1
tourn = {}
for i, letter in enumerate(letters[:len(groups)]):
    ms = [m for m in matches if group_of[m["home_team"]["home_team_name"]] == letter]
    days = [kickoff(m).astimezone(MSK).date() for m in ms]
    tourn[letter] = {"id": ID["tournament"] + i + 1, "start": min(days), "end": max(days)}

app_ids = {}
for team in sorted(team_ids, key=team_ids.get):
    app_ids[team] = ID["application"] + len(app_ids) + 1

out = []
w = out.append
w("-- =====================================================================")
w("-- ЛигаСпорт: открытый набор данных StatsBomb Open Data (курсовая работа)")
w("-- Источник: https://github.com/statsbomb/open-data, Copa America 2024,")
w("-- групповой этап: 4 группы по 4 команды, 24 матча. Данные StatsBomb")
w("-- используются с указанием источника. Файл сформирован скриптом")
w("-- tools/import_statsbomb.py; выполняется после 02_insert_data.sql.")
w("-- Идентификаторы заданы явно со смещением, после загрузки счётчики IDENTITY")
w("-- переводятся за максимальные значения.")
w("-- =====================================================================")
w("")
w("BEGIN;")
w("")


def insert(table, cols, rows, comment, override=True):
    w(f"-- {comment}")
    ov = " OVERRIDING SYSTEM VALUE" if override else ""
    w(f"INSERT INTO {table} ({', '.join(cols)}){ov} VALUES")
    w(",\n".join("    (" + ", ".join(q(v) for v in r) + ")" for r in rows) + ";")
    w("")


insert("referees", ["referee_id", "full_name", "phone", "email", "qualification"],
       [(i, name, None, None, "международная категория") for name, i in ref_ids.items()],
       "Судьи турнира: контакты в открытом наборе отсутствуют")
insert("tournaments", ["tournament_id", "organizer_id", "name", "sport", "format", "start_date", "end_date",
                       "registration_open", "status"],
       [(t["id"], ORGANIZER_ID, f"Кубок Америки 2024, группа {letter}", "футбол", "round_robin",
         t["start"].isoformat(), t["end"].isoformat(), False, "finished") for letter, t in tourn.items()],
       "Группы турнира как отдельные турниры с круговой системой")
prow = []
for team in sorted(squad, key=lambda t: team_ids[t]):
    for pid in sorted(squad[team], key=lambda p: player_ids[p]):
        r = squad[team][pid]
        prow.append((player_ids[pid], r["name"], None, r["pos"]))
insert("players", ["player_id", "full_name", "birth_date", "position"], prow,
       "Игроки заявленных составов: дата рождения в открытом наборе отсутствует")
insert("teams", ["team_id", "captain_player_id", "name", "city"],
       [(team_ids[t], captain[t], TEAM_RU[t], None) for t in sorted(team_ids, key=team_ids.get)],
       "Сборные; капитан назначен условно (наибольшее число выходов в стартовом составе)")
first_match = {t: min(kickoff(m) for m in matches if t in (m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]))
               for t in team_ids}
insert("applications", ["application_id", "tournament_id", "team_id", "submitted_at", "status"],
       [(app_ids[t], tourn[group_of[t]]["id"], team_ids[t],
         (first_match[t] - dt.timedelta(days=30)).astimezone(MSK).strftime("%Y-%m-%d %H:%M+03"), "approved")
        for t in sorted(team_ids, key=team_ids.get)],
       "Заявки сборных на свои группы")
insert("roster_entries", ["application_id", "player_id", "shirt_number"],
       [(app_ids[t], player_ids[p], squad[t][p]["jersey"]) for t in sorted(squad, key=lambda t: team_ids[t])
        for p in sorted(squad[t], key=lambda p: player_ids[p])],
       "Составы заявок с игровыми номерами", override=False)

mrow, mid_map = [], {}
for i, m in enumerate(matches):
    mid = ID["match"] + i + 1
    mid_map[m["match_id"]] = mid
    h, a = m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]
    mrow.append((mid, tourn[group_of[h]]["id"], ref_ids[m["referee"]["name"]], team_ids[h], team_ids[a],
                 kickoff(m).strftime("%Y-%m-%d %H:%M+00"), m["stadium"]["name"].replace("''", "'"),
                 m["match_week"], "confirmed"))
insert("matches", ["match_id", "tournament_id", "referee_id", "home_team_id", "away_team_id", "scheduled_at",
                   "venue", "round_no", "status"], mrow, "Матчи группового этапа (время начала в UTC)")
insert("protocols", ["protocol_id", "match_id", "home_score", "away_score", "status", "filled_at"],
       [(mid_map[m["match_id"]] - ID["match"] + ID["protocol"], mid_map[m["match_id"]], m["home_score"],
         m["away_score"], "approved", (kickoff(m) + dt.timedelta(hours=3)).strftime("%Y-%m-%d %H:%M+00"))
        for m in matches], "Утверждённые протоколы со счётом матча")

# --- события ------------------------------------------------------------------
erow = []
stats = collections.defaultdict(lambda: collections.Counter())
for m in matches:
    prot = mid_map[m["match_id"]] - ID["match"] + ID["protocol"]
    for e in load(os.path.join(SRC, "events_min", f"{m['match_id']}.json")):
        t = e["type"]["name"]
        p = e.get("player") or {}
        if t == "Shot":
            pen = e["shot"]["type"]["name"] == "Penalty"
            erow.append((prot, player_ids[p["id"]], "goal", e["minute"], "пенальти" if pen else None))
        elif t == "Own Goal Against":
            erow.append((prot, player_ids[p["id"]], "own_goal", e["minute"], "автогол"))
        elif t == "Pass":
            erow.append((prot, player_ids[p["id"]], "assist", e["minute"], None))
        elif t in ("Bad Behaviour", "Foul Committed"):
            card = (e.get("bad_behaviour") or e.get("foul_committed"))["card"]["name"]
            kind = "yellow_card" if card == "Yellow Card" else "red_card"
            erow.append((prot, player_ids[p["id"]], kind, e["minute"],
                         "вторая жёлтая карточка" if card == "Second Yellow" else None))
        elif t == "Substitution":
            rep = e["substitution"]["replacement"]
            erow.append((prot, player_ids[rep["id"]], "substitution", e["minute"], f"вышел вместо: {p['name']}"))
erow.sort(key=lambda r: (r[0], r[3]))
insert("match_events", ["protocol_id", "player_id", "event_type", "minute", "comment"], erow,
       "События: голы, автоголы, голевые передачи, карточки, замены", override=False)
insert("protocol_confirmations", ["protocol_id", "team_id", "decision", "decided_at"],
       [(mid_map[m["match_id"]] - ID["match"] + ID["protocol"], team_ids[side], "confirmed",
         (kickoff(m) + dt.timedelta(hours=20)).strftime("%Y-%m-%d %H:%M+00"))
        for m in matches for side in (m["home_team"]["home_team_name"], m["away_team"]["away_team_name"])],
       "Подтверждения протоколов обеими командами", override=False)

w("-- Турнирная таблица и статистика игроков рассчитываются по утверждённым")
w("-- протоколам тем же правилом, что и процедура sp_recalc_tournament_stats.")
w("INSERT INTO standings (application_id, won, drawn, lost, goals_for, goals_against)")
w("SELECT a.application_id,")
w("       COUNT(*) FILTER (WHERE r.gf > r.ga), COUNT(*) FILTER (WHERE r.gf = r.ga),")
w("       COUNT(*) FILTER (WHERE r.gf < r.ga), COALESCE(SUM(r.gf), 0), COALESCE(SUM(r.ga), 0)")
w("FROM applications a")
w("JOIN LATERAL (")
w("    SELECT CASE WHEN a.team_id = m.home_team_id THEN p.home_score ELSE p.away_score END AS gf,")
w("           CASE WHEN a.team_id = m.home_team_id THEN p.away_score ELSE p.home_score END AS ga")
w("    FROM matches m JOIN protocols p ON p.match_id = m.match_id AND p.status = 'approved'")
w("    WHERE m.tournament_id = a.tournament_id AND a.team_id IN (m.home_team_id, m.away_team_id)) r ON TRUE")
w(f"WHERE a.tournament_id > {ID['tournament']}")
w("GROUP BY a.application_id;")
w("")
w("INSERT INTO player_stats (application_id, player_id, matches_played, goals, assists, yellow_cards, red_cards)")
w("SELECT re.application_id, re.player_id,")
w("       (SELECT COUNT(*) FROM matches m JOIN protocols p ON p.match_id = m.match_id AND p.status = 'approved'")
w("        WHERE m.tournament_id = a.tournament_id AND a.team_id IN (m.home_team_id, m.away_team_id)),")
w("       COUNT(e.event_id) FILTER (WHERE e.event_type = 'goal'),")
w("       COUNT(e.event_id) FILTER (WHERE e.event_type = 'assist'),")
w("       COUNT(e.event_id) FILTER (WHERE e.event_type = 'yellow_card'),")
w("       COUNT(e.event_id) FILTER (WHERE e.event_type = 'red_card')")
w("FROM roster_entries re")
w("JOIN applications a ON a.application_id = re.application_id")
w("LEFT JOIN match_events e ON e.player_id = re.player_id")
w(f"WHERE a.tournament_id > {ID['tournament']}")
w("GROUP BY re.application_id, re.player_id, a.tournament_id, a.team_id;")
w("")
w("-- Счётчики IDENTITY переводятся за максимальные значения загруженных строк.")
w("DO $$")
w("DECLARE r RECORD;")
w("BEGIN")
w("    FOR r IN SELECT * FROM (VALUES ('referees', 'referee_id'), ('tournaments', 'tournament_id'),")
w("                                   ('players', 'player_id'), ('teams', 'team_id'),")
w("                                   ('applications', 'application_id'), ('matches', 'match_id'),")
w("                                   ('protocols', 'protocol_id')) AS t(tbl, col) LOOP")
w("        EXECUTE format('SELECT setval(pg_get_serial_sequence(%L, %L), (SELECT max(%I) FROM %I))',")
w("                       r.tbl, r.col, r.col, r.tbl);")
w("    END LOOP;")
w("END $$;")
w("")
w("COMMIT;")
with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
counts = {"referees": len(ref_ids), "tournaments": len(tourn), "players": len(prow), "teams": len(team_ids),
          "applications": len(app_ids), "matches": len(mrow), "events": len(erow)}
sys.stdout.reconfigure(encoding="utf-8")
print("written", OUT, counts)
print("groups:", {k: sorted(TEAM_RU[t] for t in g) for k, g in zip(letters, groups)})
