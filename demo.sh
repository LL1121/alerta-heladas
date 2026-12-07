#!/usr/bin/env bash
# Levanta la demo del sistema de alerta de heladas.
# Uso:
#   bash demo.sh            # API + gateway UDP + RPC (simulador a mano)
#   bash demo.sh --helada   # igual, y además corre la noche fría sola
# Variables opcionales:
#   DEMO_CLAVE=mi-clave     # fija la clave de productor_demo
#   PUERTO=8000             # puerto HTTP de Django
#   PRONOSTICO_MODO=demo    # por defecto; no necesita internet
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
PUERTO="${PUERTO:-8000}"
API="http://127.0.0.1:${PUERTO}"
export PRONOSTICO_MODO="${PRONOSTICO_MODO:-demo}"
export PRONOSTICO_DEMO_MINIMA="${PRONOSTICO_DEMO_MINIMA:--2}"

MODO_HELADA=0
for arg in "$@"; do
  case "$arg" in
    --helada) MODO_HELADA=1 ;;
    --help|-h)
      echo "Uso: bash demo.sh [--helada]"
      exit 0
      ;;
  esac
done

if [[ -d .venv ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
  PYTHON=python
elif ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "No encontré Python. Instalá Python 3.12+ o creá un .venv."
  exit 1
fi

echo "==> Migraciones y datos de demo (PRONOSTICO_MODO=${PRONOSTICO_MODO})"
"$PYTHON" manage.py migrate -v0
CREAR_SALIDA="$("$PYTHON" manage.py crear_demo --reiniciar 2>&1)"
echo "$CREAR_SALIDA"
CLAVE="$(printf '%s\n' "$CREAR_SALIDA" | sed -n 's/.*Clave (anotala): //p' | tail -n1)"
if [[ -z "$CLAVE" && -n "${DEMO_CLAVE:-}" ]]; then
  CLAVE="$DEMO_CLAVE"
fi

limpiar() {
  echo
  echo "Demo detenida."
  # Mata los hijos del script (runserver, gateway, rpc, simulador)
  jobs -p 2>/dev/null | xargs -r kill 2>/dev/null || true
}
trap limpiar EXIT

echo "==> Django en ${API}"
"$PYTHON" manage.py runserver "0.0.0.0:${PUERTO}" &
# Espera a que el puerto responda (máx ~15 s)
for _ in $(seq 1 30); do
  if "$PYTHON" -c "import urllib.request; urllib.request.urlopen('${API}/login/', timeout=1)" 2>/dev/null; then
    break
  fi
  sleep 0.5
done

echo "==> Gateway UDP :9999"
"$PYTHON" estaciones/gateway_udp.py --puerto 9999 --api "$API" &
echo "==> Servidor XML-RPC :9000"
"$PYTHON" manage.py servidor_rpc --puerto 9000 &

echo
echo "============================================================"
echo "  Panel:     ${API}/panel/"
echo "  Usuario:   productor_demo"
if [[ -n "$CLAVE" ]]; then
  echo "  Clave:     ${CLAVE}"
else
  echo "  Clave:     (la que imprimió crear_demo arriba, o DEMO_CLAVE)"
fi
echo "------------------------------------------------------------"
echo "  Alertas:   HELADAS_USUARIO=productor_demo HELADAS_CLAVE='…' \\"
echo "             $PYTHON clientes/cliente_alertas.py"
echo "  Noche fría:$PYTHON estaciones/simulador.py --escenario helada --intervalo 1.5"
echo "  RPC:       $PYTHON clientes/cliente_rpc.py"
echo "============================================================"

if [[ "$MODO_HELADA" -eq 1 ]]; then
  echo
  echo "==> Escenario helada (alerta ALTO esperada en < 60 s)"
  sleep 1
  "$PYTHON" estaciones/simulador.py --escenario helada --intervalo 1.5 --transporte udp &
fi

echo
echo "Ctrl+C para cortar todo."
wait
