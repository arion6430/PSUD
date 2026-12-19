-- =====================================================================
-- ЛигаСпорт: хранимые процедуры (ПР № 8)
-- Дополнение ПР № 13: sp_resolve_dispute (замечание предзащиты З-01).
-- Дополнение курсовой работы: автогол засчитывается сопернику (sp_send_protocol).
-- Выполняется после 04_functions.sql.
-- Все процедуры объявлены SECURITY DEFINER: они выполняются с правами
-- владельца базы, поэтому в ПР № 9 у прикладных ролей можно отозвать прямое
-- изменение таблиц и оставить только вызов процедур. Вызывающий определяется
-- по session_user функциями fn_my_*.
-- Процедура, вызванная командой CALL, выполняется в транзакции вызывающего:
-- при любой ошибке (RAISE или нарушение ограничения) все изменения,
-- выполненные этой командой CALL, отменяются целиком.
-- =====================================================================

-- ---------------------------------------------------------------------
-- sp_recalc_tournament_stats
-- Назначение: пересчитать турнирную таблицу и статистику игроков турнира.
-- Требование: FR-08, FR-09; бизнес-правило 3 (ПР № 1).
-- Параметр: p_tournament_id — турнир.
-- Изменение: строки standings и player_stats всех одобренных заявок турнира
--   заменяются значениями, вычисленными только по утверждённым протоколам.
-- Ошибочный сценарий: несуществующий турнир — ошибка, данные не меняются.
-- ---------------------------------------------------------------------

CREATE OR REPLACE PROCEDURE sp_recalc_tournament_stats(p_tournament_id INTEGER)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM tournaments WHERE tournament_id = p_tournament_id) THEN
        RAISE EXCEPTION 'Турнир % не найден', p_tournament_id USING ERRCODE = 'no_data_found';
    END IF;

    DELETE FROM standings
    WHERE application_id IN (SELECT application_id FROM applications WHERE tournament_id = p_tournament_id);

    INSERT INTO standings (application_id, won, drawn, lost, goals_for, goals_against)
    SELECT a.application_id,
           COUNT(r.gf) FILTER (WHERE r.gf > r.ga),
           COUNT(r.gf) FILTER (WHERE r.gf = r.ga),
           COUNT(r.gf) FILTER (WHERE r.gf < r.ga),
           COALESCE(SUM(r.gf), 0),
           COALESCE(SUM(r.ga), 0)
    FROM applications a
    LEFT JOIN LATERAL (
        SELECT CASE WHEN a.team_id = m.home_team_id THEN p.home_score ELSE p.away_score END AS gf,
               CASE WHEN a.team_id = m.home_team_id THEN p.away_score ELSE p.home_score END AS ga
        FROM matches m
        JOIN protocols p ON p.match_id = m.match_id AND p.status = 'approved'
        WHERE m.tournament_id = a.tournament_id
          AND a.team_id IN (m.home_team_id, m.away_team_id)
    ) r ON TRUE
    WHERE a.tournament_id = p_tournament_id
      AND a.status = 'approved'
    GROUP BY a.application_id;

    DELETE FROM player_stats
    WHERE application_id IN (SELECT application_id FROM applications WHERE tournament_id = p_tournament_id);

    INSERT INTO player_stats (application_id, player_id, matches_played, goals, assists, yellow_cards, red_cards)
    SELECT re.application_id,
           re.player_id,
           (SELECT COUNT(*)
            FROM matches m JOIN protocols p ON p.match_id = m.match_id AND p.status = 'approved'
            WHERE m.tournament_id = a.tournament_id
              AND a.team_id IN (m.home_team_id, m.away_team_id)),
           COUNT(e.event_id) FILTER (WHERE e.event_type = 'goal'),
           COUNT(e.event_id) FILTER (WHERE e.event_type = 'assist'),
           COUNT(e.event_id) FILTER (WHERE e.event_type = 'yellow_card'),
           COUNT(e.event_id) FILTER (WHERE e.event_type = 'red_card')
    FROM roster_entries re
    JOIN applications a ON a.application_id = re.application_id
    LEFT JOIN (match_events e
               JOIN protocols p ON p.protocol_id = e.protocol_id AND p.status = 'approved'
               JOIN matches m   ON m.match_id = p.match_id)
           ON e.player_id = re.player_id
          AND m.tournament_id = a.tournament_id
          AND a.team_id IN (m.home_team_id, m.away_team_id)
    WHERE a.tournament_id = p_tournament_id
      AND a.status = 'approved'
    GROUP BY re.application_id, re.player_id, a.tournament_id, a.team_id;
