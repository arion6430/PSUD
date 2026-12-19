-- =====================================================================
-- ЛигаСпорт: физическая структура базы данных
-- СУБД: PostgreSQL 18
-- Источник: логическая модель ПР № 5 (13 сущностей, 17 связей)
-- Изменения ПР № 8: столбец db_login (организаторы, судьи, игроки), таблица status_history
-- Изменения курсовой работы: необязательные дата рождения игрока и контакты судьи
-- (их нет в открытом наборе StatsBomb), тип события own_goal, индексы внешних
-- ключей, представления v_match_calendar, v_open_protocols, v_player_stats
-- Повторный запуск безопасен: существующие таблицы удаляются
-- =====================================================================

BEGIN;

DROP VIEW IF EXISTS v_match_calendar, v_open_protocols, v_player_stats;
DROP TABLE IF EXISTS status_history, player_stats, standings, protocol_confirmations, match_events,
    protocols, matches, roster_entries, applications, teams, players,
    tournaments, referees, organizers CASCADE;

-- ---------------------------------------------------------------------
-- 1. Участники: организаторы и судьи
-- ---------------------------------------------------------------------

CREATE TABLE organizers (
    organizer_id  INTEGER      GENERATED ALWAYS AS IDENTITY,
    full_name     VARCHAR(150) NOT NULL,
    phone         VARCHAR(20)  NOT NULL,
    email         VARCHAR(254) NOT NULL,
    organization  VARCHAR(200),
    db_login      VARCHAR(63),
    CONSTRAINT pk_organizers PRIMARY KEY (organizer_id),
    CONSTRAINT uq_organizers_email UNIQUE (email),
    CONSTRAINT uq_organizers_db_login UNIQUE (db_login),
    CONSTRAINT ck_organizers_email CHECK (email LIKE '_%@_%._%'),
    CONSTRAINT ck_organizers_phone CHECK (phone ~ '^\+?[0-9 ()-]{7,20}$')
);

CREATE TABLE referees (
    referee_id    INTEGER      GENERATED ALWAYS AS IDENTITY,
    full_name     VARCHAR(150) NOT NULL,
    phone         VARCHAR(20),
    email         VARCHAR(254),
    qualification VARCHAR(50)  NOT NULL,
    db_login      VARCHAR(63),
    CONSTRAINT pk_referees PRIMARY KEY (referee_id),
    CONSTRAINT uq_referees_email UNIQUE (email),
    CONSTRAINT uq_referees_db_login UNIQUE (db_login),
    CONSTRAINT ck_referees_email CHECK (email LIKE '_%@_%._%'),
    CONSTRAINT ck_referees_phone CHECK (phone ~ '^\+?[0-9 ()-]{7,20}$')
);

-- ---------------------------------------------------------------------
-- 2. Турниры
-- ---------------------------------------------------------------------

CREATE TABLE tournaments (
    tournament_id     INTEGER      GENERATED ALWAYS AS IDENTITY,
    organizer_id      INTEGER      NOT NULL,
    name              VARCHAR(150) NOT NULL,
    sport             VARCHAR(50)  NOT NULL,
    format            VARCHAR(20)  NOT NULL,
    start_date        DATE         NOT NULL,
    end_date          DATE         NOT NULL,
    registration_open BOOLEAN      NOT NULL DEFAULT FALSE,
    status            VARCHAR(20)  NOT NULL DEFAULT 'draft',
    CONSTRAINT pk_tournaments PRIMARY KEY (tournament_id),
    CONSTRAINT fk_tournaments_organizer FOREIGN KEY (organizer_id)
        REFERENCES organizers (organizer_id) ON DELETE RESTRICT,
    CONSTRAINT uq_tournaments_name_start UNIQUE (name, start_date),
    CONSTRAINT ck_tournaments_dates CHECK (end_date >= start_date),
    CONSTRAINT ck_tournaments_format CHECK (format IN ('round_robin', 'knockout', 'mixed')),
    CONSTRAINT ck_tournaments_status CHECK (status IN ('draft', 'registration', 'in_progress', 'finished', 'cancelled'))
);

-- ---------------------------------------------------------------------
-- 3. Игроки и команды
-- ---------------------------------------------------------------------

CREATE TABLE players (
    player_id  INTEGER      GENERATED ALWAYS AS IDENTITY,
    full_name  VARCHAR(150) NOT NULL,
    birth_date DATE,
    position   VARCHAR(30),
    db_login   VARCHAR(63),
    CONSTRAINT pk_players PRIMARY KEY (player_id),
    CONSTRAINT uq_players_db_login UNIQUE (db_login),
    CONSTRAINT ck_players_birth_date CHECK (birth_date BETWEEN DATE '1920-01-01' AND CURRENT_DATE)
);

