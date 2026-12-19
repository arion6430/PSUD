# СОДЕРЖАНИЕ {-}

# ВВЕДЕНИЕ {-}

Целью данной практической работы является формирование навыков преобразования разработанной логической модели данных в физическую структуру реляционной базы данных средствами выбранной СУБД, включая определение таблиц, типов данных, первичных и внешних ключей, ограничений целостности и правил ссылочной целостности.

В настоящей работе логическая модель системы «ЛигаСпорт», утверждённая в практической работе № 5, реализована в СУБД PostgreSQL в виде SQL-скрипта 01_create_tables.sql. Скрипт выполнен на пустой базе данных, после чего проведена проверка всех содержательных ограничений на допустимых и ошибочных данных.

# Физическое проектирование базы данных системы «ЛигаСпорт»

## Выбор СУБД

Для реализации проекта выбрана СУБД PostgreSQL версии 18.

Выбор обоснован следующим:

- выбранная СУБД является свободно распространяемой реляционной СУБД и доступна для установки на учебные и рабочие компьютеры без ограничений лицензии;
- поддерживаются все средства, необходимые на последующих этапах проекта: ограничения CHECK, UNIQUE и FOREIGN KEY с правилами удаления, функции и хранимые процедуры на языке PL/pgSQL, триггеры, роли и права доступа;
- имеются типы данных, точно соответствующие семантике атрибутов модели: DATE, TIMESTAMPTZ (дата и время с часовым поясом), BOOLEAN, а также регулярные выражения в ограничениях CHECK;
- для этой СУБД существуют драйверы подключения для всех распространённых языков программирования, а также средства администрирования (psql, pgAdmin), что упрощает разработку приложения и диагностику.

Версия 18 указана потому, что на ней выполнялась проверка скрипта; скрипт использует только возможности, доступные начиная с PostgreSQL 10 (столбцы GENERATED ALWAYS AS IDENTITY).

## Система именования объектов

В проекте принята единая система именования:

- имена таблиц записываются латиницей в нижнем регистре через подчёркивание во множественном числе (organizers, tournaments, roster_entries);
- имена столбцов совпадают с именами атрибутов логической модели практической работы № 5 (full_name, start_date, shirt_number);
- первичный ключ имеет имя вида «сущность_id» (tournament_id, match_id), внешний ключ называется так же, как первичный ключ родительской таблицы, либо отражает роль связи (home_team_id, away_team_id, captain_player_id);
- ограничения имеют явные имена с префиксом типа: pk_ для первичных ключей, fk_ для внешних ключей, uq_ для ограничений уникальности, ck_ для ограничений CHECK (например, ck_tournaments_dates);
- допустимые значения статусов и типов хранятся латинскими кодами (draft, approved, goal, yellow_card), их отображение на русском языке выполняется приложением.

Явные имена ограничений позволяют по сообщению СУБД сразу понять, какое правило нарушено.

## Физическое описание таблиц

Логическая модель реализована тринадцатью таблицами. Состав столбцов, их типы, обязательность и участие в ключах приведены в @tbl:cols; сведения получены из системного каталога созданной базы данных.

