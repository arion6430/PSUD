-- Проверка функций, процедур и триггеров (ПР № 8).
-- Запуск от владельца базы: psql -d ligasport -f pr8_tests.sql (без ON_ERROR_STOP).
-- [OK]  — операция должна выполниться; [ERR] — операция должна быть отклонена.
-- Пользователь системы имитируется командой SET SESSION AUTHORIZATION: она меняет
-- session_user, по которому процедуры определяют вызывающего.
-- Все проверки выполняются в одной транзакции и в конце откатываются,
-- поэтому тестовые данные 02_insert_data.sql остаются неизменными.
-- ON_ERROR_ROLLBACK откатывает только ошибочную команду, транзакция продолжается.

\set ON_ERROR_ROLLBACK on
\set VERBOSITY terse

-- учётные записи участников для имитации вызова (в ПР № 9 создаются 07_roles.sql)
DO $$
DECLARE r TEXT;
BEGIN
    FOREACH r IN ARRAY ARRAY['org_ivanov', 'org_belova', 'ref_sidorov', 'ref_orlov',
                             'cap_kozlov', 'cap_novikov', 'cap_romanov', 'cap_gusev', 'cap_medvedev'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN', r);
        END IF;
    END LOOP;
END $$;

BEGIN;

\echo '================ Функции'
\echo '[OK] F1 fn_team_points: очки «Северного ветра» в осеннем кубке (заявка 5), ожидается 4'
SELECT fn_team_points(5) AS points;
\echo '[OK] F2 fn_team_points: заявка без сыгранных матчей (11), ожидается 0'
SELECT fn_team_points(11) AS points;
\echo '[ERR] F3 fn_team_points: несуществующая заявка'
SELECT fn_team_points(999);
\echo '[OK] F4 fn_tournament_table: турнирная таблица осеннего кубка'
SELECT * FROM fn_tournament_table(2);
\echo '[OK] F5 fn_tournament_table: турнир без одобренных заявок, ожидается 0 строк'
SELECT * FROM fn_tournament_table(4);
\echo '[ERR] F6 fn_tournament_table: несуществующий турнир'
SELECT * FROM fn_tournament_table(999);

\echo '================ Пересчёт статистики совпадает с исходными данными'
CREATE TEMP TABLE snap_standings ON COMMIT DROP AS SELECT * FROM standings;
CREATE TEMP TABLE snap_stats     ON COMMIT DROP AS SELECT * FROM player_stats;
\echo '[OK] P0 sp_recalc_tournament_stats для турниров 1 и 2, ожидается 0 расхождений'
CALL sp_recalc_tournament_stats(1);
CALL sp_recalc_tournament_stats(2);
SELECT (SELECT COUNT(*) FROM (SELECT * FROM standings EXCEPT SELECT * FROM snap_standings) d)
     + (SELECT COUNT(*) FROM (SELECT * FROM snap_standings EXCEPT SELECT * FROM standings) d) AS standings_diff,
       (SELECT COUNT(*) FROM (SELECT * FROM player_stats EXCEPT SELECT * FROM snap_stats) d)
     + (SELECT COUNT(*) FROM (SELECT * FROM snap_stats EXCEPT SELECT * FROM player_stats) d)   AS player_stats_diff;
\echo '[ERR] P0a sp_recalc_tournament_stats: несуществующий турнир'
CALL sp_recalc_tournament_stats(999);

\echo '================ Триггер 1: переходы статусов'
\echo '[ERR] T1 утверждённый матч 7 нельзя вернуть в scheduled (бизнес-правило 6)'
UPDATE matches SET status = 'scheduled' WHERE match_id = 7;
\echo '[ERR] T2 протокол-черновик 14 нельзя сразу утвердить'
UPDATE protocols SET status = 'approved' WHERE protocol_id = 14;
\echo '[OK] T3 организатор одобряет поданную заявку 11 (submitted -> approved)'
UPDATE applications SET status = 'approved' WHERE application_id = 11;
\echo '[ERR] T4 одобренную заявку 11 нельзя вернуть в черновик'
UPDATE applications SET status = 'draft' WHERE application_id = 11;

\echo '================ Триггер 3: события матча'
\echo '[ERR] E1 событие в утверждённом протоколе 1'
INSERT INTO match_events (protocol_id, player_id, event_type, minute) VALUES (1, 7, 'goal', 90);
\echo '[ERR] E2 событие игрока «Северного ветра» в матче «Звезда» – «Метеор» (протокол 14)'
INSERT INTO match_events (protocol_id, player_id, event_type, minute) VALUES (14, 7, 'yellow_card', 30);
\echo '[OK] E3 жёлтая карточка игроку «Метеора» в черновике протокола 14'
INSERT INTO match_events (protocol_id, player_id, event_type, minute, comment) VALUES (14, 31, 'yellow_card', 52, 'Задержка мяча');
\echo '[ERR] E4 удаление события утверждённого протокола 1'
DELETE FROM match_events WHERE event_id = (SELECT MIN(event_id) FROM match_events WHERE protocol_id = 1);

\echo '================ Триггер 4: состав заявки'
\echo '[ERR] RO1 добавление игрока в одобренную заявку 6'
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (6, 44, 77);
\echo '[ERR] RO2 игрок 1 уже заявлен «Северным ветром» на зимний кубок, добавление в заявку «Атланта» (бизнес-правило 4)'
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (12, 1, 77);
\echo '[ERR] RO3 исключение игрока из одобренной заявки 5'
DELETE FROM roster_entries WHERE application_id = 5 AND player_id = 7;
\echo '[OK] RO4 добавление свободного игрока 44 в поданную заявку «Атланта» 12'
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (12, 44, 77);

\echo '================ Триггер 5: расписание'
\echo '[ERR] M1 матч с командой «Сокол», заявка которой отклонена'
INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id, scheduled_at, venue, round_no)
VALUES (2, 5, 6, 1, '2026-12-12 11:00+03', 'Стадион «Северный»', 6);
\echo '[ERR] M2 судья Лебедев занят матчем 15 в 11:00, новый матч в 10:00'
INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id, scheduled_at, venue, round_no)
VALUES (2, 3, 2, 3, '2026-12-05 10:00+03', 'Поле школы № 12', 6);
\echo '[ERR] M3 матч вне сроков турнира'
INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id, scheduled_at, venue, round_no)
VALUES (2, 5, 2, 3, '2027-02-01 11:00+03', 'Поле школы № 12', 6);
\echo '[OK] M4 дополнительный матч без пересечений'
INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id, scheduled_at, venue, round_no)
VALUES (2, 5, 2, 3, '2026-12-13 11:00+03', 'Поле школы № 12', 6);