CREATE TABLE teams (
    team_id           INTEGER      GENERATED ALWAYS AS IDENTITY,
    captain_player_id INTEGER      NOT NULL,
    name              VARCHAR(100) NOT NULL,
    city              VARCHAR(100),
    created_date      DATE         NOT NULL DEFAULT CURRENT_DATE,
    CONSTRAINT pk_teams PRIMARY KEY (team_id),
    CONSTRAINT fk_teams_captain FOREIGN KEY (captain_player_id)
        REFERENCES players (player_id) ON DELETE RESTRICT,
    CONSTRAINT uq_teams_name UNIQUE (name),
    CONSTRAINT uq_teams_captain UNIQUE (captain_player_id)
);

-- ---------------------------------------------------------------------
-- 4. Заявки и составы
-- ---------------------------------------------------------------------

CREATE TABLE applications (
    application_id INTEGER     GENERATED ALWAYS AS IDENTITY,
    tournament_id  INTEGER     NOT NULL,
    team_id        INTEGER     NOT NULL,
    submitted_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    status         VARCHAR(20) NOT NULL DEFAULT 'draft',
    CONSTRAINT pk_applications PRIMARY KEY (application_id),
    CONSTRAINT fk_applications_tournament FOREIGN KEY (tournament_id)
        REFERENCES tournaments (tournament_id) ON DELETE RESTRICT,
    CONSTRAINT fk_applications_team FOREIGN KEY (team_id)
        REFERENCES teams (team_id) ON DELETE RESTRICT,
    CONSTRAINT uq_applications_tournament_team UNIQUE (tournament_id, team_id),
    CONSTRAINT ck_applications_status CHECK (status IN ('draft', 'submitted', 'approved', 'rejected'))
);

CREATE TABLE roster_entries (
    application_id INTEGER  NOT NULL,
    player_id      INTEGER  NOT NULL,
    shirt_number   SMALLINT NOT NULL,
    CONSTRAINT pk_roster_entries PRIMARY KEY (application_id, player_id),
    CONSTRAINT fk_roster_application FOREIGN KEY (application_id)
        REFERENCES applications (application_id) ON DELETE CASCADE,
    CONSTRAINT fk_roster_player FOREIGN KEY (player_id)
        REFERENCES players (player_id) ON DELETE RESTRICT,
    CONSTRAINT uq_roster_shirt_number UNIQUE (application_id, shirt_number),
    CONSTRAINT ck_roster_shirt_number CHECK (shirt_number BETWEEN 1 AND 99)
);

-- ---------------------------------------------------------------------
-- 5. Матчи
-- ---------------------------------------------------------------------

CREATE TABLE matches (
    match_id        INTEGER      GENERATED ALWAYS AS IDENTITY,
    tournament_id   INTEGER      NOT NULL,
    referee_id      INTEGER      NOT NULL,
    home_team_id    INTEGER      NOT NULL,
    away_team_id    INTEGER      NOT NULL,
    scheduled_at    TIMESTAMPTZ  NOT NULL,
    venue           VARCHAR(150) NOT NULL,
    round_no        SMALLINT     NOT NULL,
    status          VARCHAR(20)  NOT NULL DEFAULT 'scheduled',
    postpone_reason TEXT,
    CONSTRAINT pk_matches PRIMARY KEY (match_id),
    CONSTRAINT fk_matches_tournament FOREIGN KEY (tournament_id)
        REFERENCES tournaments (tournament_id) ON DELETE RESTRICT,
    CONSTRAINT fk_matches_referee FOREIGN KEY (referee_id)
        REFERENCES referees (referee_id) ON DELETE RESTRICT,
    CONSTRAINT fk_matches_home_team FOREIGN KEY (home_team_id)
        REFERENCES teams (team_id) ON DELETE RESTRICT,
    CONSTRAINT fk_matches_away_team FOREIGN KEY (away_team_id)
        REFERENCES teams (team_id) ON DELETE RESTRICT,
    CONSTRAINT uq_matches_home_time UNIQUE (home_team_id, scheduled_at),
    CONSTRAINT uq_matches_away_time UNIQUE (away_team_id, scheduled_at),
    CONSTRAINT ck_matches_teams_differ CHECK (home_team_id <> away_team_id),
    CONSTRAINT ck_matches_round CHECK (round_no > 0),
    CONSTRAINT ck_matches_status CHECK (status IN ('scheduled', 'played', 'confirmed', 'postponed', 'cancelled', 'under_review')),
    CONSTRAINT ck_matches_reason CHECK (status NOT IN ('postponed', 'cancelled') OR postpone_reason IS NOT NULL)
);

