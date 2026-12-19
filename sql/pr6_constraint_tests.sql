-- Проверка ограничений физической схемы (ПР № 6).
-- Запуск: psql -d ligasport -f pr6_constraint_tests.sql (без ON_ERROR_STOP).
-- Строки с меткой [OK] должны выполниться, строки с меткой [ERR] должны быть отклонены СУБД.
-- В конце все тестовые данные удаляются.

\echo '[OK] T01 организатор, судья, игроки'
INSERT INTO organizers (full_name, phone, email, organization)
VALUES ('Иванов Олег Петрович', '+7 900 111-22-33', 'ivanov@liga.ru', 'Любительская лига');
INSERT INTO referees (full_name, phone, email, qualification)
VALUES ('Сидоров Пётр Андреевич', '+7 900 444-55-66', 'sidorov@liga.ru', 'первая категория');
INSERT INTO players (full_name, birth_date, position) VALUES
    ('Козлов Артём', '1998-04-12', 'нападающий'),
    ('Морозов Денис', '1995-09-30', 'защитник'),
    ('Волков Илья', '2000-01-05', 'вратарь');

\echo '[ERR] T02 UNIQUE: повторный email организатора'
INSERT INTO organizers (full_name, phone, email) VALUES ('Петров Иван', '+7 900 000-00-00', 'ivanov@liga.ru');

\echo '[ERR] T03 CHECK: некорректный телефон'
INSERT INTO organizers (full_name, phone, email) VALUES ('Петров Иван', 'abc', 'petrov@liga.ru');

\echo '[ERR] T04 NOT NULL: судья без квалификации'
INSERT INTO referees (full_name, phone, email) VALUES ('Без категории', '+7 900 000-00-01', 'nocat@liga.ru');

\echo '[OK] T05 турнир с корректными датами'
INSERT INTO tournaments (organizer_id, name, sport, format, start_date, end_date, registration_open, status)
VALUES (1, 'Весенний кубок', 'футбол', 'round_robin', '2027-03-01', '2027-05-31', TRUE, 'registration');

\echo '[ERR] T06 CHECK: дата окончания раньше даты начала'
INSERT INTO tournaments (organizer_id, name, sport, format, start_date, end_date)
VALUES (1, 'Осенний кубок', 'футбол', 'round_robin', '2027-10-01', '2027-09-01');

\echo '[ERR] T07 FK: несуществующий организатор'
INSERT INTO tournaments (organizer_id, name, sport, format, start_date, end_date)
VALUES (999, 'Зимний кубок', 'футбол', 'knockout', '2027-12-01', '2027-12-20');

\echo '[ERR] T08 CHECK: недопустимый формат турнира'
INSERT INTO tournaments (organizer_id, name, sport, format, start_date, end_date)
VALUES (1, 'Летний кубок', 'футбол', 'swiss', '2027-06-01', '2027-06-20');

\echo '[OK] T09 две команды с разными капитанами'
INSERT INTO teams (captain_player_id, name, city) VALUES (1, 'Стрела', 'Москва'), (2, 'Метеор', 'Тула');

\echo '[ERR] T10 UNIQUE: игрок капитан двух команд'
INSERT INTO teams (captain_player_id, name, city) VALUES (1, 'Комета', 'Москва');

\echo '[ERR] T11 UNIQUE: повторное название команды'
INSERT INTO teams (captain_player_id, name, city) VALUES (3, 'Стрела', 'Тверь');

\echo '[OK] T12 заявки команд на турнир'
INSERT INTO applications (tournament_id, team_id, status) VALUES (1, 1, 'submitted'), (1, 2, 'submitted');

\echo '[ERR] T13 UNIQUE: повторная заявка команды на тот же турнир'
INSERT INTO applications (tournament_id, team_id) VALUES (1, 1);

\echo '[OK] T14 состав заявки'
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (1, 1, 10), (1, 3, 1), (2, 2, 4);

\echo '[ERR] T15 UNIQUE: повторный игровой номер в одной заявке'
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (2, 3, 4);

\echo '[ERR] T16 CHECK: игровой номер вне диапазона 1..99'
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (2, 3, 150);

