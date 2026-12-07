-- =============================================================================
-- Base y rol dedicados de alerta-heladas en postgres_core (una sola vez)
-- =============================================================================
-- No crea un Postgres nuevo: usa el contenedor central `postgres_core`.
-- La clave de abajo es un placeholder. Reemplazala al ejecutar, con la misma
-- que DB_PASSWORD. No commitees una clave real.
--
--   sed "s/placeholder_seguro/${DB_PASSWORD}/" docs/deploy/init.sql \
--     | docker exec -i postgres_core psql -U postgres -v ON_ERROR_STOP=1
--
-- Django crea las tablas al arrancar (migrate en el entrypoint).
-- El backup central de las 03:00 ya incluye esta base. No agregues otro.
-- =============================================================================

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'heladas_user') THEN
    CREATE ROLE heladas_user WITH LOGIN ENCRYPTED PASSWORD 'placeholder_seguro';
  ELSE
    ALTER ROLE heladas_user WITH LOGIN ENCRYPTED PASSWORD 'placeholder_seguro';
  END IF;
END
$$;

SELECT 'CREATE DATABASE heladas_db OWNER heladas_user'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'heladas_db')\gexec

GRANT ALL PRIVILEGES ON DATABASE heladas_db TO heladas_user;

\connect heladas_db

-- En PostgreSQL 15+ el rol de la app no puede crear tablas en public si no es dueño.
ALTER SCHEMA public OWNER TO heladas_user;
GRANT ALL ON SCHEMA public TO heladas_user;
