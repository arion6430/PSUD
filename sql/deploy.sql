-- Полное развёртывание базы ЛигаСпорт из SQL-скриптов.
-- Запуск: psql -d ligasport -v ON_ERROR_STOP=1 -f deploy.sql
-- Порядок учитывает зависимости: структура -> данные -> функции -> процедуры -> триггеры -> роли.
\ir 01_create_tables.sql
\ir 02_insert_data.sql
\ir 02b_open_data.sql
\ir 04_functions.sql
\ir 05_procedures.sql
\ir 06_triggers.sql
\ir 07_roles.sql
