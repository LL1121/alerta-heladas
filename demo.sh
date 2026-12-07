#!/usr/bin/env bash
# Levanta todo para la demo: API Django, gateway UDP y servidor RPC.
# El simulador se corre aparte, en otra terminal, para que se vea en vivo.
set -e
cd "$(dirname "$0")"
source .venv/bin/activate

python manage.py migrate -v0
python manage.py crear_demo --reiniciar

trap 'kill $(jobs -p) 2>/dev/null; echo; echo "Demo detenida."' EXIT
python manage.py runserver 0.0.0.0:8000 &
sleep 2
python estaciones/gateway_udp.py --puerto 9999 --api http://127.0.0.1:8000 &
python manage.py servidor_rpc --puerto 9000 &

echo
echo "Panel:        http://127.0.0.1:8000/panel/  (usuario productor_demo)"
echo "Alertas:      python clientes/cliente_alertas.py"
echo "Noche fría:   python estaciones/simulador.py --escenario helada"
echo "RPC:          python clientes/cliente_rpc.py"
echo "Ctrl+C para cortar todo."
wait
