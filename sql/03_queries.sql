-- =====================================================================
-- ЛигаСпорт: прикладные SQL-запросы (ПР № 7)
-- Выполняется после 01_create_tables.sql и 02_insert_data.sql.
-- Значения, которые в приложении будут передаваться из интерфейса,
-- помечены комментарием «параметр».
-- =====================================================================

-- Запрос 1. FR-02.
-- Получить турниры, в которые капитан может подать заявку: приём заявок открыт
-- и турнир ещё не начался. Показать организатора и число уже поданных заявок.
-- Конструкции: WHERE (логическое условие, сравнение дат), LEFT JOIN, COUNT FILTER, ORDER BY.
-- Ожидаемый результат: зимний кубок по мини-футболу, 2 поданные заявки.
SELECT t.name                                              AS tournament,
       t.sport,
       t.start_date,
       o.full_name                                         AS organizer,
       COUNT(a.application_id) FILTER (WHERE a.status <> 'draft') AS submitted_applications
FROM tournaments t
JOIN organizers o ON o.organizer_id = t.organizer_id
LEFT JOIN applications a ON a.tournament_id = t.tournament_id
WHERE t.registration_open
  AND t.status = 'registration'
  AND t.start_date > DATE '2026-11-28'          -- параметр: текущая дата
GROUP BY t.tournament_id, o.full_name
ORDER BY t.start_date;

-- Запрос 2. FR-04, FR-05.
-- Получить календарь матчей турнира с названиями команд-соперников, судьёй и площадкой
-- в порядке проведения.
-- Конструкции: соединение четырёх таблиц (matches, teams дважды, referees), WHERE, ORDER BY по двум столбцам.
-- Ожидаемый результат: 10 матчей осеннего кубка, упорядоченных по туру и времени.
SELECT m.round_no,
       to_char(m.scheduled_at AT TIME ZONE 'Europe/Moscow', 'DD.MM.YYYY HH24:MI') AS starts_at,
       h.name      AS home_team,
       g.name      AS away_team,
       m.venue,
       r.full_name AS referee,
       m.status
FROM matches m
JOIN teams h    ON h.team_id = m.home_team_id
JOIN teams g    ON g.team_id = m.away_team_id
JOIN referees r ON r.referee_id = m.referee_id
WHERE m.tournament_id = 2                        -- параметр: турнир
ORDER BY m.round_no, m.scheduled_at;

-- Запрос 3. FR-10.
-- Получить матчи, время которых уже наступило, но протокол которых не утверждён:
-- протокол отсутствует, не заполнен до конца, ожидает подтверждения или оспорен.
-- Конструкции: LEFT JOIN, проверка IS NULL, IN, CASE, ORDER BY.
-- Ожидаемый результат: 3 матча осеннего кубка (оспоренный, отправленный, черновик).
SELECT m.match_id,
       to_char(m.scheduled_at AT TIME ZONE 'Europe/Moscow', 'DD.MM.YYYY HH24:MI') AS starts_at,
       h.name || ' – ' || g.name AS pair,
       r.full_name               AS referee,
       CASE
           WHEN p.protocol_id IS NULL  THEN 'протокол не создан'
           WHEN p.status = 'draft'     THEN 'протокол заполняется'
           WHEN p.status = 'sent'      THEN 'ожидает подтверждения команд'
           WHEN p.status = 'disputed'  THEN 'протокол оспорен'
       END AS protocol_state
FROM matches m
JOIN teams h    ON h.team_id = m.home_team_id
JOIN teams g    ON g.team_id = m.away_team_id
JOIN referees r ON r.referee_id = m.referee_id
LEFT JOIN protocols p ON p.match_id = m.match_id
WHERE m.scheduled_at <= TIMESTAMPTZ '2026-11-28 18:00+03'   -- параметр: текущий момент
  AND m.status NOT IN ('postponed', 'cancelled')
  AND (p.protocol_id IS NULL OR p.status IN ('draft', 'sent', 'disputed'))
ORDER BY m.scheduled_at;

-- Запрос 4. FR-08.
-- Сформировать турнирную таблицу: место, игры, победы, ничьи, поражения, мячи и очки
-- (3 очка за победу, 1 за ничью). При равенстве очков выше команда с лучшей разницей мячей,
-- затем с большим числом забитых.
-- Конструкции: соединение трёх таблиц, вычисляемые столбцы, оконная функция RANK, ORDER BY.
-- Ожидаемый результат: 5 команд осеннего кубка, «Северный ветер» на первом месте.
SELECT RANK() OVER (ORDER BY s.won * 3 + s.drawn DESC,
                             s.goals_for - s.goals_against DESC,
                             s.goals_for DESC)          AS place,
       t.name                                           AS team,
       s.won + s.drawn + s.lost                         AS played,
       s.won, s.drawn, s.lost,
       s.goals_for || ':' || s.goals_against            AS goals,
       s.goals_for - s.goals_against                    AS goal_diff,
       s.won * 3 + s.drawn                              AS points
