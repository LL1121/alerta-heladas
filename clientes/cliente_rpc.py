"""Cliente XML-RPC (Unidad 1, TP5): consulta el riesgo llamando funciones remotas."""
import sys
import xmlrpc.client

IP_SERVIDOR = sys.argv[1] if len(sys.argv) > 1 else 'localhost'
PUERTO = 9000

proxy = xmlrpc.client.ServerProxy(f'http://{IP_SERVIDOR}:{PUERTO}/', allow_none=True)

try:
    for finca in proxy.listar_fincas():
        riesgo = proxy.riesgo_finca(finca)
        print(f"{riesgo['finca']}: {riesgo['nivel']} {riesgo.get('temperatura', '')}")
    print('Alertas activas:', proxy.alertas_activas() or 'ninguna')
except ConnectionRefusedError:
    print("No se pudo conectar. ¿Está levantado 'python manage.py servidor_rpc'?")
