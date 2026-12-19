-- Проверка объёма и смысловой согласованности тестовых данных (ПР № 7).
-- Запуск после 02_insert_data.sql. Каждая проверка согласованности должна вернуть 0 нарушений.

\echo '== Объём данных по таблицам'
SELECT 'organizers' AS table_name, COUNT(*) AS rows FROM organizers
UNION ALL SELECT 'referees', COUNT(*) FROM referees
UNION ALL SELECT 'tournaments', COUNT(*) FROM tournaments
UNION ALL SELECT 'players', COUNT(*) FROM players
UNION ALL SELECT 'teams', COUNT(*) FROM teams
UNION ALL SELECT 'applications', COUNT(*) FROM applications
UNION ALL SELECT 'roster_entries', COUNT(*) FROM roster_entries
UNION ALL SELECT 'matches', COUNT(*) FROM matches
UNION ALL SELECT 'protocols', COUNT(*) FROM protocols
UNION ALL SELECT 'match_events', COUNT(*) FROM match_events
UNION ALL SELECT 'protocol_confirmations', COUNT(*) FROM protocol_confirmations
UNION ALL SELECT 'standings', COUNT(*) FROM standings
UNION ALL SELECT 'player_stats', COUNT(*) FROM player_stats;

\echo '== Распределение состояний'
SELECT 'tournaments' AS entity, status, COUNT(*) FROM tournaments GROUP BY status
UNION ALL SELECT 'applications', status, COUNT(*) FROM applications GROUP BY status
UNION ALL SELECT 'matches', status, COUNT(*) FROM matches GROUP BY status
UNION ALL SELECT 'protocols', status, COUNT(*) FROM protocols GROUP BY status
ORDER BY 1, 2;

\echo '== C1 число голов в событиях совпадает со счётом протокола (автогол засчитывается сопернику)'
SELECT COUNT(*) AS violations
FROM protocols p
JOIN matches m ON m.match_id = p.match_id
WHERE p.home_score <> (SELECT COUNT(*) FROM match_events e
                       JOIN roster_entries re ON re.player_id = e.player_id
                       JOIN applications a ON a.application_id = re.application_id
                       WHERE e.protocol_id = p.protocol_id AND a.tournament_id = m.tournament_id
                         AND ((e.event_type = 'goal' AND a.team_id = m.home_team_id)
                              OR (e.event_type = 'own_goal' AND a.team_id = m.away_team_id)))
   OR p.away_score <> (SELECT COUNT(*) FROM match_events e
                       JOIN roster_entries re ON re.player_id = e.player_id
                       JOIN applications a ON a.application_id = re.application_id
                       WHERE e.protocol_id = p.protocol_id AND a.tournament_id = m.tournament_id
                         AND ((e.event_type = 'goal' AND a.team_id = m.away_team_id)
                              OR (e.event_type = 'own_goal' AND a.team_id = m.home_team_id)));

\echo '== C2 событие только для игрока из состава одной из команд матча'
SELECT COUNT(*) AS violations
FROM match_events e
JOIN protocols p ON p.protocol_id = e.protocol_id
JOIN matches m   ON m.match_id = p.match_id
WHERE NOT EXISTS (SELECT 1 FROM roster_entries re
                  JOIN applications a ON a.application_id = re.application_id
                  WHERE re.player_id = e.player_id
                    AND a.tournament_id = m.tournament_id
                    AND a.team_id IN (m.home_team_id, m.away_team_id));

\echo '== C3 игрок не заявлен за две команды одного турнира (бизнес-правило 4)'
SELECT COUNT(*) AS violations
FROM (SELECT a.tournament_id, re.player_id
      FROM roster_entries re JOIN applications a ON a.application_id = re.application_id
      GROUP BY a.tournament_id, re.player_id HAVING COUNT(DISTINCT a.team_id) > 1) x;

\echo '== C4 утверждённый протокол подтверждён обеими командами, оспоренный имеет спор'
SELECT COUNT(*) AS violations
FROM protocols p
WHERE (p.status = 'approved' AND (SELECT COUNT(*) FROM protocol_confirmations c
                                  WHERE c.protocol_id = p.protocol_id AND c.decision = 'confirmed') <> 2)
   OR (p.status = 'disputed' AND NOT EXISTS (SELECT 1 FROM protocol_confirmations c
                                             WHERE c.protocol_id = p.protocol_id AND c.decision = 'disputed'));

\echo '== C5 статус матча согласован со статусом протокола'
SELECT COUNT(*) AS violations
FROM matches m LEFT JOIN protocols p ON p.match_id = m.match_id
WHERE (m.status = 'confirmed'    AND p.status IS DISTINCT FROM 'approved')
   OR (m.status = 'under_review' AND p.status IS DISTINCT FROM 'disputed')
   OR (m.status = 'played'       AND p.status IS DISTINCT FROM 'sent')
   OR (m.status IN ('postponed', 'cancelled') AND p.protocol_id IS NOT NULL);

\echo '== C6 турнирная таблица совпадает с пересчётом по утверждённым протоколам'
WITH results AS (
    SELECT a.application_id,
           CASE WHEN a.team_id = m.home_team_id THEN p.home_score ELSE p.away_score END AS gf,
           CASE WHEN a.team_id = m.home_team_id THEN p.away_score ELSE p.home_score END AS ga
    FROM protocols p
    JOIN matches m      ON m.match_id = p.match_id
    JOIN applications a ON a.tournament_id = m.tournament_id AND a.team_id IN (m.home_team_id, m.away_team_id)
    WHERE p.status = 'approved'
), calc AS (
    SELECT application_id,
           COUNT(*) FILTER (WHERE gf > ga) AS won, COUNT(*) FILTER (WHERE gf = ga) AS drawn,
           COUNT(*) FILTER (WHERE gf < ga) AS lost, SUM(gf) AS gf, SUM(ga) AS ga
    FROM results GROUP BY application_id
)
SELECT COUNT(*) AS violations
FROM standings s FULL JOIN calc c ON c.application_id = s.application_id
WHERE (s.won, s.drawn, s.lost, s.goals_for, s.goals_against)
      IS DISTINCT FROM (c.won::smallint, c.drawn::smallint, c.lost::smallint, c.gf::smallint, c.ga::smallint);

\echo '== C7 даты матчей лежат в пределах сроков турнира'
SELECT COUNT(*) AS violations
FROM matches m JOIN tournaments t ON t.tournament_id = m.tournament_id
WHERE (m.scheduled_at AT TIME ZONE 'Europe/Moscow')::date NOT BETWEEN t.start_date AND t.end_date;