FROM standings s
JOIN applications a ON a.application_id = s.application_id
JOIN teams t        ON t.team_id = a.team_id
WHERE a.tournament_id = 2                        -- параметр: турнир
ORDER BY place, team;

-- Запрос 5. FR-09, FR-12.
-- Получить пятёрку лучших бомбардиров турнира по утверждённым протоколам
-- с указанием команды и числа результативных передач.
-- Конструкции: соединение пяти таблиц, WHERE, GROUP BY, COUNT FILTER, ORDER BY, LIMIT.
-- Ожидаемый результат: 5 игроков с наибольшим числом голов в весенней лиге.
SELECT pl.full_name                                       AS player,
       tm.name                                            AS team,
       COUNT(*) FILTER (WHERE e.event_type = 'goal')      AS goals,
       COUNT(*) FILTER (WHERE e.event_type = 'assist')    AS assists
FROM match_events e
JOIN protocols p       ON p.protocol_id = e.protocol_id
JOIN matches m         ON m.match_id = p.match_id
JOIN players pl        ON pl.player_id = e.player_id
JOIN roster_entries re ON re.player_id = e.player_id
JOIN applications a    ON a.application_id = re.application_id
                      AND a.tournament_id = m.tournament_id
                      AND a.team_id IN (m.home_team_id, m.away_team_id)
JOIN teams tm          ON tm.team_id = a.team_id
WHERE m.tournament_id = 1                        -- параметр: турнир
  AND p.status = 'approved'
  AND e.event_type IN ('goal', 'assist')
GROUP BY pl.player_id, pl.full_name, tm.name
HAVING COUNT(*) FILTER (WHERE e.event_type = 'goal') > 0
ORDER BY goals DESC, assists DESC, player
LIMIT 5;

-- Запрос 6. FR-09; правило дисквалификации лиги.
-- Получить игроков, получивших в турнире две и более жёлтые карточки или удаление:
-- такие игроки пропускают следующий матч. Учитываются только утверждённые протоколы.
-- Конструкции: соединение таблиц, WHERE до группировки, GROUP BY, HAVING после группировки.
-- Ожидаемый результат: игроки осеннего кубка, набравшие карточки на дисквалификацию.
SELECT tm.name                                           AS team,
       pl.full_name                                      AS player,
       COUNT(*) FILTER (WHERE e.event_type = 'yellow_card') AS yellow_cards,
       COUNT(*) FILTER (WHERE e.event_type = 'red_card')    AS red_cards
FROM match_events e
JOIN protocols p       ON p.protocol_id = e.protocol_id
JOIN matches m         ON m.match_id = p.match_id
JOIN players pl        ON pl.player_id = e.player_id
JOIN roster_entries re ON re.player_id = e.player_id
JOIN applications a    ON a.application_id = re.application_id
                      AND a.tournament_id = m.tournament_id
                      AND a.team_id IN (m.home_team_id, m.away_team_id)
JOIN teams tm          ON tm.team_id = a.team_id
WHERE m.tournament_id = 2                        -- параметр: турнир
  AND p.status = 'approved'
  AND e.event_type IN ('yellow_card', 'red_card')
GROUP BY tm.name, pl.player_id, pl.full_name
HAVING COUNT(*) FILTER (WHERE e.event_type = 'yellow_card') >= 2
    OR COUNT(*) FILTER (WHERE e.event_type = 'red_card') >= 1
ORDER BY team, player;

-- Запрос 7. FR-05.
-- Получить нагрузку судей: число назначенных матчей всего, сыгранных и предстоящих,
-- включая судей без назначений. Используется организатором при назначении судьи.
-- Конструкции: LEFT JOIN, GROUP BY, COUNT, COUNT FILTER, COALESCE, ORDER BY.
-- Ожидаемый результат: 5 судей, у судьи Семёновой 0 матчей.
SELECT r.full_name                                                       AS referee,
       r.qualification,
       COUNT(m.match_id)                                                 AS total_matches,
       COUNT(m.match_id) FILTER (WHERE m.status IN ('played', 'confirmed', 'under_review')) AS played,
       COUNT(m.match_id) FILTER (WHERE m.status IN ('scheduled', 'postponed'))              AS upcoming,
       COALESCE(to_char(MAX(m.scheduled_at) AT TIME ZONE 'Europe/Moscow', 'DD.MM.YYYY'), 'нет') AS last_match