\echo '[OK] T17 матч'
INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id, scheduled_at, venue, round_no)
VALUES (1, 1, 1, 2, '2027-03-10 18:00+03', 'Стадион Юность', 1);

\echo '[ERR] T18 CHECK: команда играет сама с собой'
INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id, scheduled_at, venue, round_no)
VALUES (1, 1, 1, 1, '2027-03-17 18:00+03', 'Стадион Юность', 2);

\echo '[ERR] T19 UNIQUE: команда хозяев занята в это же время'
INSERT INTO matches (tournament_id, referee_id, home_team_id, away_team_id, scheduled_at, venue, round_no)
VALUES (1, 1, 1, 2, '2027-03-10 18:00+03', 'Арена Север', 1);

\echo '[ERR] T20 CHECK: перенос матча без указания причины'
UPDATE matches SET status = 'postponed' WHERE match_id = 1;

\echo '[OK] T21 перенос матча с причиной'
UPDATE matches SET status = 'postponed', postpone_reason = 'Непригодное поле' WHERE match_id = 1;
UPDATE matches SET status = 'played', postpone_reason = NULL WHERE match_id = 1;

\echo '[OK] T22 протокол и событие'
INSERT INTO protocols (match_id, home_score, away_score, status) VALUES (1, 2, 1, 'sent');
INSERT INTO match_events (protocol_id, player_id, event_type, minute) VALUES (1, 1, 'goal', 23);

\echo '[ERR] T23 CHECK: отрицательный счёт'
UPDATE protocols SET away_score = -1 WHERE protocol_id = 1;

\echo '[ERR] T24 UNIQUE: второй протокол для того же матча'
INSERT INTO protocols (match_id) VALUES (1);

\echo '[ERR] T25 CHECK: минута события вне диапазона'
INSERT INTO match_events (protocol_id, player_id, event_type, minute) VALUES (1, 1, 'goal', 200);

\echo '[OK] T26 подтверждение протокола командой'
INSERT INTO protocol_confirmations (protocol_id, team_id, decision) VALUES (1, 1, 'confirmed');

\echo '[ERR] T27 CHECK: оспаривание без комментария'
INSERT INTO protocol_confirmations (protocol_id, team_id, decision) VALUES (1, 2, 'disputed');

\echo '[ERR] T28 UNIQUE: повторное подтверждение той же командой'
INSERT INTO protocol_confirmations (protocol_id, team_id, decision) VALUES (1, 1, 'confirmed');

\echo '[OK] T29 агрегаты'
INSERT INTO standings (application_id, won, goals_for, goals_against) VALUES (1, 1, 2, 1);
INSERT INTO player_stats (application_id, player_id, matches_played, goals) VALUES (1, 1, 1, 1);

\echo '[ERR] T30 FK: статистика игрока, отсутствующего в составе заявки'
INSERT INTO player_stats (application_id, player_id) VALUES (2, 1);

\echo '[ERR] T31 RESTRICT: удаление турнира, на который ссылаются заявки и матчи'
DELETE FROM tournaments WHERE tournament_id = 1;

\echo '[ERR] T32 RESTRICT: удаление игрока, на которого ссылаются команда, состав и события'
DELETE FROM players WHERE player_id = 1;

\echo '[OK] T33 CASCADE: удаление черновика заявки удаляет её состав'
INSERT INTO teams (captain_player_id, name, city) VALUES (3, 'Комета', 'Тверь') RETURNING team_id AS new_team \gset
INSERT INTO applications (tournament_id, team_id) VALUES (1, :new_team) RETURNING application_id AS new_app \gset
INSERT INTO roster_entries (application_id, player_id, shirt_number) VALUES (:new_app, 3, 7);
SELECT count(*) AS roster_rows_before FROM roster_entries WHERE application_id = :new_app;
DELETE FROM applications WHERE application_id = :new_app;
SELECT count(*) AS roster_rows_after FROM roster_entries WHERE application_id = :new_app;

\echo 'Очистка тестовых данных'
TRUNCATE player_stats, standings, protocol_confirmations, match_events, protocols, matches,
    roster_entries, applications, teams, players, tournaments, referees, organizers RESTART IDENTITY;
