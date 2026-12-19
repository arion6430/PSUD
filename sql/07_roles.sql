-- =====================================================================
-- ЛигаСпорт: пользователи, роли и разграничение доступа (ПР № 9)
-- Выполняется владельцем базы после 06_triggers.sql (права выдаются на
-- уже существующие таблицы, функции и процедуры).
-- Повторный запуск безопасен: роли пересоздаются.
--
-- Модель:
--   групповые роли (NOLOGIN) league_organizer, league_referee, league_captain
--   задают полномочия категории пользователей;
--   учётные записи участников (LOGIN) входят в одну групповую роль и
--   сопоставлены с записью участника через столбец db_login;
--   политики построчного доступа (RLS) ограничивают изменения строками,
--   относящимися к самому участнику;
--   бизнес-операции выполняются только процедурами (SECURITY DEFINER),
--   прямое изменение связанных таблиц у прикладных ролей отсутствует.
-- Пароль тестовых учётных записей учебный и используется только в тестовой базе.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Удаление ролей предыдущего запуска
-- ---------------------------------------------------------------------
DO $$
DECLARE
    r TEXT;
BEGIN
    FOR r IN
        SELECT rolname FROM pg_roles
        WHERE rolname IN ('league_organizer', 'league_referee', 'league_captain')
           OR rolname ~ '^(org|ref|cap)_'
    LOOP
        EXECUTE format('DROP OWNED BY %I', r);
        EXECUTE format('DROP ROLE %I', r);
    END LOOP;
END $$;

-- ---------------------------------------------------------------------
-- 2. Групповые роли категорий пользователей
-- ---------------------------------------------------------------------
CREATE ROLE league_organizer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
CREATE ROLE league_referee   NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
CREATE ROLE league_captain   NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;

COMMENT ON ROLE league_organizer IS 'Организатор турнира: турниры, календарь, назначение судей, рассмотрение заявок, перенос матчей';
COMMENT ON ROLE league_referee   IS 'Судья: протоколы и события своих матчей';
COMMENT ON ROLE league_captain   IS 'Капитан команды: заявки и состав своей команды, подтверждение протоколов';

-- ---------------------------------------------------------------------
-- 3. Учётные записи участников (по одной и более на роль)
--    INHERIT: пользователь получает права своей групповой роли.
-- ---------------------------------------------------------------------
CREATE ROLE org_ivanov     LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_organizer;
CREATE ROLE org_belova     LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_organizer;
CREATE ROLE ref_sidorov    LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_referee;
CREATE ROLE ref_kuznetsova LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_referee;
CREATE ROLE ref_lebedev    LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_referee;
CREATE ROLE ref_orlov      LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_referee;
CREATE ROLE ref_semenova   LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_referee;
CREATE ROLE cap_kozlov     LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_captain;
CREATE ROLE cap_novikov    LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_captain;
CREATE ROLE cap_romanov    LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_captain;
CREATE ROLE cap_gusev      LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_captain;
CREATE ROLE cap_medvedev   LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_captain;
CREATE ROLE cap_sorokin    LOGIN INHERIT PASSWORD 'ligasport_test' IN ROLE league_captain;

-- ---------------------------------------------------------------------
-- 4. Отзыв прав, которые PostgreSQL выдаёт PUBLIC по умолчанию
--    (REVOKE: иначе любая учётная запись кластера подключится к базе
--    и сможет вызвать любую функцию и процедуру)
-- ---------------------------------------------------------------------
DO $$
BEGIN
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO league_organizer, league_referee, league_captain',
                   current_database());
END $$;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO league_organizer, league_referee, league_captain;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
REVOKE EXECUTE ON ALL PROCEDURES IN SCHEMA public FROM PUBLIC;

-- ---------------------------------------------------------------------
-- 5. Права на чтение
--    Сведения турниров публичны внутри лиги: календарь, результаты,
--    составы, таблица и статистика доступны всем трём ролям.
--    Контакты, даты рождения и логины доступны только организатору.
-- ---------------------------------------------------------------------
GRANT SELECT ON tournaments, teams, applications, roster_entries, matches, protocols,
                match_events, protocol_confirmations, standings, player_stats
    TO league_organizer, league_referee, league_captain;

GRANT SELECT ON organizers, referees, players, status_history TO league_organizer;