\echo '================ Процедура sp_submit_application'
SET SESSION AUTHORIZATION cap_novikov;
\echo '[OK] A1 капитан «Торпедо-Любителя» подаёт заявку на зимний кубок'
CALL sp_submit_application(3, ARRAY[8, 9, 10, 11, 12, 13], ARRAY[1, 4, 5, 8, 10, 9], NULL);
RESET SESSION AUTHORIZATION;
SELECT a.application_id, tm.name AS team, a.status, (SELECT COUNT(*) FROM roster_entries r WHERE r.application_id = a.application_id) AS roster
FROM applications a JOIN teams tm USING (team_id) WHERE a.tournament_id = 3 ORDER BY 1;

SET SESSION AUTHORIZATION cap_kozlov;
\echo '[ERR] A2 повторная подача заявки «Северного ветра» на зимний кубок'
CALL sp_submit_application(3, ARRAY[1, 2, 3, 4, 5], ARRAY[1, 2, 3, 4, 5], NULL);
RESET SESSION AUTHORIZATION;

SET SESSION AUTHORIZATION cap_romanov;
\echo '[ERR] A3 заявка «Звезды» с игроком 1, уже заявленным «Северным ветром» (откат всей операции)'
CALL sp_submit_application(3, ARRAY[15, 16, 17, 18, 1], ARRAY[1, 2, 3, 4, 5], NULL);
\echo '[ERR] A4 заявка на осенний кубок с закрытым приёмом'
CALL sp_submit_application(2, ARRAY[15, 16, 17, 18, 19], ARRAY[1, 2, 3, 4, 5], NULL);
\echo '[ERR] A5 состав из 3 игроков'
CALL sp_submit_application(3, ARRAY[15, 16, 17], ARRAY[1, 2, 3], NULL);
RESET SESSION AUTHORIZATION;
\echo 'проверка A3: заявки «Звезды» на зимний кубок нет, ожидается 0'
SELECT COUNT(*) AS star_applications FROM applications WHERE tournament_id = 3 AND team_id = 3;

SET SESSION AUTHORIZATION org_ivanov;
\echo '[ERR] A6 организатор не является капитаном'
CALL sp_submit_application(3, ARRAY[15, 16, 17, 18, 19], ARRAY[1, 2, 3, 4, 5], NULL);
RESET SESSION AUTHORIZATION;

SET SESSION AUTHORIZATION cap_medvedev;
\echo '[OK] A7 капитан «Метеора» подаёт черновик заявки 13 с обновлённым составом'
CALL sp_submit_application(3, ARRAY[29, 30, 31, 32, 33, 34], ARRAY[1, 4, 5, 8, 10, 9], NULL);
RESET SESSION AUTHORIZATION;
SELECT application_id, status, (SELECT COUNT(*) FROM roster_entries r WHERE r.application_id = 13) AS roster
FROM applications WHERE application_id = 13;

