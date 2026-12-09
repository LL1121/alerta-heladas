# Guion de defensa — Alerta temprana de heladas

Proyecto final de **Programación III** (tecnicatura, Mendoza).
API cliente–servidor funcionando, con demo en vivo desde el panel.

---

## 1. Arranque desde cero

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
bash demo.sh
```

`demo.sh` levanta Django (`DEMO_MODO=1`), gateway UDP, XML-RPC y el **simulador continuo**
en comportamiento NORMAL. Los botones del panel cambian el escenario en vivo.

### Credenciales (solo demo local)

| Usuario | Clave | Ve |
|---|---|---|
| `admin_demo` | `admin_demo` | Todas las fincas, `/admin/`, controles de simulación |
| `productor_demo` | `productor_demo` | Solo Los Álamos y El Carrizal + simulación |

`productor_otro` existe con La Llave (clave al azar) para demostrar el aislamiento de roles;
no hace falta loguearse con él.

En producción las claves salen de `DEMO_CLAVE_*` o se generan al azar (nunca fijas en el repo).

---

## 2. Guion corto con los botones (≈ 2 minutos)

1. Entrá al panel como `admin_demo` / `admin_demo`.
2. Verificá **Modo demostración**: en Normal las fincas quedan en BAJO (mínima de
   pronóstico demo suave, ~6 °C; no es un modelo científico).
3. Dejá correr unos segundos: perfiles distintos (Tupungato más frío).
4. Pulsá **Helada (ALTO)**. El simulador cambia de curva y el pronóstico demo baja
   bajo cero; en menos de un minuto Los Álamos pasa MEDIO → ALTO (banner + toast).
   La alerta sale por el pipeline real, no se inserta a mano.
5. Pulsá **Estación caída**: Tupungato queda “sin lecturas”.
6. Pulsá **Sensor fuera de rango**: el servidor rechaza la lectura (400).
7. Pulsá **API pronóstico caída**: la mínima muestra fallback / sin datos.
8. Pulsá **Probar notificación** (consola; ntfy solo si hay tópico).
9. Pulsá **Resetear demo** → vuelve a normal y limpia alertas/lecturas.
10. Salí y entrá como `productor_demo`: solo ve Los Álamos y El Carrizal (no La Llave).

---

## 3. Mapa de procesos

| Proceso | Puerto | Rol |
|---|---|---|
| `manage.py runserver` | 8000 | API + panel |
| `gateway_udp.py` | 9999/UDP | Estaciones → HTTP |
| `servidor_rpc.py` | 9000 | XML-RPC |
| `simulador.py --continuo` | — | Lee `/api/demo/escenario/` y manda lecturas |

---

## 4. Qué señalar en el código (por TP)

| TP | Archivo | Concepto |
|---|---|---|
| TP4 UDP | `estaciones/simulador.py`, `gateway_udp.py` | `SOCK_DGRAM`, gateway UDP→HTTP |
| TP5 RPC | `servidor_rpc.py`, `cliente_rpc.py` | `SimpleXMLRPCServer` |
| Django templates | `panel.html`, `login.html` | forms, CSRF, polling |
| DRF + Token | `permisos.py`, `/api/token/` | `EsEstacion` / `EsProductorOAdmin` |
| Regla de riesgo | `riesgo.py` | modelo simple, no científico |
| Demo viva | `heladas/demo.py`, `/api/demo/simular/` | escenario en BD; simulador reacciona |

### Pronóstico en modo demo

Con `PRONOSTICO_MODO=demo` la mínima sigue el escenario del panel (normal ≈ 6 °C,
medio ≈ 1,5 °C, helada ≤ 0 °C). Está documentado: no pretende ser Open-Meteo real.

### CSRF en producción

El panel manda `X-CSRFToken` (cookie `csrftoken` + respaldo de plantilla).
`CSRF_TRUSTED_ORIGINS` incluye `https://heladas.lyntrix.com.ar` y
`SECURE_PROXY_SSL_HEADER` confía en Caddy/Cloudflare.

---

## 5. Honestidad sobre el modelo

La regla de riesgo **no es un modelo científico**. Usa temperatura, tendencia,
punto de rocío y mínima de Open-Meteo (o fija según escenario en modo demo).

---

## 6. Capturas

Ver `docs/capturas/`:

- `login.png` — ingreso
- `panel_inicio.png` — panel en normal + modo demostración (BAJO)
- `panel_alerta.png` — banner / toast / ALTO tras Helada
- `panel_productor.png` — vista de `productor_demo` (solo sus fincas)
