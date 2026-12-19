-- =====================================================================
-- ЛигаСпорт: пользовательские функции (ПР № 8)
-- Выполняется после 01_create_tables.sql и 02_insert_data.sql.
-- Повторный запуск безопасен: CREATE OR REPLACE.
-- =====================================================================

-- ---------------------------------------------------------------------
-- Функции определения текущего пользователя.
-- Назначение: сопоставить учётную запись СУБД (session_user) с участником
--   системы через столбец db_login. Используются процедурами (ПР № 8)
--   и политиками построчного доступа (ПР № 9).
-- Требование: раздел «Пользователи и роли» ТЗ, FR-02, FR-06, FR-07, FR-11.
-- Результат: идентификатор организатора, судьи или команды капитана либо NULL,
--   если текущая учётная запись не связана с участником этой категории.
-- SECURITY DEFINER нужен, чтобы функция могла прочитать db_login,
--   даже если у вызывающей роли нет права чтения этого столбца.
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION fn_my_organizer_id()
RETURNS INTEGER
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT organizer_id FROM organizers WHERE db_login = session_user;
$$;

CREATE OR REPLACE FUNCTION fn_my_referee_id()
RETURNS INTEGER
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT referee_id FROM referees WHERE db_login = session_user;
$$;

CREATE OR REPLACE FUNCTION fn_my_team_id()
RETURNS INTEGER
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT t.team_id
    FROM teams t
    JOIN players p ON p.player_id = t.captain_player_id
    WHERE p.db_login = session_user;
$$;

-- ---------------------------------------------------------------------
-- fn_team_points: скалярная функция.
-- Назначение: рассчитать число очков команды в турнире по её заявке.
-- Требование: FR-08 (турнирная таблица), FR-12 (итоговый отчёт).
-- Правило начисления (3 очка за победу, 1 за ничью, 0 за поражение)
--   задано только здесь; все остальные объекты используют эту функцию.
-- Параметр: p_application_id — заявка команды на турнир.
-- Результат: число очков; 0, если команда ещё не сыграла утверждённых матчей;
--   ошибка, если заявка не существует.
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION fn_team_points(p_application_id INTEGER)
RETURNS INTEGER
LANGUAGE plpgsql STABLE
AS $$
DECLARE
    v_points INTEGER;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM applications WHERE application_id = p_application_id) THEN
        RAISE EXCEPTION 'Заявка % не найдена', p_application_id
            USING ERRCODE = 'no_data_found';
    END IF;

    SELECT s.won * 3 + s.drawn
    INTO v_points
    FROM standings s
    WHERE s.application_id = p_application_id;

    RETURN COALESCE(v_points, 0);
END;
$$;

-- ---------------------------------------------------------------------
-- fn_tournament_table: табличная функция.
-- Назначение: сформировать турнирную таблицу с местами.
-- Требование: FR-08, FR-12; бизнес-правило 3 (ПР № 1): учитываются только
--   утверждённые протоколы, поскольку таблица standings пересчитывается
--   процедурой sp_recalc_tournament_stats только по ним.
-- Параметр: p_tournament_id — турнир.
-- Результат: строка на каждую одобренную заявку; порядок мест: очки,
--   разница мячей, забитые мячи. Ошибка, если турнир не существует.
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION fn_tournament_table(p_tournament_id INTEGER)
RETURNS TABLE (
    place         BIGINT,
    team_id       INTEGER,
    team          VARCHAR,
    played        INTEGER,
    won           INTEGER,
    drawn         INTEGER,
    lost          INTEGER,
    goals_for     INTEGER,
    goals_against INTEGER,
    goal_diff     INTEGER,
    points        INTEGER
)
LANGUAGE plpgsql STABLE
AS $$
#variable_conflict use_column
BEGIN
    IF NOT EXISTS (SELECT 1 FROM tournaments t WHERE t.tournament_id = p_tournament_id) THEN
        RAISE EXCEPTION 'Турнир % не найден', p_tournament_id
            USING ERRCODE = 'no_data_found';
    END IF;

    RETURN QUERY
    WITH rows AS (
        SELECT a.team_id,
               tm.name                                   AS team,
               COALESCE(s.won, 0)::int                   AS won,
               COALESCE(s.drawn, 0)::int                 AS drawn,
               COALESCE(s.lost, 0)::int                  AS lost,
               COALESCE(s.goals_for, 0)::int             AS gf,
               COALESCE(s.goals_against, 0)::int         AS ga,
               fn_team_points(a.application_id)          AS points
        FROM applications a
        JOIN teams tm         ON tm.team_id = a.team_id
        LEFT JOIN standings s ON s.application_id = a.application_id
        WHERE a.tournament_id = p_tournament_id
          AND a.status = 'approved'
    )
    SELECT RANK() OVER (ORDER BY r.points DESC, r.gf - r.ga DESC, r.gf DESC),
           r.team_id, r.team,
           r.won + r.drawn + r.lost,
           r.won, r.drawn, r.lost, r.gf, r.ga, r.gf - r.ga, r.points
    FROM rows r
    ORDER BY 1, r.team;
END;
$$;
