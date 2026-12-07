#!/bin/sh
# Migra y junta estáticos antes de gunicorn. El gateway y el simulador
# arrancan con RUN_MIGRATIONS=0 para no competir por la base.
set -eu

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  intento=0
  until python manage.py migrate --noinput; do
    intento=$((intento + 1))
    if [ "$intento" -ge 30 ]; then
      echo "No pude migrar tras ${intento} intentos." >&2
      exit 1
    fi
    echo "Postgres no responde (intento ${intento}). Reintento en 2s."
    sleep 2
  done
  python manage.py collectstatic --noinput
fi

exec "$@"