-- ---------------------------------------------------------------------
-- 6. Протоколы, события и подтверждения
-- ---------------------------------------------------------------------

CREATE TABLE protocols (
    protocol_id INTEGER     GENERATED ALWAYS AS IDENTITY,
    match_id    INTEGER     NOT NULL,
    home_score  SMALLINT    NOT NULL DEFAULT 0,
    away_score  SMALLINT    NOT NULL DEFAULT 0,
    status      VARCHAR(20) NOT NULL DEFAULT 'draft',
    filled_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_protocols PRIMARY KEY (protocol_id),
    CONSTRAINT fk_protocols_match FOREIGN KEY (match_id)
        REFERENCES matches (match_id) ON DELETE RESTRICT,
    CONSTRAINT uq_protocols_match UNIQUE (match_id),
    CONSTRAINT ck_protocols_scores CHECK (home_score >= 0 AND away_score >= 0),
    CONSTRAINT ck_protocols_status CHECK (status IN ('draft', 'sent', 'disputed', 'approved', 'annulled'))
);

CREATE TABLE match_events (
    event_id    INTEGER      GENERATED ALWAYS AS IDENTITY,
    protocol_id INTEGER      NOT NULL,
    player_id   INTEGER      NOT NULL,
    event_type  VARCHAR(20)  NOT NULL,
    minute      SMALLINT     NOT NULL,
    comment     VARCHAR(500),
    CONSTRAINT pk_match_events PRIMARY KEY (event_id),
    CONSTRAINT fk_events_protocol FOREIGN KEY (protocol_id)
        REFERENCES protocols (protocol_id) ON DELETE CASCADE,
    CONSTRAINT fk_events_player FOREIGN KEY (player_id)
        REFERENCES players (player_id) ON DELETE RESTRICT,
    CONSTRAINT ck_events_type CHECK (event_type IN ('goal', 'own_goal', 'assist', 'yellow_card', 'red_card', 'substitution')),
    CONSTRAINT ck_events_minute CHECK (minute BETWEEN 0 AND 150)
);

CREATE TABLE protocol_confirmations (
    confirmation_id INTEGER      GENERATED ALWAYS AS IDENTITY,
    protocol_id     INTEGER      NOT NULL,
    team_id         INTEGER      NOT NULL,
    decision        VARCHAR(10)  NOT NULL,
    comment         VARCHAR(500),
    decided_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT pk_protocol_confirmations PRIMARY KEY (confirmation_id),
    CONSTRAINT fk_confirmations_protocol FOREIGN KEY (protocol_id)
        REFERENCES protocols (protocol_id) ON DELETE CASCADE,
    CONSTRAINT fk_confirmations_team FOREIGN KEY (team_id)
        REFERENCES teams (team_id) ON DELETE RESTRICT,
    CONSTRAINT uq_confirmations_protocol_team UNIQUE (protocol_id, team_id),
    CONSTRAINT ck_confirmations_decision CHECK (decision IN ('confirmed', 'disputed')),
    CONSTRAINT ck_confirmations_dispute_comment CHECK (decision = 'confirmed' OR comment IS NOT NULL)
);

-- ---------------------------------------------------------------------
-- 7. Агрегаты: турнирная таблица и статистика игроков
-- ---------------------------------------------------------------------

CREATE TABLE standings (
    application_id INTEGER  NOT NULL,
    won            SMALLINT NOT NULL DEFAULT 0,
    drawn          SMALLINT NOT NULL DEFAULT 0,
    lost           SMALLINT NOT NULL DEFAULT 0,
    goals_for      SMALLINT NOT NULL DEFAULT 0,
    goals_against  SMALLINT NOT NULL DEFAULT 0,
    CONSTRAINT pk_standings PRIMARY KEY (application_id),
    CONSTRAINT fk_standings_application FOREIGN KEY (application_id)
        REFERENCES applications (application_id) ON DELETE CASCADE,
    CONSTRAINT ck_standings_non_negative CHECK (won >= 0 AND drawn >= 0 AND lost >= 0
                                                AND goals_for >= 0 AND goals_against >= 0)
);