-- Представления интерфейса (курсовая работа): выполняются с правами вызывающего
-- (security_invoker), поэтому дополнительных прав на таблицы не дают.
GRANT SELECT ON v_match_calendar, v_open_protocols, v_player_stats
    TO league_organizer, league_referee, league_captain;

GRANT SELECT (organizer_id, full_name, organization) ON organizers TO league_referee, league_captain;
GRANT SELECT (referee_id, full_name, qualification)  ON referees   TO league_referee, league_captain;
GRANT SELECT (player_id, full_name, position)         ON players    TO league_referee;
GRANT SELECT (player_id, full_name, position, birth_date) ON players TO league_captain;

-- ---------------------------------------------------------------------
-- 6. Права на изменение данных
-- ---------------------------------------------------------------------
-- Организатор: турниры (FR-01), календарь (FR-04), назначение судьи и
-- площадки (FR-05), рассмотрение заявок. Статус и время матча меняются
-- только процедурой sp_reschedule_match (FR-11), поэтому UPDATE на matches
-- выдаётся только на столбцы referee_id и venue.
GRANT INSERT, UPDATE ON tournaments TO league_organizer;
GRANT INSERT ON matches TO league_organizer;
GRANT UPDATE (referee_id, venue) ON matches TO league_organizer;
GRANT UPDATE (status) ON applications TO league_organizer;

-- Судья: черновик протокола и события своего матча (FR-06). Статус
-- протокола меняется только процедурами sp_send_protocol и sp_confirm_protocol.
GRANT INSERT (match_id, home_score, away_score) ON protocols TO league_referee;
GRANT UPDATE (home_score, away_score) ON protocols TO league_referee;
GRANT INSERT, UPDATE, DELETE ON match_events TO league_referee;

-- Капитан: состав заявки своей команды до решения организатора (FR-03).
-- Заявка создаётся только процедурой sp_submit_application (FR-02).
GRANT INSERT, DELETE ON roster_entries TO league_captain;
GRANT UPDATE (shirt_number) ON roster_entries TO league_captain;

-- Последовательности IDENTITY используются при вставке строк.
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO league_organizer, league_referee;

-- Таблицы protocol_confirmations, standings, player_stats, status_history
-- прямого права изменения не имеют ни у одной роли: они меняются только
-- процедурами и триггерами, выполняемыми от имени владельца.

-- ---------------------------------------------------------------------
-- 7. Права на функции и процедуры
-- ---------------------------------------------------------------------
GRANT EXECUTE ON FUNCTION fn_my_organizer_id(), fn_my_referee_id(), fn_my_team_id(),
                          fn_team_points(INTEGER), fn_tournament_table(INTEGER)
    TO league_organizer, league_referee, league_captain;

GRANT EXECUTE ON PROCEDURE sp_reschedule_match(INTEGER, TIMESTAMPTZ, TEXT, BOOLEAN),
                           sp_recalc_tournament_stats(INTEGER),
                           sp_resolve_dispute(INTEGER, BOOLEAN, TEXT)
    TO league_organizer;
GRANT EXECUTE ON PROCEDURE sp_send_protocol(INTEGER) TO league_referee;
GRANT EXECUTE ON PROCEDURE sp_submit_application(INTEGER, INTEGER[], INTEGER[], INTEGER),
                           sp_confirm_protocol(INTEGER, VARCHAR, VARCHAR)
    TO league_captain;

-- Новые функции, создаваемые владельцем, не должны становиться доступными PUBLIC.
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE EXECUTE ON ROUTINES FROM PUBLIC;

-- ---------------------------------------------------------------------
-- 8. Политики построчного доступа (Row Level Security)
--    Чтение открыто (USING true); изменение ограничено строками участника.
--    Владелец таблиц не подчиняется RLS, поэтому процедуры SECURITY DEFINER
--    и триггеры работают со всеми строками.
-- ---------------------------------------------------------------------
ALTER TABLE tournaments    ENABLE ROW LEVEL SECURITY;
ALTER TABLE matches        ENABLE ROW LEVEL SECURITY;
ALTER TABLE applications   ENABLE ROW LEVEL SECURITY;
ALTER TABLE roster_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE protocols      ENABLE ROW LEVEL SECURITY;
ALTER TABLE match_events   ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_tournaments_read ON tournaments;
CREATE POLICY p_tournaments_read ON tournaments FOR SELECT
    TO league_organizer, league_referee, league_captain USING (TRUE);