END;
$$;

-- ---------------------------------------------------------------------
-- sp_submit_application
-- Назначение: подать заявку команды капитана на турнир вместе с составом.
-- Требование: FR-02, FR-03; бизнес-правила 2 и 4 (ПР № 1).
-- Параметры: p_tournament_id — турнир; p_player_ids, p_shirt_numbers —
--   массивы игроков и их игровых номеров одинаковой длины (не менее 5);
--   p_application_id (OUT) — идентификатор поданной заявки.
-- Изменение: создаётся заявка в статусе submitted (или черновик команды
--   переводится в submitted) и записывается состав.
-- Ошибочные сценарии: вызывающий не капитан; приём заявок закрыт; заявка
--   уже подана или рассмотрена; некорректный состав; игрок уже заявлен
--   другой командой (проверяет триггер trg_roster_entries_check).
-- ---------------------------------------------------------------------

CREATE OR REPLACE PROCEDURE sp_submit_application(
    p_tournament_id  INTEGER,
    p_player_ids     INTEGER[],
    p_shirt_numbers  INTEGER[],
    INOUT p_application_id INTEGER DEFAULT NULL
)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_team    INTEGER := fn_my_team_id();
    v_status  VARCHAR;
    v_open    BOOLEAN;
    v_tstatus VARCHAR;
BEGIN
    IF v_team IS NULL THEN
        RAISE EXCEPTION 'Подать заявку может только капитан команды (пользователь %)', session_user
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    SELECT registration_open, status INTO v_open, v_tstatus
    FROM tournaments WHERE tournament_id = p_tournament_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Турнир % не найден', p_tournament_id USING ERRCODE = 'no_data_found';
    END IF;
    IF NOT v_open OR v_tstatus <> 'registration' THEN
        RAISE EXCEPTION 'Приём заявок на турнир % закрыт', p_tournament_id;
    END IF;

    IF p_player_ids IS NULL OR p_shirt_numbers IS NULL
       OR cardinality(p_player_ids) <> cardinality(p_shirt_numbers) THEN
        RAISE EXCEPTION 'Списки игроков и игровых номеров должны быть заданы и иметь одинаковую длину';
    END IF;
    IF cardinality(p_player_ids) < 5 THEN
        RAISE EXCEPTION 'В составе должно быть не менее 5 игроков, передано %', cardinality(p_player_ids);
    END IF;

    SELECT application_id, status INTO p_application_id, v_status
    FROM applications
    WHERE tournament_id = p_tournament_id AND team_id = v_team;

    IF FOUND AND v_status <> 'draft' THEN
        RAISE EXCEPTION 'Заявка команды на этот турнир уже существует в статусе %', v_status;
    END IF;

    IF p_application_id IS NULL THEN
        INSERT INTO applications (tournament_id, team_id, status)
        VALUES (p_tournament_id, v_team, 'draft')
        RETURNING application_id INTO p_application_id;
    ELSE
        DELETE FROM roster_entries WHERE application_id = p_application_id;
    END IF;

    INSERT INTO roster_entries (application_id, player_id, shirt_number)
    SELECT p_application_id, x.player_id, x.shirt_number
    FROM unnest(p_player_ids, p_shirt_numbers) AS x(player_id, shirt_number);

    UPDATE applications
    SET status = 'submitted', submitted_at = now()
    WHERE application_id = p_application_id;
