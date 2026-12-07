# Guion de defensa — Alerta temprana de heladas

Proyecto final de **Programación III** (tecnicatura, Mendoza).
API cliente–servidor funcionando, con demo en vivo en menos de un minuto.

---

## 1. Arranque desde cero (PC nueva)

Requisitos: Python 3.12 o 3.13.

```bash
git clone <url-del-repo>
cd alerta-heladas
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Arranca API + gateway UDP + XML-RPC (sin internet: PRONOSTICO_MODO=demo)
bash demo.sh --helada
```

El script imprime la URL del panel, el usuario `productor_demo` y la clave
generada en el momento (o la de `DEMO_CLAVE` si la definiste).

**Opcional — push al celular (apagado por defecto):**

```bash
export NTFY_TOPICO=heladas-demo-tu-nombre
# Abrí la app ntfy y suscribite a ese tópico; reiniciá demo.sh
```

**Opcional — MCP (TP optativo):**

```bash
pip install -r requirements-opcional.txt
# Obtener token del productor tras el login:
#   curl -X POST http://127.0.0.1:8000/api/token/ -d 'username=productor_demo&password=…'
HELADAS_TOKEN=… python clientes/mcp_heladas.py
```

---

## 2. Mapa de terminales

| Terminal | Proceso | Qué demuestra |
|---|---|---|
| 1 | `bash demo.sh --helada` | Django + gateway UDP + RPC (+ simulador si `--helada`) |
| 2 | Navegador → `/panel/` | Templates Django, Session auth, polling JSON |
| 3 | `cliente_alertas.py` | Cliente REST con Token auth (TP9) |
| 4 | `cliente_rpc.py` | Cliente XML-RPC (TP5) — opcional si ya corriste `--helada` |

Con `bash demo.sh --helada` alcanza la Terminal 1 + el navegador: en menos de
60 s aparece la alerta ALTO en Tupungato.

---

## 3. Qué señalar en el código (por TP)

| TP / Unidad | Archivo | Qué mirar |
|---|---|---|
| TP4 · Sockets UDP | `estaciones/simulador.py` (`enviar_udp`) | `socket.SOCK_DGRAM`, `sendto`, `recvfrom` |
| TP4 · Gateway | `estaciones/gateway_udp.py` | `bind`, traduce UDP→HTTP con Token |
| TP5 · XML-RPC | `heladas/management/commands/servidor_rpc.py` | `SimpleXMLRPCServer`, `register_function` |
| TP5 · Cliente RPC | `clientes/cliente_rpc.py` | `xmlrpc.client.ServerProxy` |
| Django templates/forms | `heladas/templates/heladas/login.html`, `panel.html` | `{% csrf_token %}`, `LoginView` |
| JsonResponse / API | `heladas/views.py` (`datos_panel`) | Un endpoint para todo el panel |
| DRF | `heladas/serializers.py`, `views.py` | `@api_view`, validación de rango |
| DRF + Token | `heladas/permisos.py`, `/api/token/` | `EsEstacion` vs `EsProductorOAdmin` |
| Regla de riesgo | `heladas/riesgo.py` (docstring) | Modelo simple, no científico; puntos |
| Open-Meteo | `heladas/pronostico.py` | Caché en BD, fallback offline / demo |
| MCP optativo | `clientes/mcp_heladas.py` | Otro cliente REST, herramientas IA |

---

## 4. Flujo de la demo en vivo (≈ 1 minuto)

1. `bash demo.sh --helada` → anotá la clave.
2. Abrí `http://127.0.0.1:8000/panel/` e ingresá con `productor_demo`.
3. En la consola del simulador aparece la temperatura bajando en Tupungato.
4. El panel pinta la tarjeta en amarillo (MEDIO) y luego en rojo (ALTO) con pulso.
5. (Opcional) En otra terminal: `HELADAS_USUARIO=productor_demo HELADAS_CLAVE='…' python clientes/cliente_alertas.py` → la alerta llega en color.
6. (Opcional) `python clientes/cliente_rpc.py` → `Finca Los Álamos: ALTO …`.

---

## 5. Honestidad sobre el modelo

La regla de riesgo **no es un modelo científico**. Usa temperatura, tendencia,
punto de rocío (Magnus) y la mínima de Open-Meteo (o una mínima fija en modo
demo) con un sistema de puntos documentado en `heladas/riesgo.py`. Sirve para
demostrar el pipeline cliente–servidor y disparar una alerta en vivo, no para
tomar decisiones agronómicas reales.

---

## 6. Capturas

Ver `docs/capturas/`:

- `login.png` — pantalla de ingreso
- `panel_inicio.png` — panel sin alertas / inicio
- `panel_alerta.png` — panel con alerta ALTO en vivo
