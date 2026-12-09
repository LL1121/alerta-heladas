#!/usr/bin/env bash
# Levanta la demo del sistema de alerta de heladas.
# Uso:
#   bash demo.sh              # API + gateway + RPC + simulador continuo (NORMAL)
#   bash demo.sh --helada     # igual, y deja el escenario en helada al arrancar
# Variables:
#   DEMO_MODO=1               # por defecto; habilita controles del panel
#   PRONOSTICO_MODO=demo      # por defecto; no necesita internet
#   PUERTO=8000
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
PUERTO="${PUERTO:-8000}"
API="http://127.0.0.1:${PUERTO}"
export DEMO_MODO="${DEMO_MODO:-1}"
# Claves sencillas SOLO para la demo local de aula (en el servidor salen al azar)
export DEMO_CLAVE_ADMIN="${DEMO_CLAVE_ADMIN:-admin_demo}"
export DEMO_CLAVE_PRODUCTOR="${DEMO_CLAVE_PRODUCTOR:-productor_demo}"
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

echo "==> Migraciones y datos de demo (DEMO_MODO=${DEMO_MODO}, PRONOSTICO_MODO=${PRONOSTICO_MODO})"
"$PYTHON" manage.py migrate -v0
CREAR_SALIDA="$("$PYTHON" manage.py crear_demo --reiniciar 2>&1)"
echo "$CREAR_SALIDA"

limpiar() {
  echo
  echo "Demo detenida."
  jobs -p 2>/dev/null | xargs -r kill 2>/dev/null || true
}
trap limpiar EXIT

echo "==> Django en ${API}"
"$PYTHON" manage.py runserver "0.0.0.0:${PUERTO}" &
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
echo "==> Simulador continuo (escenario vivo desde el panel)"
"$PYTHON" estaciones/simulador.py --continuo --intervalo 1.5 --semilla 42 --transporte udp --api "$API" &

if [[ "$MODO_HELADA" -eq 1 ]]; then
  sleep 2
  echo "==> Activando escenario helada vía API"
  "$PYTHON" - <<PY
import requests
s = requests.Session()
s.post('${API}/login/', data={'username':'admin_demo','password':'admin_demo'})
# login view needs CSRF — use token auth instead
r = requests.post('${API}/api/token/', json={'username':'admin_demo','password':'admin_demo'})
token = r.json()['token']
requests.post('${API}/api/demo/simular/', json={'accion':'helada'},
              headers={'Authorization': f'Token {token}'})
print('Escenario: helada')
PY
fi

echo
echo "============================================================"
echo "  Panel:          ${API}/panel/"
echo "  Admin (todo):   admin_demo / admin_demo"
echo "  Productor:      productor_demo / productor_demo"
echo "  Django admin:   ${API}/admin/"
echo "------------------------------------------------------------"
echo "  Credenciales SOLO para demo local de aula."
echo "  Controles: sección «Modo demo / Simulación» del panel."
echo "  Alertas:   HELADAS_USUARIO=productor_demo HELADAS_CLAVE=productor_demo \\"
echo "             $PYTHON clientes/cliente_alertas.py"
echo "  RPC:       $PYTHON clientes/cliente_rpc.py"
echo "============================================================"
echo
echo "Ctrl+C para cortar todo."
wait