END;
$$;

-- ---------------------------------------------------------------------
-- sp_send_protocol
-- Назначение: завершить заполнение протокола судьёй и отправить его
--   командам на подтверждение.
-- Требование: FR-06, FR-07; бизнес-правило 3 (ПР № 1).
-- Параметр: p_protocol_id — протокол.
-- Изменение: протокол переходит в sent, матч в played; прежние решения
--   команд (если протокол исправлялся после спора) удаляются.
-- Ошибочные сценарии: вызывающий не судья матча; протокол не черновик;
--   счёт не совпадает с числом голов в событиях протокола.
-- ---------------------------------------------------------------------

CREATE OR REPLACE PROCEDURE sp_send_protocol(p_protocol_id INTEGER)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_ref    INTEGER := fn_my_referee_id();
    v_p      protocols%ROWTYPE;
    v_m      matches%ROWTYPE;
    v_home   INTEGER;
    v_away   INTEGER;
BEGIN
    SELECT * INTO v_p FROM protocols WHERE protocol_id = p_protocol_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Протокол % не найден', p_protocol_id USING ERRCODE = 'no_data_found';
    END IF;
    SELECT * INTO v_m FROM matches WHERE match_id = v_p.match_id;

    IF v_ref IS NULL OR v_m.referee_id <> v_ref THEN
        RAISE EXCEPTION 'Отправить протокол может только судья, назначенный на матч %', v_m.match_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF v_p.status <> 'draft' THEN
        RAISE EXCEPTION 'Протокол % находится в статусе % и не может быть отправлен', p_protocol_id, v_p.status;
    END IF;

    -- гол засчитывается команде игрока, автогол (курсовая работа) — команде соперника
    SELECT COUNT(*) FILTER (WHERE (e.event_type = 'goal' AND a.team_id = v_m.home_team_id)
                               OR (e.event_type = 'own_goal' AND a.team_id = v_m.away_team_id)),
           COUNT(*) FILTER (WHERE (e.event_type = 'goal' AND a.team_id = v_m.away_team_id)
                               OR (e.event_type = 'own_goal' AND a.team_id = v_m.home_team_id))
    INTO v_home, v_away
    FROM match_events e
    JOIN roster_entries re ON re.player_id = e.player_id
    JOIN applications a    ON a.application_id = re.application_id AND a.tournament_id = v_m.tournament_id
    WHERE e.protocol_id = p_protocol_id
      AND e.event_type IN ('goal', 'own_goal')
      AND a.team_id IN (v_m.home_team_id, v_m.away_team_id);

    IF v_home <> v_p.home_score OR v_away <> v_p.away_score THEN
        RAISE EXCEPTION 'Счёт протокола %:% не совпадает с голами в событиях %:%',
            v_p.home_score, v_p.away_score, v_home, v_away;
    END IF;

    DELETE FROM protocol_confirmations WHERE protocol_id = p_protocol_id;
    UPDATE protocols SET status = 'sent', filled_at = now() WHERE protocol_id = p_protocol_id;
    UPDATE matches   SET status = 'played' WHERE match_id = v_m.match_id;
END;
$$;

-- ---------------------------------------------------------------------
-- sp_confirm_protocol
-- Назначение: зафиксировать решение капитана по протоколу матча своей команды.
-- Требование: FR-07, FR-08, FR-09; бизнес-правило 3 (ПР № 1).
-- Параметры: p_protocol_id — протокол; p_decision — 'confirmed' или
--   'disputed'; p_comment — обоснование (обязательно при споре).
-- Изменение: добавляется решение команды. При споре протокол переходит
--   в disputed, матч в under_review. Когда обе команды подтвердили,
--   протокол переходит в approved, матч в confirmed, турнирная таблица
--   и статистика пересчитываются.
-- Ошибочные сценарии: вызывающий не капитан команды-участницы; протокол
--   не ожидает подтверждения; команда уже приняла решение; спор без комментария.
-- ---------------------------------------------------------------------

