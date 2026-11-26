-- Ульяновск Guide AI: отдельная роль и схема для приложения в своём Supabase.
-- Выполняется один раз при первом создании базы, последним среди миграций образа Supabase
-- (каталог docker-entrypoint-initdb.d/migrations, от имени supabase_admin).
--
-- Принцип наименьших привилегий:
--  * приложение подключается не суперпользователем, а ролью guide_app без права создавать роли и базы;
--  * все таблицы приложения лежат в схеме guide, а не в public. Схема не открыта ролям Supabase API
--    (anon, authenticated), поэтому даже если позже включить PostgREST, данные через него не видны.

\set guidepass `echo "$GUIDE_DB_PASSWORD"`

SELECT CASE WHEN length(:'guidepass') < 24
            THEN 1/0  -- остановить инициализацию: пароль не задан или слишком короткий
       END AS guide_password_check;

CREATE ROLE guide_app LOGIN PASSWORD :'guidepass'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    CONNECTION LIMIT 40;

CREATE SCHEMA guide AUTHORIZATION guide_app;
REVOKE ALL ON SCHEMA guide FROM PUBLIC;

-- Таблицы и служебная таблица миграций создаются в схеме guide
ALTER ROLE guide_app SET search_path = guide;
-- Защита от зависших запросов и транзакций
ALTER ROLE guide_app SET statement_timeout = '15s';
ALTER ROLE guide_app SET idle_in_transaction_session_timeout = '60s';

-- В public приложению ничего создавать не нужно
REVOKE CREATE ON SCHEMA public FROM guide_app;

-- Studio (роль postgres) видит данные приложения только на чтение. Правки каталога идут через
-- админку сайта: там проверка данных и журнал. Секреты сотрудников (хеши паролей, ключи 2FA,
-- сессии) Studio не показываются: это закрывает миграция 0002.
GRANT USAGE ON SCHEMA guide TO postgres;
-- В Supabase роль postgres по умолчанию читает любые таблицы (pg_read_all_data). Отбираем,
-- иначе ограничения ниже не действуют. Свои схемы Supabase postgres видит как владелец.
REVOKE pg_read_all_data FROM postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE guide_app IN SCHEMA guide GRANT SELECT ON TABLES TO postgres;
