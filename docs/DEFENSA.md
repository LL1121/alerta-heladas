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
| `productor_demo` | `productor_demo` | Solo sus fincas + controles de simulación |

---

## 2. Guion corto con los botones (≈ 2 minutos)

1. Entrá al panel como `admin_demo` / `admin_demo`.
2. Verificá la sección **Modo demo / Simulación** (solo con `DEMO_MODO=1`).
3. Dejá correr unos segundos: las tres fincas muestran perfiles distintos (Tupungato más frío).
4. Pulsá **Helada (ALTO)**. El simulador cambia de curva; en menos de un minuto
   la tarjeta de Los Álamos pasa MEDIO → ALTO, aparece el banner, un toast y (si no está
   silenciado) un beep. La alerta se creó por el pipeline real, no se insertó a mano.
5. Pulsá **Estación caída**: Tupungato queda “sin lecturas”.
6. Pulsá **Sensor fuera de rango**: el servidor rechaza la lectura (400).
7. Pulsá **API pronóstico caída**: la mínima muestra fallback / sin datos.
8. Pulsá **Probar notificación** (consola del servidor; ntfy solo si hay tópico).
9. Pulsá **Resetear demo** → vuelve a normal y limpia alertas/lecturas.
10. (Opcional) Salí y entrá como `productor_demo`: solo ve sus fincas.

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

### Simulador realista

Cada estación tiene perfil propio (Tupungato más frío). Curva nocturna no lineal,
random walk, rachas de viento y humedad ligada a la temperatura.
`--semilla N` hace las lecturas reproducibles.

---

## 5. Honestidad sobre el modelo

La regla de riesgo **no es un modelo científico**. Usa temperatura, tendencia,
punto de rocío y mínima de Open-Meteo (o fija en modo demo) con un sistema de puntos.

---

## 6. Capturas

Ver `docs/capturas/`:

- `login.png` — ingreso
- `panel_inicio.png` — panel en normal + sección de simulación
- `panel_alerta.png` — banner / toast / ALTO tras pulsar Helada