| Таблица | Столбец | Тип | NULL | Ключ |
|---|---|---|---|---|
| organizers | organizer_id | INTEGER | нет | PK |
|  | full_name | VARCHAR(150) | нет |  |
|  | phone | VARCHAR(20) | нет |  |
|  | email | VARCHAR(254) | нет | UQ |
|  | organization | VARCHAR(200) | да |  |
| referees | referee_id | INTEGER | нет | PK |
|  | full_name | VARCHAR(150) | нет |  |
|  | phone | VARCHAR(20) | нет |  |
|  | email | VARCHAR(254) | нет | UQ |
|  | qualification | VARCHAR(50) | нет |  |
| tournaments | tournament_id | INTEGER | нет | PK |
|  | organizer_id | INTEGER | нет | FK |
|  | name | VARCHAR(150) | нет | UQ |
|  | sport | VARCHAR(50) | нет |  |
|  | format | VARCHAR(20) | нет |  |
|  | start_date | DATE | нет | UQ |
|  | end_date | DATE | нет |  |
|  | registration_open | BOOLEAN | нет |  |
|  | status | VARCHAR(20) | нет |  |
| players | player_id | INTEGER | нет | PK |
|  | full_name | VARCHAR(150) | нет |  |
|  | birth_date | DATE | нет |  |
|  | position | VARCHAR(30) | да |  |
| %%pagebreak%% | | | | |
| teams | team_id | INTEGER | нет | PK |
|  | captain_player_id | INTEGER | нет | UQ, FK |
|  | name | VARCHAR(100) | нет | UQ |
|  | city | VARCHAR(100) | да |  |
|  | created_date | DATE | нет |  |
| applications | application_id | INTEGER | нет | PK |
|  | tournament_id | INTEGER | нет | UQ, FK |
|  | team_id | INTEGER | нет | UQ, FK |
|  | submitted_at | TIMESTAMPTZ | нет |  |
|  | status | VARCHAR(20) | нет |  |
| roster_entries | application_id | INTEGER | нет | UQ, PK, FK |
|  | player_id | INTEGER | нет | PK, FK |
|  | shirt_number | SMALLINT | нет | UQ |
| matches | match_id | INTEGER | нет | PK |
|  | tournament_id | INTEGER | нет | FK |
|  | referee_id | INTEGER | нет | FK |
|  | home_team_id | INTEGER | нет | UQ, FK |
|  | away_team_id | INTEGER | нет | UQ, FK |
|  | scheduled_at | TIMESTAMPTZ | нет | UQ |
|  | venue | VARCHAR(150) | нет |  |
|  | round_no | SMALLINT | нет |  |
|  | status | VARCHAR(20) | нет |  |
|  | postpone_reason | TEXT | да |  |
| %%pagebreak%% | | | | |
| protocols | protocol_id | INTEGER | нет | PK |
|  | match_id | INTEGER | нет | UQ, FK |
|  | home_score | SMALLINT | нет |  |
|  | away_score | SMALLINT | нет |  |
|  | status | VARCHAR(20) | нет |  |
|  | filled_at | TIMESTAMPTZ | нет |  |
| match_events | event_id | INTEGER | нет | PK |
|  | protocol_id | INTEGER | нет | FK |
|  | player_id | INTEGER | нет | FK |
|  | event_type | VARCHAR(20) | нет |  |
|  | minute | SMALLINT | нет |  |
|  | comment | VARCHAR(500) | да |  |
| protocol_confirmations | confirmation_id | INTEGER | нет | PK |
|  | protocol_id | INTEGER | нет | UQ, FK |
|  | team_id | INTEGER | нет | UQ, FK |
|  | decision | VARCHAR(10) | нет |  |
|  | comment | VARCHAR(500) | да |  |
|  | decided_at | TIMESTAMPTZ | нет |  |
| %%pagebreak%% | | | | |
| standings | application_id | INTEGER | нет | PK, FK |
|  | won | SMALLINT | нет |  |
|  | drawn | SMALLINT | нет |  |
|  | lost | SMALLINT | нет |  |
|  | goals_for | SMALLINT | нет |  |
|  | goals_against | SMALLINT | нет |  |
| player_stats | application_id | INTEGER | нет | PK, FK |
|  | player_id | INTEGER | нет | PK, FK |
|  | matches_played | SMALLINT | нет |  |
|  | goals | SMALLINT | нет |  |
|  | assists | SMALLINT | нет |  |
|  | yellow_cards | SMALLINT | нет |  |
|  | red_cards | SMALLINT | нет |  |

