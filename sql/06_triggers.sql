-- =====================================================================
-- ЛигаСпорт: триггеры (ПР № 8)
-- Исправления ПР № 11: DEF-01 (диагностика матча команды с самой собой),
-- DEF-03 (контроль сроков турнира, триггер 6).
-- Дополнение ПР № 13: переходы для решения организатора по спору (З-01).
-- Выполняется после 05_procedures.sql.
-- Триггеры не дублируют декларативные ограничения 01_create_tables.sql:
-- они проверяют правила, затрагивающие несколько строк или таблиц либо
-- предыдущее состояние записи, что нельзя выразить через CHECK и FOREIGN KEY.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Контроль допустимых переходов статусов
-- Событие: BEFORE UPDATE OF status на matches, protocols, applications.
-- Требование: бизнес-правило 6 (ПР № 1): завершённый матч нельзя вернуть
--   в «запланирован»; FR-07, FR-11.
-- Действие: если пары (старый статус, новый статус) нет в перечне
--   допустимых переходов, операция отклоняется.
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION tf_check_status_transition()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_allowed BOOLEAN;
BEGIN
    SELECT EXISTS (
        SELECT 1
        FROM (VALUES
            ('matches', 'scheduled', 'played'),
            ('matches', 'scheduled', 'postponed'),
            ('matches', 'scheduled', 'cancelled'),
            ('matches', 'postponed', 'scheduled'),
            ('matches', 'postponed', 'cancelled'),
            ('matches', 'played', 'confirmed'),
            ('matches', 'played', 'under_review'),
            ('matches', 'under_review', 'played'),
            ('matches', 'under_review', 'cancelled'),
            ('matches', 'under_review', 'confirmed'),
            ('matches', 'confirmed', 'under_review'),
            ('protocols', 'draft', 'sent'),
            ('protocols', 'sent', 'approved'),
            ('protocols', 'sent', 'disputed'),
            ('protocols', 'disputed', 'approved'),
            ('protocols', 'disputed', 'draft'),
            ('protocols', 'disputed', 'annulled'),
            ('protocols', 'approved', 'annulled'),
            ('applications', 'draft', 'submitted'),
            ('applications', 'submitted', 'approved'),
            ('applications', 'submitted', 'rejected')
        ) AS t(tbl, from_status, to_status)
        WHERE t.tbl = TG_TABLE_NAME
          AND t.from_status = OLD.status
          AND t.to_status = NEW.status
    ) INTO v_allowed;

    IF NOT v_allowed THEN
        RAISE EXCEPTION 'Недопустимый переход статуса в таблице %: % -> %', TG_TABLE_NAME, OLD.status, NEW.status
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_matches_status_transition ON matches;
CREATE TRIGGER trg_matches_status_transition
    BEFORE UPDATE OF status ON matches
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
    EXECUTE FUNCTION tf_check_status_transition();

DROP TRIGGER IF EXISTS trg_protocols_status_transition ON protocols;
CREATE TRIGGER trg_protocols_status_transition
    BEFORE UPDATE OF status ON protocols
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
    EXECUTE FUNCTION tf_check_status_transition();

DROP TRIGGER IF EXISTS trg_applications_status_transition ON applications;
CREATE TRIGGER trg_applications_status_transition
    BEFORE UPDATE OF status ON applications
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
    EXECUTE FUNCTION tf_check_status_transition();

-- ---------------------------------------------------------------------
-- 2. Журнал истории статусов
-- Событие: AFTER UPDATE на matches (статус или время), protocols и
--   applications (статус).
-- Требование: FR-07, FR-11 (причина переноса сохраняется), FR-12.
-- Действие: в status_history записываются объект, старый и новый статус,
--   пользователь СУБД, время и пояснение (причина переноса, новое время).
-- SECURITY DEFINER: запись в журнал выполняется от имени владельца, поэтому
--   прикладным ролям не нужно право INSERT на status_history и они не могут
--   подделать журнал.
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION tf_log_status_change()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_type    VARCHAR;
    v_id      INTEGER;
    v_comment TEXT;
BEGIN
    CASE TG_TABLE_NAME
        WHEN 'matches' THEN
            v_type := 'match';
            v_id := NEW.match_id;
            IF OLD.scheduled_at IS DISTINCT FROM NEW.scheduled_at THEN
                v_comment := format('Время изменено: %s -> %s. ',
                    to_char(OLD.scheduled_at AT TIME ZONE 'Europe/Moscow', 'DD.MM.YYYY HH24:MI'),
                    to_char(NEW.scheduled_at AT TIME ZONE 'Europe/Moscow', 'DD.MM.YYYY HH24:MI'));
            END IF;
            IF NEW.postpone_reason IS DISTINCT FROM OLD.postpone_reason THEN
                v_comment := concat(v_comment, 'Причина: ', NEW.postpone_reason);
            END IF;
        WHEN 'protocols' THEN
            v_type := 'protocol';
            v_id := NEW.protocol_id;
        WHEN 'applications' THEN
            v_type := 'application';
            v_id := NEW.application_id;
    END CASE;

    INSERT INTO status_history (entity_type, entity_id, old_status, new_status, changed_by, comment)
    VALUES (v_type, v_id, OLD.status, NEW.status, session_user, NULLIF(btrim(v_comment), ''));
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_matches_status_history ON matches;
CREATE TRIGGER trg_matches_status_history
    AFTER UPDATE ON matches
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status OR OLD.scheduled_at IS DISTINCT FROM NEW.scheduled_at)
    EXECUTE FUNCTION tf_log_status_change();