CREATE OR REPLACE PROCEDURE sp_confirm_protocol(
    p_protocol_id INTEGER,
    p_decision    VARCHAR,
    p_comment     VARCHAR DEFAULT NULL
)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_team      INTEGER := fn_my_team_id();
    v_p         protocols%ROWTYPE;
    v_m         matches%ROWTYPE;
    v_confirmed INTEGER;
BEGIN
    SELECT * INTO v_p FROM protocols WHERE protocol_id = p_protocol_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Протокол % не найден', p_protocol_id USING ERRCODE = 'no_data_found';
    END IF;
    SELECT * INTO v_m FROM matches WHERE match_id = v_p.match_id;

    IF v_team IS NULL OR v_team NOT IN (v_m.home_team_id, v_m.away_team_id) THEN
        RAISE EXCEPTION 'Решение по протоколу % может принять только капитан команды-участницы матча', p_protocol_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF v_p.status <> 'sent' THEN
        RAISE EXCEPTION 'Протокол % находится в статусе % и не ожидает подтверждения', p_protocol_id, v_p.status;
    END IF;
    IF EXISTS (SELECT 1 FROM protocol_confirmations WHERE protocol_id = p_protocol_id AND team_id = v_team) THEN
        RAISE EXCEPTION 'Команда уже приняла решение по протоколу %', p_protocol_id;
    END IF;

    INSERT INTO protocol_confirmations (protocol_id, team_id, decision, comment)
    VALUES (p_protocol_id, v_team, p_decision, p_comment);

    IF p_decision = 'disputed' THEN
        UPDATE protocols SET status = 'disputed'     WHERE protocol_id = p_protocol_id;
        UPDATE matches   SET status = 'under_review' WHERE match_id = v_m.match_id;
        RETURN;
    END IF;

    SELECT COUNT(*) INTO v_confirmed
    FROM protocol_confirmations
    WHERE protocol_id = p_protocol_id AND decision = 'confirmed';

    IF v_confirmed = 2 THEN
        UPDATE protocols SET status = 'approved'  WHERE protocol_id = p_protocol_id;
        UPDATE matches   SET status = 'confirmed' WHERE match_id = v_m.match_id;
        CALL sp_recalc_tournament_stats(v_m.tournament_id);
    END IF;
END;
$$;

-- ---------------------------------------------------------------------
-- sp_reschedule_match
-- Назначение: перенести или отменить матч с указанием причины.
-- Требование: FR-11; бизнес-правила 6 и 8 (ПР № 1).
-- Параметры: p_match_id — матч; p_new_time — новое время (NULL — перенос
--   без новой даты); p_reason — причина; p_cancel — отменить матч.
-- Изменение: matches.scheduled_at, status, postpone_reason; изменение
--   фиксируется в журнале status_history триггером.
-- Ошибочные сценарии: вызывающий не организатор турнира; причина не указана;
--   матч уже сыгран или отменён; новое время вне сроков турнира; команда
--   или судья заняты (проверяет триггер trg_matches_schedule_check).
-- ---------------------------------------------------------------------

CREATE OR REPLACE PROCEDURE sp_reschedule_match(
    p_match_id INTEGER,
    p_new_time TIMESTAMPTZ,
    p_reason   TEXT,
    p_cancel   BOOLEAN DEFAULT FALSE
)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_m       matches%ROWTYPE;
    v_owner   INTEGER;