: Столбцы таблиц базы данных {#tbl:cols}

В столбце «Ключ» обозначено: PK первичный ключ, FK внешний ключ, UQ участие в ограничении уникальности.

## Обоснование типов данных

Типы данных выбраны по смыслу хранимых значений:

- идентификаторы имеют тип INTEGER с автоматической генерацией значений (GENERATED ALWAYS AS IDENTITY), поскольку диапазона до двух миллиардов достаточно для любительских лиг, а ручная запись идентификаторов запрещена;
- счёт, минута события, игровой номер, номер тура и показатели статистики имеют тип SMALLINT, поскольку значения целые и невелики;
- даты рождения, начала и окончания турнира хранятся типом DATE, а моменты времени (начало матча, подача заявки, заполнение протокола, решение капитана) хранятся типом TIMESTAMPTZ, чтобы время сравнивалось корректно независимо от часового пояса;
- признак открытого приёма заявок имеет тип BOOLEAN;
- телефон хранится строкой VARCHAR(20), а не числом: над номером не выполняются арифметические операции, и он может содержать знак «+», пробелы, скобки и дефисы;
- длины строк выбраны по реальным данным: VARCHAR(254) для адреса электронной почты (предельная длина адреса по стандарту), VARCHAR(150) для ФИО и названий турниров, VARCHAR(20) для кодов статусов; для причины переноса матча выбран тип TEXT, поскольку её длина заранее не ограничена.

## Первичные ключи

Каждая из тринадцати таблиц имеет первичный ключ. Одиннадцать таблиц используют суррогатный ключ с автоматической генерацией. Таблица roster_entries (состав заявки) имеет составной первичный ключ (application_id, player_id), который исключает повторное включение игрока в одну заявку. Таблица player_stats имеет такой же составной ключ, а таблица standings использует в качестве первичного ключа внешний ключ application_id, что реализует связь «один к одному» с заявкой.

## Внешние ключи и правила ссылочной целостности

Реализовано семнадцать внешних ключей, соответствующих семнадцати связям логической модели. Правила удаления представлены в @tbl:fk.

| Внешний ключ | Ссылка | При удалении | Обоснование |
|---|---|---|---|
| tournaments.organizer_id | organizers | RESTRICT | Турнир является исторически значимым объектом и не должен исчезать при удалении учётной записи организатора |
| teams.captain_player_id | players | RESTRICT | Нельзя удалить игрока, пока он является капитаном; сначала назначается новый капитан |
| applications.tournament_id | tournaments | RESTRICT | Удаление турнира с заявками уничтожило бы историю участия |
| applications.team_id | teams | RESTRICT | История заявок команды сохраняется |
| roster_entries.application_id | applications | CASCADE | Состав является частью заявки и без неё не имеет смысла |
| roster_entries.player_id | players | RESTRICT | Нельзя удалить игрока, заявленного за команду |
| matches.tournament_id | tournaments | RESTRICT | Сыгранные матчи являются историей турнира |
| matches.referee_id | referees | RESTRICT | Матч не может остаться без судьи |
| matches.home_team_id | teams | RESTRICT | Матч не может остаться без команды хозяев |
| matches.away_team_id | teams | RESTRICT | Матч не может остаться без команды гостей |
| protocols.match_id | matches | RESTRICT | Матч с протоколом нельзя удалить, результат сохраняется |
| %%pagebreak%% | | | |
| match_events.protocol_id | protocols | CASCADE | События являются частью протокола |
| match_events.player_id | players | RESTRICT | Нельзя удалить игрока, участвовавшего в событиях матча |
| protocol_confirmations.protocol_id | protocols | CASCADE | Подтверждения являются частью протокола |
| protocol_confirmations.team_id | teams | RESTRICT | Решение команды по протоколу сохраняется |
| standings.application_id | applications | CASCADE | Строка таблицы является агрегатом заявки и пересчитывается системой |
| player_stats (application_id, player_id) | roster_entries | CASCADE | Статистика является агрегатом по игроку в составе и пересчитывается системой |

: Внешние ключи и правила удаления {#tbl:fk}

Каскадное удаление применено только к пяти связям, где дочерние записи являются частью родительской (состав заявки, события и подтверждения протокола) либо вычисляемым агрегатом (строка таблицы, статистика игрока). Для всех связей с исторически значимыми данными выбрано правило RESTRICT: удаление родительской записи запрещается, пока на неё есть ссылки. Правило при изменении ключа не задавалось явно (по умолчанию NO ACTION), поскольку суррогатные ключи генерируются системой и не изменяются.

## Ограничения NOT NULL, UNIQUE и CHECK

Ограничение NOT NULL установлено для всех ключевых столбцов. Обязательными объявлены также атрибуты, без которых объект не имеет смысла (ФИО, телефон, название, даты турнира, время и место матча, счёт, тип и минута события, решение по протоколу), и все статусы. Необязательными оставлены только сведения, которые действительно могут отсутствовать: организация организатора, амплуа игрока, город команды, причина переноса матча и комментарии.

Ограничения уникальности приведены в @tbl:uq.

| Ограничение | Столбцы | Правило предметной области |
|---|---|---|
| uq_organizers_email, uq_referees_email | email | Адрес электронной почты используется как логин учётной записи |
| uq_tournaments_name_start | name, start_date | Не может быть двух одноимённых турниров с одной датой начала |
| uq_teams_name | name | Название команды уникально в лиге |
| uq_teams_captain | captain_player_id | Игрок может быть капитаном только одной команды |
| uq_applications_tournament_team | tournament_id, team_id | Команда подаёт не более одной заявки на турнир |
| uq_roster_shirt_number | application_id, shirt_number | Игровые номера в одной заявке не повторяются |
| uq_matches_home_time, uq_matches_away_time | home_team_id, scheduled_at; away_team_id, scheduled_at | Команда не может играть два матча в одно время в одной роли |
| uq_protocols_match | match_id | У матча не более одного протокола |
| uq_confirmations_protocol_team | protocol_id, team_id | Каждая команда подтверждает протокол один раз |

: Ограничения уникальности {#tbl:uq}

Основные ограничения CHECK приведены в @tbl:ck.

| Ограничение | Условие | Правило предметной области |
|---|---|---|
| ck_tournaments_dates | end_date >= start_date | Турнир не заканчивается раньше, чем начинается |
| ck_tournaments_format, ck_tournaments_status | значение из списка | Допустимы только предусмотренные форматы и статусы турнира |
| ck_organizers_phone, ck_referees_phone | шаблон телефона | Телефон содержит от 7 до 20 цифр и допустимых знаков |
| ck_organizers_email, ck_referees_email | шаблон адреса | Адрес содержит символ «@» и домен |
| ck_players_birth_date | дата в разумном диапазоне | Дата рождения не позже текущей даты |
| ck_roster_shirt_number | от 1 до 99 | Допустимый диапазон игровых номеров |
| ck_matches_teams_differ | home_team_id <> away_team_id | Команда не может играть сама с собой |
| ck_matches_round | round_no > 0 | Номер тура положителен |
| ck_matches_reason | перенос или отмена только с причиной | Требование FR-11 |
| ck_protocols_scores | счёт не меньше нуля | Бизнес-правило о неотрицательном счёте |
| ck_events_type, ck_events_minute | тип из списка, минута от 0 до 150 | Допустимые события и продолжительность матча с дополнительным временем |
| ck_confirmations_dispute_comment | оспаривание только с комментарием | Капитан обязан указать причину спора |
| ck_standings_non_negative, ck_player_stats_non_negative | показатели не меньше нуля | Бизнес-правило о неотрицательной статистике |

: Ограничения CHECK {#tbl:ck}

Всего в базе создано 11 ограничений уникальности и 22 ограничения CHECK; каждое из них соответствует правилу предметной области, формальных проверок вида «идентификатор больше нуля» нет.

Бизнес-правила, затрагивающие несколько таблиц, декларативными ограничениями выразить нельзя, поэтому они будут реализованы серверной логикой (функциями и триггерами) в следующих практических работах: игрок выступает в турнире только за одну команду; событие матча допускается только для игрока из состава участвующей команды; заявка подаётся только на турнир с открытым приёмом; команда не назначается на два матча одновременно в разных ролях (хозяев и гостей); допустимые переходы статусов матча и протокола.

## Результаты проверки выполнения скрипта

Проверка воспроизводимости выполнена следующим образом: создана новая пустая база данных ligasport, выполнен файл 01_create_tables.sql с параметром остановки при первой ошибке (ON_ERROR_STOP). Скрипт завершился без ошибок с кодом 0. Повторный запуск скрипта на той же базе также завершился без ошибок, поскольку в его начале существующие таблицы удаляются, а создание выполняется в одной транзакции.

После выполнения в базе по данным системного каталога созданы 13 таблиц, 13 первичных ключей, 17 внешних ключей, 11 ограничений уникальности и 22 ограничения CHECK, что соответствует структуре, описанной в настоящем отчёте.

## Результаты проверки ограничений

Для проверки ограничений подготовлен скрипт pr6_constraint_tests.sql. Для каждого содержательного ограничения выполнялся допустимый сценарий, который должен быть принят, и сценарий нарушения, который должен быть отклонён. Результаты приведены в @tbl:tests.

| № | Сценарий | Ожидание | Результат |
|---|---|---|---|
| T01 | Добавление организатора, судьи и игроков | Принято | Принято |
| T02 | Повторный адрес электронной почты организатора | Отклонено | Отклонено: uq_organizers_email |
| T03 | Телефон «abc» | Отклонено | Отклонено: ck_organizers_phone |
| T04 | Судья без квалификации | Отклонено | Отклонено: NOT NULL qualification |
| T05 | Турнир с корректными датами | Принято | Принято |
| %%pagebreak%% | | | |
| T06 | Дата окончания раньше даты начала | Отклонено | Отклонено: ck_tournaments_dates |
| T07 | Ссылка на несуществующего организатора | Отклонено | Отклонено: fk_tournaments_organizer |
| T08 | Недопустимый формат турнира | Отклонено | Отклонено: ck_tournaments_format |
| T09 | Две команды с разными капитанами | Принято | Принято |
| T10 | Игрок капитан двух команд | Отклонено | Отклонено: uq_teams_captain |
| T11 | Повторное название команды | Отклонено | Отклонено: uq_teams_name |
| T12 | Заявки двух команд на турнир | Принято | Принято |
| T13 | Повторная заявка команды на тот же турнир | Отклонено | Отклонено: uq_applications_tournament_team |
| T14 | Состав заявок | Принято | Принято |
| T15 | Повторный игровой номер в заявке | Отклонено | Отклонено: uq_roster_shirt_number |
| T16 | Игровой номер 150 | Отклонено | Отклонено: ck_roster_shirt_number |
| T17 | Матч двух команд | Принято | Принято |
| T18 | Команда играет сама с собой | Отклонено | Отклонено: ck_matches_teams_differ |
| T19 | Команда хозяев занята в это же время | Отклонено | Отклонено: uq_matches_home_time |
| T20 | Перенос матча без причины | Отклонено | Отклонено: ck_matches_reason |
| T21 | Перенос матча с причиной | Принято | Принято |
| T22 | Протокол и событие матча | Принято | Принято |
| T23 | Отрицательный счёт | Отклонено | Отклонено: ck_protocols_scores |
| T24 | Второй протокол того же матча | Отклонено | Отклонено: uq_protocols_match |
| T25 | Событие на 200-й минуте | Отклонено | Отклонено: ck_events_minute |
| T26 | Подтверждение протокола командой | Принято | Принято |
| %%pagebreak%% | | | |
| T27 | Оспаривание без комментария | Отклонено | Отклонено: ck_confirmations_dispute_comment |
| T28 | Повторное подтверждение той же командой | Отклонено | Отклонено: uq_confirmations_protocol_team |
| T29 | Запись агрегатов таблицы и статистики | Принято | Принято |
| T30 | Статистика игрока вне состава заявки | Отклонено | Отклонено: fk_player_stats_roster |
| T31 | Удаление турнира, на который есть ссылки | Отклонено | Отклонено: RESTRICT fk_applications_tournament |
| T32 | Удаление игрока, на которого есть ссылки | Отклонено | Отклонено: RESTRICT fk_teams_captain |
| T33 | Удаление черновика заявки с составом | Принято, состав удалён | Принято: строк состава было 1, стало 0 |

: Результаты проверки ограничений {#tbl:tests}

Все 11 допустимых сценариев выполнены успешно, все 22 сценария нарушения отклонены СУБД с сообщением о нарушении именно того ограничения, которое проверялось. После проверки тестовые данные удаляются, и база остаётся пустой и готовой к наполнению.

## Соответствие логической модели

Физическая структура полностью соответствует логической модели практической работы № 5: каждая из тринадцати сущностей реализована таблицей, каждый атрибут реализован столбцом, идентификаторы реализованы первичными ключами, альтернативные ключи реализованы ограничениями UNIQUE, каждая из семнадцати связей реализована внешним ключом. Ассоциативная сущность «Состав заявки» реализована отдельной таблицей с составным ключом. Обязательность связей со стороны дочерних сущностей отражена ограничением NOT NULL у внешних ключей. Кардинальность «один к одному» у связей матча с протоколом и заявки со строкой таблицы обеспечена уникальностью внешнего ключа.

Физические имена таблиц отличаются от имён сущностей только множественным числом, имена столбцов совпадают с именами атрибутов. Изменения в логическую модель не вносились.

# ЗАКЛЮЧЕНИЕ {-}

В ходе выполнения практической работы логическая модель системы «ЛигаСпорт» реализована в СУБД PostgreSQL 18. Разработан SQL-скрипт 01_create_tables.sql, создающий тринадцать таблиц с первичными ключами, семнадцатью внешними ключами, одиннадцатью ограничениями уникальности и двадцатью двумя ограничениями CHECK. Для каждой связи выбрано обоснованное правило удаления: каскадное удаление применено только к составным частям и вычисляемым агрегатам, для исторически значимых данных удаление запрещено.

Скрипт выполнен на пустой базе данных без ошибок и может быть выполнен повторно. Проверка ограничений на 33 сценариях подтвердила, что допустимые данные принимаются, а данные, нарушающие правила предметной области, отклоняются СУБД. Полученная физическая схема является основой для наполнения базы данных, разработки SQL-запросов и серверной логики в следующих практических работах.

# ПРИЛОЖЕНИЕ {-}

## Фрагменты SQL-скрипта создания базы данных {-}

Ниже приведены фрагменты скрипта 01_create_tables.sql для основных таблиц; полный скрипт представлен отдельным файлом.

```sql {#lst:create caption="Создание таблиц tournaments, roster_entries, matches и protocol_confirmations"}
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
%%pagebreak%%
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
%%pagebreak%%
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
```

Фрагменты иллюстрируют реализацию внешних ключей с правилами удаления, составного первичного ключа, ограничений уникальности и проверок CHECK.
