-- Проверка модели разграничения доступа (ПР № 9).
-- Запуск от владельца базы после 07_roles.sql: psql -d ligasport -f pr9_tests.sql
-- Пользователь имитируется командой SET SESSION AUTHORIZATION: после неё
-- операция выполняется с правами указанной учётной записи.
-- [OK] — операция разрешена; [ERR] — операция должна быть отклонена СУБД;
-- [0]  — операция не выдаёт ошибку, но политика RLS скрывает чужие строки,
--        поэтому изменяется 0 строк.
-- Все изменения в конце откатываются.

\set ON_ERROR_ROLLBACK on
\set VERBOSITY terse
BEGIN;

\echo '================ Капитан команды «Атлант» (cap_gusev)'
SET SESSION AUTHORIZATION cap_gusev;
\echo '[OK] D01 чтение турнирной таблицы и календаря'
SELECT place, team, points FROM fn_tournament_table(2) LIMIT 3;
SELECT COUNT(*) AS visible_matches FROM matches;
\echo '[ERR] D02 чтение логинов и контактов участников'
SELECT full_name, db_login FROM players LIMIT 1;
SELECT full_name, phone FROM organizers LIMIT 1;
\echo '[OK] D03 подтверждение протокола своего матча через процедуру'
CALL sp_confirm_protocol(13, 'confirmed');
\echo '[ERR] D04 прямая запись подтверждения в обход процедуры'
INSERT INTO protocol_confirmations (protocol_id, team_id, decision) VALUES (12, 4, 'confirmed');
\echo '[ERR] D05 прямое изменение турнирной таблицы'
UPDATE standings SET won = 10 WHERE application_id = 8;
\echo '[ERR] D06 вызов процедуры организатора (перенос матча)'
CALL sp_reschedule_match(15, NULL, 'Хотим перенести', FALSE);
RESET SESSION AUTHORIZATION;

\echo '================ Капитан команды «Метеор» (cap_medvedev)'
SET SESSION AUTHORIZATION cap_medvedev;
\echo '[OK] D07 добавление игрока в черновик заявки своей команды (заявка 13)'
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (13, 34, 21);
\echo '[ERR] D08 добавление игрока в заявку чужой команды «Атлант» (заявка 12)'
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (12, 35, 22);
\echo '[0] D09 удаление состава чужой заявки 12'
DELETE FROM roster_entries WHERE application_id = 12;
RESET SESSION AUTHORIZATION;
SELECT COUNT(*) AS roster_12_rows FROM roster_entries WHERE application_id = 12;

\echo '================ Судья Сидоров (ref_sidorov), протокол 14 принадлежит матчу судьи Орлова'
SET SESSION AUTHORIZATION ref_sidorov;
\echo '[0] D10 изменение счёта в протоколе чужого матча'
UPDATE protocols SET home_score = 5 WHERE protocol_id = 14;
\echo '[ERR] D11 добавление события в протокол чужого матча'
INSERT INTO match_events (protocol_id, player_id, event_type, minute) VALUES (14, 31, 'yellow_card', 40);
RESET SESSION AUTHORIZATION;
SELECT protocol_id, home_score, away_score FROM protocols WHERE protocol_id = 14;

\echo '================ Судья Орлов (ref_orlov)'
SET SESSION AUTHORIZATION ref_orlov;
\echo '[OK] D12 добавление события в протокол своего матча'
INSERT INTO match_events (protocol_id, player_id, event_type, minute, comment) VALUES (14, 31, 'yellow_card', 52, 'Задержка мяча');
\echo '[ERR] D13 прямое утверждение собственного протокола'
UPDATE protocols SET status = 'approved' WHERE protocol_id = 14;
\echo '[OK] D14 отправка протокола процедурой'
CALL sp_send_protocol(14);
\echo '[ERR] D15 прямое изменение статуса матча'
UPDATE matches SET status = 'confirmed' WHERE match_id = 14;
\echo '[ERR] D16 чтение журнала статусов'
SELECT COUNT(*) FROM status_history;
\echo '[ERR] D17 вызов процедуры капитана'
CALL sp_confirm_protocol(14, 'confirmed');
RESET SESSION AUTHORIZATION;

\echo '================ Организатор Белова (org_belova), владелец зимнего кубка'
SET SESSION AUTHORIZATION org_belova;
\echo '[OK] D18 одобрение заявки «Атланта» на свой турнир'
UPDATE applications SET status = 'approved' WHERE application_id = 12;
\echo '[ERR] D19 изменение команды в заявке (право есть только на столбец status)'
UPDATE applications SET team_id = 6 WHERE application_id = 13;
\echo '[ERR] D20 удаление матча'
DELETE FROM matches WHERE match_id = 16;
\echo '[ERR] D21 создание турнира от имени другого организатора'
INSERT INTO tournaments (organizer_id, name, sport, format, start_date, end_date)
VALUES (1, 'Чужой турнир', 'футбол', 'knockout', '2027-06-01', '2027-06-10');
\echo '[OK] D22 создание собственного турнира'
INSERT INTO tournaments (organizer_id, name, sport, format, start_date, end_date)
VALUES (2, 'Летний кубок «Восхода» 2027', 'мини-футбол', 'knockout', '2027-06-01', '2027-06-10');
RESET SESSION AUTHORIZATION;