DROP POLICY IF EXISTS p_tournaments_insert ON tournaments;
CREATE POLICY p_tournaments_insert ON tournaments FOR INSERT TO league_organizer
    WITH CHECK (organizer_id = fn_my_organizer_id());
DROP POLICY IF EXISTS p_tournaments_update ON tournaments;
CREATE POLICY p_tournaments_update ON tournaments FOR UPDATE TO league_organizer
    USING (organizer_id = fn_my_organizer_id())
    WITH CHECK (organizer_id = fn_my_organizer_id());

DROP POLICY IF EXISTS p_matches_read ON matches;
CREATE POLICY p_matches_read ON matches FOR SELECT
    TO league_organizer, league_referee, league_captain USING (TRUE);
DROP POLICY IF EXISTS p_matches_insert ON matches;
CREATE POLICY p_matches_insert ON matches FOR INSERT TO league_organizer
    WITH CHECK (tournament_id IN (SELECT tournament_id FROM tournaments WHERE organizer_id = fn_my_organizer_id()));
DROP POLICY IF EXISTS p_matches_update ON matches;
CREATE POLICY p_matches_update ON matches FOR UPDATE TO league_organizer
    USING (tournament_id IN (SELECT tournament_id FROM tournaments WHERE organizer_id = fn_my_organizer_id()));

DROP POLICY IF EXISTS p_applications_read ON applications;
CREATE POLICY p_applications_read ON applications FOR SELECT
    TO league_organizer, league_referee, league_captain USING (TRUE);
DROP POLICY IF EXISTS p_applications_review ON applications;
CREATE POLICY p_applications_review ON applications FOR UPDATE TO league_organizer
    USING (tournament_id IN (SELECT tournament_id FROM tournaments WHERE organizer_id = fn_my_organizer_id()));

DROP POLICY IF EXISTS p_roster_read ON roster_entries;
CREATE POLICY p_roster_read ON roster_entries FOR SELECT
    TO league_organizer, league_referee, league_captain USING (TRUE);
DROP POLICY IF EXISTS p_roster_insert ON roster_entries;
CREATE POLICY p_roster_insert ON roster_entries FOR INSERT TO league_captain
    WITH CHECK (application_id IN (SELECT application_id FROM applications WHERE team_id = fn_my_team_id()));
DROP POLICY IF EXISTS p_roster_update ON roster_entries;
CREATE POLICY p_roster_update ON roster_entries FOR UPDATE TO league_captain
    USING (application_id IN (SELECT application_id FROM applications WHERE team_id = fn_my_team_id()));
DROP POLICY IF EXISTS p_roster_delete ON roster_entries;
CREATE POLICY p_roster_delete ON roster_entries FOR DELETE TO league_captain
    USING (application_id IN (SELECT application_id FROM applications WHERE team_id = fn_my_team_id()));

DROP POLICY IF EXISTS p_protocols_read ON protocols;
CREATE POLICY p_protocols_read ON protocols FOR SELECT
    TO league_organizer, league_referee, league_captain USING (TRUE);
DROP POLICY IF EXISTS p_protocols_insert ON protocols;
CREATE POLICY p_protocols_insert ON protocols FOR INSERT TO league_referee
    WITH CHECK (match_id IN (SELECT match_id FROM matches WHERE referee_id = fn_my_referee_id()));
DROP POLICY IF EXISTS p_protocols_update ON protocols;
CREATE POLICY p_protocols_update ON protocols FOR UPDATE TO league_referee
    USING (match_id IN (SELECT match_id FROM matches WHERE referee_id = fn_my_referee_id()));

DROP POLICY IF EXISTS p_events_read ON match_events;
CREATE POLICY p_events_read ON match_events FOR SELECT
    TO league_organizer, league_referee, league_captain USING (TRUE);
DROP POLICY IF EXISTS p_events_write ON match_events;
CREATE POLICY p_events_write ON match_events FOR ALL TO league_referee
    USING (protocol_id IN (SELECT p.protocol_id FROM protocols p JOIN matches m ON m.match_id = p.match_id
                           WHERE m.referee_id = fn_my_referee_id()))
    WITH CHECK (protocol_id IN (SELECT p.protocol_id FROM protocols p JOIN matches m ON m.match_id = p.match_id
                                WHERE m.referee_id = fn_my_referee_id()));