DROP TRIGGER IF EXISTS trg_protocols_status_history ON protocols;
CREATE TRIGGER trg_protocols_status_history
    AFTER UPDATE ON protocols
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
    EXECUTE FUNCTION tf_log_status_change();

DROP TRIGGER IF EXISTS trg_applications_status_history ON applications;
CREATE TRIGGER trg_applications_status_history
    AFTER UPDATE ON applications
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status)
    EXECUTE FUNCTION tf_log_status_change();

-- ---------------------------------------------------------------------
-- 3. Контроль событий матча
-- Событие: BEFORE INSERT OR UPDATE OR DELETE на match_events.
-- Требование: ограничение ТЗ «событие матча не может быть сохранено, если
--   игрок отсутствует в заявленном составе участвующей команды»; FR-06.
-- Действие: события можно менять только в черновике протокола; игрок
--   события должен входить в состав одобренной заявки одной из команд матча.
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION tf_check_match_event()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_row    match_events%ROWTYPE;
    v_status VARCHAR;
    v_m      matches%ROWTYPE;
BEGIN
    v_row := CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;

    SELECT p.status INTO v_status FROM protocols p WHERE p.protocol_id = v_row.protocol_id;
    IF v_status <> 'draft' THEN
        RAISE EXCEPTION 'События протокола % нельзя изменять: протокол в статусе %', v_row.protocol_id, v_status
            USING ERRCODE = 'check_violation';
    END IF;

    IF TG_OP <> 'DELETE' THEN
        SELECT m.* INTO v_m
        FROM matches m JOIN protocols p ON p.match_id = m.match_id
        WHERE p.protocol_id = NEW.protocol_id;

        IF NOT EXISTS (
            SELECT 1
            FROM roster_entries re
            JOIN applications a ON a.application_id = re.application_id
            WHERE re.player_id = NEW.player_id
              AND a.tournament_id = v_m.tournament_id
              AND a.team_id IN (v_m.home_team_id, v_m.away_team_id)
              AND a.status = 'approved'
        ) THEN
            RAISE EXCEPTION 'Игрок % не входит в заявленный состав команд матча %', NEW.player_id, v_m.match_id
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS trg_match_events_check ON match_events;
CREATE TRIGGER trg_match_events_check
    BEFORE INSERT OR UPDATE OR DELETE ON match_events
    FOR EACH ROW
    EXECUTE FUNCTION tf_check_match_event();

-- ---------------------------------------------------------------------
-- 4. Контроль состава заявки
-- Событие: BEFORE INSERT OR UPDATE OR DELETE на roster_entries.
-- Требование: бизнес-правило 4 (ПР № 1): игрок не может входить в состав
--   двух команд одного турнира; FR-03: состав меняется только до решения
--   организатора.
-- Действие: изменение состава одобренной заявки запрещено; добавление
--   разрешено только в черновик или поданную заявку; игрок не должен быть
--   заявлен другой командой этого турнира (кроме отклонённых заявок).
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION tf_check_roster_entry()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_app   applications%ROWTYPE;
    v_other VARCHAR;
BEGIN
    SELECT * INTO v_app FROM applications
    WHERE application_id = CASE WHEN TG_OP = 'DELETE' THEN OLD.application_id ELSE NEW.application_id END;

    IF TG_OP = 'DELETE' THEN
        IF v_app.status = 'approved' THEN
            RAISE EXCEPTION 'Состав одобренной заявки % изменять нельзя', v_app.application_id
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN OLD;
    END IF;

    IF v_app.status NOT IN ('draft', 'submitted') THEN
        RAISE EXCEPTION 'Состав заявки % в статусе % изменять нельзя', v_app.application_id, v_app.status
            USING ERRCODE = 'check_violation';
    END IF;

    SELECT tm.name INTO v_other
    FROM roster_entries re
    JOIN applications a ON a.application_id = re.application_id
    JOIN teams tm       ON tm.team_id = a.team_id
    WHERE re.player_id = NEW.player_id
      AND a.tournament_id = v_app.tournament_id
      AND a.team_id <> v_app.team_id
      AND a.status <> 'rejected'
    LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION 'Игрок % уже заявлен на этот турнир за команду «%»', NEW.player_id, v_other
            USING ERRCODE = 'unique_violation';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_roster_entries_check ON roster_entries;
CREATE TRIGGER trg_roster_entries_check
    BEFORE INSERT OR UPDATE OR DELETE ON roster_entries
    FOR EACH ROW
    EXECUTE FUNCTION tf_check_roster_entry();

