# Deploy en el VPS (heladas.lyntrix.com.ar)

Usuario SSH con acceso a Docker, sin sudo. El proyecto queda en `~/apps/alerta-heladas`.

Caddy ya termina TLS con el certificado de origen de Cloudflare. Postgres es el contenedor `postgres_core` en la red `proxy_net`. El backup de las 03:00 ya cubre esa base: no hay script de backup en este repo.

Los contenedores no publican puertos. UDP no atraviesa Cloudflare, así que el gateway y el simulador solo se hablan dentro de `proxy_net`.

La demo local (`bash demo.sh`) no cambia: sin `DATABASE_URL` Django sigue en SQLite.

## 1. Código

```bash
mkdir -p ~/apps
git clone https://github.com/LL1121/alerta-heladas.git ~/apps/alerta-heladas
cd ~/apps/alerta-heladas
```

## 2. Variables (sin commitear)

```bash
cp .env.example .env
chmod 600 .env
CLAVE_DB="$(openssl rand -hex 24)"
CLAVE_DJANGO="$(openssl rand -hex 32)"
sed -i "s/^DB_PASSWORD=.*/DB_PASSWORD=${CLAVE_DB}/" .env
sed -i "s/^DJANGO_SECRET_KEY=.*/DJANGO_SECRET_KEY=${CLAVE_DJANGO}/" .env
```

`DJANGO_DEBUG` queda en `0`. `PRONOSTICO_MODO` queda en `online` (el modo demo del pronóstico no se activa). Dejá `API_HOST=heladas.lyntrix.com.ar`: el gateway reenvía por HTTP a `heladas_web`, y Django rechaza ese nombre porque tiene un guion bajo. `API_HOST` es el Host que manda en ese POST.

Si `openssl` no está:

```bash
CLAVE_DB="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
CLAVE_DJANGO="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
```

## 3. Base en postgres_core (una vez)

Sustituye el placeholder en el pipe. El archivo del repo no se modifica.

```bash
set -a
. ./.env
set +a
sed "s/placeholder_seguro/${DB_PASSWORD}/" docs/deploy/init.sql \
  | docker exec -i postgres_core psql -U postgres -v ON_ERROR_STOP=1
```

Si el superusuario de `postgres_core` no es `postgres`, cambialo en ese `-U`. El rol de la app es `heladas_user` y la base es `heladas_db`.

## 4. Caddy

El bloque está en `docs/deploy/Caddyfile.snippet`:

```
heladas.lyntrix.com.ar {
	import lyntrix_ssl
	reverse_proxy heladas_web:8000
}
```

Agregalo una vez al Caddyfile del Caddy central y recargá. Esto escribe por `docker exec` (el archivo montado se actualiza sin sudo):

```bash
CADDY="$(docker ps --format '{{.Names}}' | grep -Ei '^caddy$|caddy' | head -n1)"
echo "Caddy: ${CADDY}"
docker exec -i "${CADDY}" sh -c \
  'grep -q heladas.lyntrix.com.ar /etc/caddy/Caddyfile || cat >> /etc/caddy/Caddyfile' \
  < docs/deploy/Caddyfile.snippet
docker exec "${CADDY}" caddy reload --config /etc/caddy/Caddyfile
```

Si el contenedor no se llama como ese `grep`, usá el nombre que muestra `docker ps`. Si el config no es `/etc/caddy/Caddyfile`, mirá el mount:

```bash
docker inspect "${CADDY}" --format '{{range .Mounts}}{{println .Source "->" .Destination}}{{end}}'
```

En Cloudflare, `heladas.lyntrix.com.ar` tiene que apuntar a este VPS con la nube naranja. No abras puertos nuevos.

## 5. Levantar

```bash
cd ~/apps/alerta-heladas
docker compose up -d --build
docker inspect --format '{{.State.Health.Status}}' heladas_web
docker inspect --format '{{.State.Health.Status}}' heladas_gateway
```

Tiene que decir `healthy` en los dos. `heladas_web` corre gunicorn en el puerto 8000 de la red interna. `heladas_gateway` escucha UDP 9999 solo ahí. El entrypoint de `heladas_web` aplica `migrate` y `collectstatic`.

El sitio público es el panel (`/panel/`, login en `/login/`) y la API con token (`/api/token/` y `/api/`). El XML-RPC de la demo local no se levanta.

## 6. Usuario de demo y tokens (una vez)

```bash
docker compose exec heladas_web python manage.py crear_demo
```

La salida muestra la clave de `productor_demo` y el token de cada estación. Anotalos: un segundo `crear_demo` no los reimprime. Para ver los tokens de nuevo:

```bash
docker compose exec heladas_web python manage.py crear_demo --mostrar
```

Esos tokens quedan en el volumen `heladas_datos` (`/app/var/tokens_demo.json`), que el simulador también monta. No están en la imagen.

Panel: <https://heladas.lyntrix.com.ar/panel/>

## 7. Modo demo y simulador continuo

Con `DEMO_MODO=1` en `.env`, el panel muestra los botones de simulación (solo para `admin_demo`, `productor_demo` o staff, con login). `heladas_simulador` arranca con `docker compose up -d`, corre siempre en normal (`--continuo`, `restart: unless-stopped`) y consulta `/api/demo/escenario/` en cada ciclo. Al apretar "Helada (ALTO)", las estaciones mandan lecturas de pre-helada por UDP → gateway → API, y la alerta ALTO sale por la regla de riesgo en menos de un minuto. "Normal" o "Resetear" lo devuelve a la calma.

Para apagarlo: `DEMO_MODO=0` en `.env` y `docker compose up -d`. Para ver el simulador: `docker logs -f heladas_simulador`.

Las claves de `admin_demo` y `productor_demo` salen al azar en `crear_demo` (o de `DEMO_CLAVE_ADMIN` / `DEMO_CLAVE_PRODUCTOR`). No hay claves fijas en el servidor.

`PRONOSTICO_MODO` sigue en `online`. No lo pases a `demo` salvo que quieras una mínima fija en lugar de Open-Meteo; si lo hacés, `docker compose up -d` para recrear `heladas_web`.

## 8. Actualizar

```bash
cd ~/apps/alerta-heladas
git pull --ff-only
docker compose up -d --build
```

El entrypoint vuelve a migrar. No hace falta repetir el SQL ni `crear_demo`.

## 9. Bajar

```bash
docker compose down
```

Eso no toca `postgres_core` ni sus datos. El volumen `heladas_datos` (tokens) se conserva. `docker compose down -v` lo borra.