\echo '================ Процедура sp_send_protocol'
SET SESSION AUTHORIZATION ref_sidorov;
\echo '[ERR] S1 судья Сидоров отправляет протокол чужого матча 14'
CALL sp_send_protocol(14);
RESET SESSION AUTHORIZATION;
UPDATE protocols SET home_score = 2 WHERE protocol_id = 14;
SET SESSION AUTHORIZATION ref_orlov;
\echo '[ERR] S2 счёт 2:0 не совпадает с голами в событиях 1:0'
CALL sp_send_protocol(14);
RESET SESSION AUTHORIZATION;
UPDATE protocols SET home_score = 1 WHERE protocol_id = 14;
SET SESSION AUTHORIZATION ref_orlov;
\echo '[OK] S3 судья Орлов отправляет протокол 14'
CALL sp_send_protocol(14);
\echo '[ERR] S4 повторная отправка протокола 14'
CALL sp_send_protocol(14);
RESET SESSION AUTHORIZATION;
SELECT p.protocol_id, p.status AS protocol_status, m.status AS match_status
FROM protocols p JOIN matches m USING (match_id) WHERE p.protocol_id = 14;

\echo '================ Процедура sp_confirm_protocol'
SET SESSION AUTHORIZATION cap_kozlov;
\echo '[ERR] C1 капитан «Северного ветра» подтверждает протокол чужого матча 13'
CALL sp_confirm_protocol(13, 'confirmed');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION cap_gusev;
\echo '[OK] C2 капитан «Атланта» подтверждает протокол 13: обе команды согласны'
CALL sp_confirm_protocol(13, 'confirmed');
RESET SESSION AUTHORIZATION;
SELECT p.protocol_id, p.status AS protocol_status, m.status AS match_status
FROM protocols p JOIN matches m USING (match_id) WHERE p.protocol_id = 13;
\echo 'турнирная таблица после утверждения протокола 13 (у «Торпедо-Любителя» +3 очка)'
SELECT place, team, played, won, drawn, lost, goals_for, goals_against, points FROM fn_tournament_table(2);
SET SESSION AUTHORIZATION cap_novikov;
\echo '[ERR] C3 повторное решение по уже утверждённому протоколу 13'
CALL sp_confirm_protocol(13, 'confirmed');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION cap_romanov;
\echo '[ERR] C4 спор по протоколу 14 без обоснования'
CALL sp_confirm_protocol(14, 'disputed');
\echo '[OK] C5 капитан «Звезды» оспаривает протокол 14 с обоснованием'
CALL sp_confirm_protocol(14, 'disputed', 'Гол засчитан после окончания основного времени');
RESET SESSION AUTHORIZATION;
SELECT p.protocol_id, p.status AS protocol_status, m.status AS match_status
FROM protocols p JOIN matches m USING (match_id) WHERE p.protocol_id = 14;

\echo '================ Процедура sp_reschedule_match'
SET SESSION AUTHORIZATION org_belova;
\echo '[ERR] R1 организатор Белова переносит матч чужого турнира'
CALL sp_reschedule_match(16, '2026-12-12 13:00+03', 'Покрытие отремонтировано');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION org_ivanov;
\echo '[OK] R2 перенос отложенного матча 16 на новую дату'
CALL sp_reschedule_match(16, '2026-12-12 13:00+03', 'Покрытие манежа отремонтировано, матч назначен на 12.12');
\echo '[ERR] R3 перенос уже утверждённого матча 7'
CALL sp_reschedule_match(7, '2026-12-12 15:00+03', 'Ошибка в календаре');
\echo '[ERR] R4 перенос без причины'
CALL sp_reschedule_match(15, '2026-12-06 11:00+03', '  ');
\echo '[ERR] R5 перенос матча 15 на 28.11 12:00: «Атлант» играет в 11:00 (бизнес-правило 8)'
CALL sp_reschedule_match(15, '2026-11-28 12:00+03', 'Перенос по просьбе команд');
\echo '[OK] R6 отмена матча 15 с причиной'
CALL sp_reschedule_match(15, NULL, 'Команда «Атлант» снялась с турнира', TRUE);
RESET SESSION AUTHORIZATION;
SELECT match_id, to_char(scheduled_at AT TIME ZONE 'Europe/Moscow', 'DD.MM.YYYY HH24:MI') AS starts_at, status, postpone_reason
FROM matches WHERE match_id IN (15, 16) ORDER BY 1;

\echo '================ Триггер 2: журнал статусов, накопленный проверками'
SELECT history_id, entity_type, entity_id, old_status, new_status, changed_by, comment
FROM status_history ORDER BY history_id;

ROLLBACK;
\echo 'Транзакция откачена: база возвращена к исходному тестовому набору'
SELECT COUNT(*) AS history_rows_after_rollback FROM status_history;