-- ---------------------------------------------------------------------
-- 5. Контроль расписания матча
-- Событие: BEFORE INSERT OR UPDATE OF scheduled_at, home_team_id,
--   away_team_id, referee_id на matches.
-- Требование: бизнес-правила 1 и 8 (ПР № 1), FR-04, FR-05, FR-11.
-- Действие: матч должен лежать в сроках турнира; обе команды должны иметь
--   одобренную заявку на турнир; ни команда (в роли хозяев или гостей),
--   ни судья не могут иметь другой неотменённый матч, начало которого
--   отстоит менее чем на 2 часа. Ограничения UNIQUE из 01_create_tables.sql
--   ловят только точное совпадение времени в одной роли.
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION tf_check_match_schedule()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_t        tournaments%ROWTYPE;
    v_conflict INTEGER;
BEGIN
    -- DEF-01: одинаковые команды отклоняет ограничение ck_matches_teams_differ
    -- со своим сообщением; остальные проверки для такой строки не выполняются.
    IF NEW.home_team_id = NEW.away_team_id THEN
        RETURN NEW;
    END IF;

    SELECT * INTO v_t FROM tournaments WHERE tournament_id = NEW.tournament_id;

    IF (NEW.scheduled_at AT TIME ZONE 'Europe/Moscow')::date NOT BETWEEN v_t.start_date AND v_t.end_date THEN
        RAISE EXCEPTION 'Дата матча вне сроков турнира «%» (% — %)', v_t.name, v_t.start_date, v_t.end_date
            USING ERRCODE = 'check_violation';
    END IF;

    IF (SELECT COUNT(*) FROM applications
        WHERE tournament_id = NEW.tournament_id
          AND team_id IN (NEW.home_team_id, NEW.away_team_id)
          AND status = 'approved') < 2 THEN
        RAISE EXCEPTION 'Обе команды матча должны иметь одобренную заявку на турнир «%»', v_t.name
            USING ERRCODE = 'check_violation';
    END IF;

    SELECT m.match_id INTO v_conflict
    FROM matches m
    WHERE m.match_id <> NEW.match_id
      AND m.status <> 'cancelled'
      AND (m.home_team_id IN (NEW.home_team_id, NEW.away_team_id)
           OR m.away_team_id IN (NEW.home_team_id, NEW.away_team_id))
      AND abs(extract(epoch FROM m.scheduled_at - NEW.scheduled_at)) < 2 * 3600
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Команда матча уже участвует в матче % в пределах 2 часов от этого времени', v_conflict
            USING ERRCODE = 'exclusion_violation';
    END IF;

    SELECT m.match_id INTO v_conflict
    FROM matches m
    WHERE m.match_id <> NEW.match_id
      AND m.status <> 'cancelled'
      AND m.referee_id = NEW.referee_id
      AND abs(extract(epoch FROM m.scheduled_at - NEW.scheduled_at)) < 2 * 3600
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Судья уже назначен на матч % в пределах 2 часов от этого времени', v_conflict
            USING ERRCODE = 'exclusion_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_matches_schedule_check ON matches;
CREATE TRIGGER trg_matches_schedule_check
    BEFORE INSERT OR UPDATE OF scheduled_at, home_team_id, away_team_id, referee_id ON matches
    FOR EACH ROW
    EXECUTE FUNCTION tf_check_match_schedule();

-- ---------------------------------------------------------------------
-- 6. Контроль сроков турнира (ПР № 11, дефект DEF-03)
-- Событие: BEFORE UPDATE OF start_date, end_date на tournaments.
-- Требование: FR-01, FR-04; правило «матч назначается в сроки турнира»,
--   которое триггер 5 проверяет при изменении матча, должно соблюдаться
--   и при изменении сроков самого турнира.
-- Действие: изменение сроков отклоняется, если хотя бы один неотменённый
--   матч турнира оказывается вне новых сроков.
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION tf_check_tournament_dates()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_match INTEGER;
    v_date  DATE;
BEGIN
    SELECT m.match_id, (m.scheduled_at AT TIME ZONE 'Europe/Moscow')::date
    INTO v_match, v_date
    FROM matches m
    WHERE m.tournament_id = NEW.tournament_id
      AND m.status <> 'cancelled'
      AND (m.scheduled_at AT TIME ZONE 'Europe/Moscow')::date NOT BETWEEN NEW.start_date AND NEW.end_date
    ORDER BY m.scheduled_at
    LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION 'Сроки турнира не изменены: матч % назначен на %, это вне новых сроков (% — %)',
            v_match, to_char(v_date, 'DD.MM.YYYY'), to_char(NEW.start_date, 'DD.MM.YYYY'),
            to_char(NEW.end_date, 'DD.MM.YYYY')
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_tournaments_dates_check ON tournaments;
CREATE TRIGGER trg_tournaments_dates_check
    BEFORE UPDATE OF start_date, end_date ON tournaments
    FOR EACH ROW
    EXECUTE FUNCTION tf_check_tournament_dates();