FROM referees r
LEFT JOIN matches m ON m.referee_id = r.referee_id
GROUP BY r.referee_id, r.full_name, r.qualification
ORDER BY total_matches DESC, referee;

-- Запрос 8. FR-05; бизнес-правило 8 (ПР № 1).
-- Получить судей, свободных в заданное время: у судьи нет другого матча, начало которого
-- отстоит от заданного момента менее чем на 2 часа. Отменённые матчи не учитываются.
-- Конструкции: коррелированный подзапрос NOT EXISTS, арифметика интервалов, ORDER BY.
-- Ожидаемый результат: судьи, не занятые 05.12.2026 в 11:00 (судья Лебедев занят).
SELECT r.full_name AS referee,
       r.qualification
FROM referees r
WHERE NOT EXISTS (
          SELECT 1
          FROM matches m
          WHERE m.referee_id = r.referee_id
            AND m.status <> 'cancelled'
            AND m.scheduled_at > TIMESTAMPTZ '2026-12-05 11:00+03' - INTERVAL '2 hours'   -- параметр: время матча
            AND m.scheduled_at < TIMESTAMPTZ '2026-12-05 11:00+03' + INTERVAL '2 hours'
      )
ORDER BY r.qualification, r.full_name;

-- Запрос 9. FR-07.
-- Получить протоколы, ожидающие решения капитана конкретной команды: протокол отправлен
-- судьёй или оспорен соперником, команда участвует в матче и ещё не высказала решение.
-- Конструкции: соединение таблиц, IN, NOT EXISTS с коррелированным подзапросом.
-- Ожидаемый результат: для команды «Атлант» (team_id = 4) один протокол матча 4-го тура.
SELECT p.protocol_id,
       to_char(m.scheduled_at AT TIME ZONE 'Europe/Moscow', 'DD.MM.YYYY') AS match_date,
       h.name || ' ' || p.home_score || ':' || p.away_score || ' ' || g.name AS result,
       p.status
FROM protocols p
JOIN matches m ON m.match_id = p.match_id
JOIN teams h   ON h.team_id = m.home_team_id
JOIN teams g   ON g.team_id = m.away_team_id
WHERE p.status IN ('sent', 'disputed')
  AND 4 IN (m.home_team_id, m.away_team_id)      -- параметр: команда капитана
  AND NOT EXISTS (SELECT 1
                  FROM protocol_confirmations c
                  WHERE c.protocol_id = p.protocol_id
                    AND c.team_id = 4)           -- параметр: команда капитана
ORDER BY m.scheduled_at;

-- Запрос 10. FR-06; бизнес-правило 3 (ПР № 1).
-- Найти матчи, в которых результативность выше средней по турниру: число голов в
-- утверждённом протоколе больше среднего числа голов за матч этого турнира.
-- Конструкции: CTE (два именованных промежуточных набора), AVG, соединение CTE, ORDER BY.
-- Ожидаемый результат: самые результативные матчи весенней лиги и осеннего кубка.
WITH match_goals AS (
    SELECT m.tournament_id,
           m.match_id,
           p.home_score + p.away_score AS goals
    FROM matches m
    JOIN protocols p ON p.match_id = m.match_id
    WHERE p.status = 'approved'
),
tournament_avg AS (
    SELECT tournament_id,
           ROUND(AVG(goals), 2) AS avg_goals
    FROM match_goals
    GROUP BY tournament_id
)
SELECT t.name                        AS tournament,
       h.name || ' – ' || g.name     AS pair,
       mg.goals,
       ta.avg_goals
FROM match_goals mg
JOIN tournament_avg ta ON ta.tournament_id = mg.tournament_id
JOIN tournaments t     ON t.tournament_id = mg.tournament_id
JOIN matches m         ON m.match_id = mg.match_id
JOIN teams h           ON h.team_id = m.home_team_id
JOIN teams g           ON g.team_id = m.away_team_id
WHERE mg.goals > ta.avg_goals
ORDER BY t.name, mg.goals DESC;