CREATE TABLE player_stats (
    application_id INTEGER  NOT NULL,
    player_id      INTEGER  NOT NULL,
    matches_played SMALLINT NOT NULL DEFAULT 0,
    goals          SMALLINT NOT NULL DEFAULT 0,
    assists        SMALLINT NOT NULL DEFAULT 0,
    yellow_cards   SMALLINT NOT NULL DEFAULT 0,
    red_cards      SMALLINT NOT NULL DEFAULT 0,
    CONSTRAINT pk_player_stats PRIMARY KEY (application_id, player_id),
    CONSTRAINT fk_player_stats_roster FOREIGN KEY (application_id, player_id)
        REFERENCES roster_entries (application_id, player_id) ON DELETE CASCADE,
    CONSTRAINT ck_player_stats_non_negative CHECK (matches_played >= 0 AND goals >= 0 AND assists >= 0
                                                   AND yellow_cards >= 0 AND red_cards >= 0)
);

-- ---------------------------------------------------------------------
-- 8. Журнал изменения статусов (ПР № 8, заполняется триггером)
-- ---------------------------------------------------------------------

CREATE TABLE status_history (
    history_id  INTEGER      GENERATED ALWAYS AS IDENTITY,
    entity_type VARCHAR(20)  NOT NULL,
    entity_id   INTEGER      NOT NULL,
    old_status  VARCHAR(20),
    new_status  VARCHAR(20)  NOT NULL,
    changed_by  VARCHAR(63)  NOT NULL DEFAULT session_user,
    changed_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    comment     TEXT,
    CONSTRAINT pk_status_history PRIMARY KEY (history_id),
    CONSTRAINT ck_status_history_entity CHECK (entity_type IN ('match', 'protocol', 'application'))
);

CREATE INDEX ix_status_history_entity ON status_history (entity_type, entity_id);

-- ---------------------------------------------------------------------
-- 9. Индексы внешних ключей и частых условий отбора (курсовая работа)
--    Внешние ключи, уже входящие первым столбцом в PRIMARY KEY или UNIQUE,
--    отдельного индекса не требуют.
-- ---------------------------------------------------------------------

CREATE INDEX ix_tournaments_organizer   ON tournaments (organizer_id);
CREATE INDEX ix_applications_team       ON applications (team_id);
CREATE INDEX ix_roster_player           ON roster_entries (player_id);
CREATE INDEX ix_matches_tournament_time ON matches (tournament_id, scheduled_at);
CREATE INDEX ix_matches_referee_time    ON matches (referee_id, scheduled_at);
CREATE INDEX ix_events_protocol         ON match_events (protocol_id);
CREATE INDEX ix_events_player           ON match_events (player_id);
CREATE INDEX ix_confirmations_team      ON protocol_confirmations (team_id);
CREATE INDEX ix_player_stats_player     ON player_stats (player_id);

-- ---------------------------------------------------------------------
-- 10. Представления для пользовательского интерфейса (курсовая работа)
--     security_invoker: представление выполняется с правами вызывающего,
--     поэтому привилегии ролей и политики RLS продолжают действовать.
-- ---------------------------------------------------------------------

-- Календарь матчей с командами, судьёй и результатом протокола (FR-04, FR-05)
CREATE VIEW v_match_calendar WITH (security_invoker = true) AS
SELECT m.match_id, m.tournament_id, t.name AS tournament, m.round_no, m.scheduled_at, m.venue,
       m.status, m.postpone_reason, m.referee_id, r.full_name AS referee,
       m.home_team_id, h.name AS home, m.away_team_id, a.name AS away,
       p.protocol_id, p.home_score, p.away_score, p.status AS protocol_status
FROM matches m
JOIN tournaments t ON t.tournament_id = m.tournament_id
JOIN teams h       ON h.team_id = m.home_team_id
JOIN teams a       ON a.team_id = m.away_team_id
JOIN referees r    ON r.referee_id = m.referee_id
LEFT JOIN protocols p ON p.match_id = m.match_id;

-- Матчи, время которых наступило, а протокол не утверждён (FR-10)
CREATE VIEW v_open_protocols WITH (security_invoker = true) AS
SELECT c.*, t.organizer_id
FROM v_match_calendar c
JOIN tournaments t ON t.tournament_id = c.tournament_id
WHERE c.scheduled_at <= now()
  AND c.status NOT IN ('postponed', 'cancelled')
  AND (c.protocol_id IS NULL OR c.protocol_status IN ('draft', 'sent', 'disputed'));

-- Статистика игроков турнира с командой (FR-09, FR-12)
CREATE VIEW v_player_stats WITH (security_invoker = true) AS
SELECT a.tournament_id, ps.application_id, ps.player_id, pl.full_name AS player, tm.name AS team,
       ps.matches_played, ps.goals, ps.assists, ps.yellow_cards, ps.red_cards
FROM player_stats ps
JOIN applications a ON a.application_id = ps.application_id
JOIN players pl     ON pl.player_id = ps.player_id
JOIN teams tm       ON tm.team_id = a.team_id;

COMMIT;