BEGIN
    SELECT * INTO v_m FROM matches WHERE match_id = p_match_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Матч % не найден', p_match_id USING ERRCODE = 'no_data_found';
    END IF;
    SELECT organizer_id INTO v_owner FROM tournaments WHERE tournament_id = v_m.tournament_id;

    IF fn_my_organizer_id() IS DISTINCT FROM v_owner THEN
        RAISE EXCEPTION 'Перенести матч % может только организатор его турнира', p_match_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF p_reason IS NULL OR btrim(p_reason) = '' THEN
        RAISE EXCEPTION 'Причина переноса или отмены обязательна';
    END IF;
    IF v_m.status NOT IN ('scheduled', 'postponed') THEN
        RAISE EXCEPTION 'Матч % в статусе % нельзя перенести или отменить', p_match_id, v_m.status;
    END IF;

    IF p_cancel THEN
        UPDATE matches SET status = 'cancelled', postpone_reason = p_reason WHERE match_id = p_match_id;
    ELSIF p_new_time IS NULL THEN
        UPDATE matches SET status = 'postponed', postpone_reason = p_reason WHERE match_id = p_match_id;
    ELSE
        UPDATE matches
        SET scheduled_at = p_new_time, status = 'scheduled', postpone_reason = p_reason
        WHERE match_id = p_match_id;
    END IF;
END;
$$;

-- ---------------------------------------------------------------------
-- sp_resolve_dispute (ПР № 13, замечание предзащиты З-01)
-- Назначение: решение организатора по оспоренному протоколу, действие
--   «Рассмотреть спор по протоколу матча» модели BPMN ПР № 3.
-- Требование: FR-07, FR-08; бизнес-правила 3 и 6 (ПР № 1).
-- Параметры: p_protocol_id — протокол; p_uphold — TRUE, если спор решён
--   в пользу зафиксированного результата; p_comment — обоснование решения.
-- Изменение: при p_uphold протокол переходит в approved, матч в confirmed,
--   таблица и статистика пересчитываются; иначе протокол возвращается
--   судье в draft для исправления, матч остаётся на рассмотрении.
--   Обоснование сохраняется в журнале статусов.
-- Ошибочные сценарии: вызывающий не организатор турнира; протокол
--   не оспорен; обоснование не указано.
-- ---------------------------------------------------------------------

CREATE OR REPLACE PROCEDURE sp_resolve_dispute(
    p_protocol_id INTEGER,
    p_uphold      BOOLEAN,
    p_comment     TEXT
)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_p     protocols%ROWTYPE;
    v_m     matches%ROWTYPE;
    v_owner INTEGER;
BEGIN
    SELECT * INTO v_p FROM protocols WHERE protocol_id = p_protocol_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Протокол % не найден', p_protocol_id USING ERRCODE = 'no_data_found';
    END IF;
    SELECT * INTO v_m FROM matches WHERE match_id = v_p.match_id;
    SELECT organizer_id INTO v_owner FROM tournaments WHERE tournament_id = v_m.tournament_id;

    IF fn_my_organizer_id() IS DISTINCT FROM v_owner THEN
        RAISE EXCEPTION 'Рассмотреть спор по протоколу % может только организатор турнира', p_protocol_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF v_p.status <> 'disputed' THEN
        RAISE EXCEPTION 'Протокол % находится в статусе % и не является оспоренным', p_protocol_id, v_p.status;
    END IF;
    IF p_comment IS NULL OR btrim(p_comment) = '' THEN
        RAISE EXCEPTION 'Укажите обоснование решения по спору';
    END IF;

    IF p_uphold THEN
        UPDATE protocols SET status = 'approved'  WHERE protocol_id = p_protocol_id;
        UPDATE matches   SET status = 'confirmed' WHERE match_id = v_m.match_id;
        CALL sp_recalc_tournament_stats(v_m.tournament_id);
    ELSE
        UPDATE protocols SET status = 'draft' WHERE protocol_id = p_protocol_id;
    END IF;

    -- обоснование решения дописывается к записи журнала, созданной триггером
    UPDATE status_history
    SET comment = concat_ws(' ', comment, 'Решение по спору: ' || btrim(p_comment))
    WHERE history_id = (SELECT max(history_id) FROM status_history
                        WHERE entity_type = 'protocol' AND entity_id = p_protocol_id);
END;
$$;