-- Запрос 11. FR-03.
-- Получить заявленный состав команды на турнир: игровой номер, игрок, амплуа,
-- возраст на дату начала турнира и отметку капитана; проверить, что все игроки
-- достигли 16 лет к началу турнира.
-- Конструкции: соединение пяти таблиц, функции дат AGE и EXTRACT, CASE, ORDER BY.
-- Ожидаемый результат: 7 игроков команды «Атлант» в зимнем кубке, включая нового игрока.
SELECT re.shirt_number,
       pl.full_name                                            AS player,
       COALESCE(pl.position, 'не указано')                     AS position,
       EXTRACT(YEAR FROM AGE(t.start_date, pl.birth_date))::int AS age_at_start,
       CASE WHEN tm.captain_player_id = pl.player_id THEN 'капитан' ELSE '' END AS role,
       CASE WHEN AGE(t.start_date, pl.birth_date) >= INTERVAL '16 years'
            THEN 'допущен' ELSE 'младше 16 лет' END            AS admission
FROM roster_entries re
JOIN applications a ON a.application_id = re.application_id
JOIN tournaments t  ON t.tournament_id = a.tournament_id
JOIN teams tm       ON tm.team_id = a.team_id
JOIN players pl     ON pl.player_id = re.player_id
WHERE a.tournament_id = 3                        -- параметр: турнир
  AND a.team_id = 4                              -- параметр: команда
ORDER BY re.shirt_number;

-- Запрос 12. FR-12.
-- Сформировать сводный итоговый отчёт по каждому турниру, где сыграны матчи:
-- число команд, сыграно и запланировано матчей, забито голов, среднее число голов за матч,
-- карточки, лучший бомбардир и победитель (лидер) турнирной таблицы.
-- Конструкции: несколько CTE, GROUP BY, агрегаты COUNT/SUM/AVG, оконная функция ROW_NUMBER,
-- LEFT JOIN, фильтрация, сортировка. Это наиболее сложный запрос набора.
-- Ожидаемый результат: две строки (весенняя лига и осенний кубок).
WITH match_summary AS (
    SELECT m.tournament_id,
           COUNT(*)                                            AS total_matches,
           COUNT(*) FILTER (WHERE p.status = 'approved')       AS approved_matches,
           SUM(p.home_score + p.away_score) FILTER (WHERE p.status = 'approved') AS goals,
           ROUND(AVG(p.home_score + p.away_score) FILTER (WHERE p.status = 'approved'), 2) AS avg_goals
    FROM matches m
    LEFT JOIN protocols p ON p.match_id = m.match_id
    GROUP BY m.tournament_id
),
card_summary AS (
    SELECT m.tournament_id,
           COUNT(*) FILTER (WHERE e.event_type = 'yellow_card') AS yellow_cards,
           COUNT(*) FILTER (WHERE e.event_type = 'red_card')    AS red_cards
    FROM match_events e
    JOIN protocols p ON p.protocol_id = e.protocol_id AND p.status = 'approved'
    JOIN matches m   ON m.match_id = p.match_id
    GROUP BY m.tournament_id
),
scorers AS (
    SELECT a.tournament_id,
           pl.full_name,
           ps.goals,
           ROW_NUMBER() OVER (PARTITION BY a.tournament_id ORDER BY ps.goals DESC, ps.assists DESC, pl.full_name) AS rn
    FROM player_stats ps
    JOIN applications a ON a.application_id = ps.application_id
    JOIN players pl     ON pl.player_id = ps.player_id
),
leaders AS (
    SELECT a.tournament_id,
           tm.name,
           s.won * 3 + s.drawn AS points,
           ROW_NUMBER() OVER (PARTITION BY a.tournament_id
                              ORDER BY s.won * 3 + s.drawn DESC, s.goals_for - s.goals_against DESC, s.goals_for DESC) AS rn
    FROM standings s
    JOIN applications a ON a.application_id = s.application_id
    JOIN teams tm       ON tm.team_id = a.team_id
)
SELECT t.name                                                    AS tournament,
       t.status,
       (SELECT COUNT(*) FROM applications a
        WHERE a.tournament_id = t.tournament_id AND a.status = 'approved') AS teams,
       ms.approved_matches || ' из ' || ms.total_matches         AS matches_counted,
       ms.goals,
       ms.avg_goals,
       cs.yellow_cards,
       cs.red_cards,
       sc.full_name || ' (' || sc.goals || ')'                   AS top_scorer,
       ld.name || ' (' || ld.points || ' очк.)'                  AS leader
FROM tournaments t
JOIN match_summary ms   ON ms.tournament_id = t.tournament_id
LEFT JOIN card_summary cs ON cs.tournament_id = t.tournament_id
LEFT JOIN scorers sc    ON sc.tournament_id = t.tournament_id AND sc.rn = 1
LEFT JOIN leaders ld    ON ld.tournament_id = t.tournament_id AND ld.rn = 1
WHERE ms.approved_matches > 0
ORDER BY t.start_date;
