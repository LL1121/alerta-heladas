"""
OPCIONAL. Servidor MCP (TP3 optativo, Unidad 3): expone la API de heladas como herramientas
para que un asistente de IA pueda responder "¿hay riesgo de helada esta noche en Los Álamos?".

No toca la base de datos: es otro cliente más de la API REST, con el token del productor.
  pip install -r requirements-opcional.txt
  HELADAS_TOKEN=... python clientes/mcp_heladas.py      (transporte stdio)
"""
import os

import requests
from mcp.server.mcpserver import MCPServer

URL_API = os.environ.get('HELADAS_API', 'http://127.0.0.1:8000')
mcp = MCPServer('alerta-heladas')


def _get(ruta, **parametros):
    cabeceras = {'Authorization': f"Token {os.environ['HELADAS_TOKEN']}"}
    respuesta = requests.get(f'{URL_API}{ruta}', headers=cabeceras, params=parametros, timeout=5)
    respuesta.raise_for_status()
    return respuesta.json()


@mcp.tool()
def listar_fincas() -> list[str]:
    """Lista las fincas del productor con su departamento."""
    return [f"{f['nombre']} ({f['departamento']})" for f in _get('/api/fincas/')]


@mcp.tool()
def riesgo_de_helada(finca: str) -> dict:
    """Riesgo de helada actual (BAJO, MEDIO o ALTO) de una finca, con los motivos y la temperatura."""
    for f in _get('/api/fincas/'):
        if finca.lower() in f['nombre'].lower():
            return _get(f"/api/fincas/{f['id']}/riesgo/")
    return {'error': f'No encontré la finca {finca}'}


@mcp.tool()
def alertas_pendientes() -> list[dict]:
    """Alertas de helada que el productor todavía no marcó como atendidas."""
    return _get('/api/alertas/', pendientes='1')


if __name__ == '__main__':
    mcp.run()