\echo '================ Организатор Иванов (org_ivanov)'
SET SESSION AUTHORIZATION org_ivanov;
\echo '[0] D23 одобрение заявки на чужой турнир (заявка 13 зимнего кубка)'
UPDATE applications SET status = 'approved' WHERE application_id = 13;
\echo '[OK] D24 перенос матча своего турнира процедурой'
CALL sp_reschedule_match(16, '2026-12-12 13:00+03', 'Покрытие манежа отремонтировано');
\echo '[OK] D25 назначение другого судьи на матч своего турнира (FR-05)'
UPDATE matches SET referee_id = 5 WHERE match_id = 15;
\echo '[ERR] D26 вызов процедуры капитана'
CALL sp_confirm_protocol(14, 'confirmed');
\echo '[OK] D27 просмотр журнала статусов, сформированного действиями других ролей'
SELECT entity_type, entity_id, old_status, new_status, changed_by FROM status_history ORDER BY history_id;
RESET SESSION AUTHORIZATION;
SELECT application_id, status FROM applications WHERE application_id IN (12, 13) ORDER BY 1;

\echo '================ GRANT и REVOKE'
\echo '[OK] G1 временная выдача судьям права чтения журнала'
GRANT SELECT ON status_history TO league_referee;
SET SESSION AUTHORIZATION ref_orlov;
SELECT COUNT(*) AS history_rows FROM status_history;
RESET SESSION AUTHORIZATION;
\echo '[ERR] G2 после REVOKE чтение журнала снова запрещено'
REVOKE SELECT ON status_history FROM league_referee;
SET SESSION AUTHORIZATION ref_orlov;
SELECT COUNT(*) AS history_rows FROM status_history;
RESET SESSION AUTHORIZATION;

\echo '================ Проверка отсутствия избыточных прав'
\echo 'X1 атрибуты ролей: ни одна прикладная роль не является суперпользователем и не обходит RLS'
SELECT rolname, rolcanlogin AS login, rolsuper AS super, rolcreaterole AS createrole,
       rolcreatedb AS createdb, rolbypassrls AS bypassrls
FROM pg_roles
WHERE rolname LIKE 'league\_%' OR rolname ~ '^(org|ref|cap)_'
ORDER BY rolname;

\echo 'X2 членство: каждая учётная запись входит ровно в одну групповую роль'
SELECT u.rolname AS login, string_agg(g.rolname, ', ') AS member_of, COUNT(*) AS groups
FROM pg_auth_members am
JOIN pg_roles u ON u.oid = am.member
JOIN pg_roles g ON g.oid = am.roleid
WHERE u.rolname ~ '^(org|ref|cap)_'
GROUP BY u.rolname
ORDER BY u.rolname;

\echo 'X3 права PUBLIC на объекты схемы public, ожидается 0'
SELECT (SELECT COUNT(*) FROM information_schema.role_table_grants
        WHERE grantee = 'PUBLIC' AND table_schema = 'public') AS public_table_grants,
       (SELECT COUNT(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public' AND has_function_privilege('public', p.oid, 'EXECUTE')) AS public_routines;

\echo 'X4 фактическая матрица прав на таблицы (S чтение, I вставка, U изменение, D удаление; * только часть столбцов)'
WITH roles(r) AS (VALUES ('league_organizer'), ('league_referee'), ('league_captain')),
cells AS (
    SELECT c.relname AS tbl, r,
           concat(
             CASE WHEN has_table_privilege(r, c.oid, 'SELECT') THEN 'S'
                  WHEN has_any_column_privilege(r, c.oid, 'SELECT') THEN 'S*' END,
             CASE WHEN has_table_privilege(r, c.oid, 'INSERT') THEN 'I'
                  WHEN has_any_column_privilege(r, c.oid, 'INSERT') THEN 'I*' END,
             CASE WHEN has_table_privilege(r, c.oid, 'UPDATE') THEN 'U'
                  WHEN has_any_column_privilege(r, c.oid, 'UPDATE') THEN 'U*' END,
             CASE WHEN has_table_privilege(r, c.oid, 'DELETE') THEN 'D' END) AS p
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace, roles
    WHERE n.nspname = 'public' AND c.relkind = 'r'
)
SELECT tbl,
       MAX(p) FILTER (WHERE r = 'league_organizer') AS organizer,
       MAX(p) FILTER (WHERE r = 'league_referee')   AS referee,
       MAX(p) FILTER (WHERE r = 'league_captain')   AS captain
FROM cells GROUP BY tbl ORDER BY tbl;

\echo 'X5 фактические права на выполнение функций и процедур'
SELECT p.proname AS routine,
       CASE p.prokind WHEN 'p' THEN 'процедура' ELSE 'функция' END AS kind,
       CASE WHEN has_function_privilege('league_organizer', p.oid, 'EXECUTE') THEN '+' ELSE '' END AS organizer,
       CASE WHEN has_function_privilege('league_referee',   p.oid, 'EXECUTE') THEN '+' ELSE '' END AS referee,
       CASE WHEN has_function_privilege('league_captain',   p.oid, 'EXECUTE') THEN '+' ELSE '' END AS captain
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public' AND p.prorettype <> 'trigger'::regtype
ORDER BY kind DESC, routine;

\echo 'X6 таблицы с включённым построчным доступом и число политик'
SELECT c.relname AS tbl, c.relrowsecurity AS rls, COUNT(pol.polname) AS policies
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_policy pol ON pol.polrelid = c.oid
WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relrowsecurity
GROUP BY c.relname, c.relrowsecurity ORDER BY 1;

ROLLBACK;
\echo 'Транзакция откачена'
