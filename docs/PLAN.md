# Plan de implementación — Sistema de Alerta Temprana de Heladas

> **Proyecto final · Programación III · Tecnicatura · Mendoza, Argentina**
> Rama base: `wip/base-local` · Última revisión: 2026-12-07

---

## 1. Evaluación del código actual

### 1.1 Qué funciona

El commit inicial contiene una base sólida y funcional. La ejecución de la suite de tests confirma: **24/24 tests pasan, 0 fallos, 0 errores**.

| Componente | Estado |
|---|---|
| Modelos Django (`Productor`, `Finca`, `Estacion`, `Lectura`, `Pronostico`, `Alerta`) | ✅ Completo y migrado |
| Serializers DRF con validación de rango | ✅ |
| Endpoints API (lecturas, fincas, alertas, panel) | ✅ |
| Autenticación por token (DRF `TokenAuthentication`) | ✅ |
| Permisos diferenciados `EsEstacion` / `EsProductorOAdmin` | ✅ |
| Lógica de riesgo (`punto_de_rocio`, `tendencia_por_hora`, `calcular_riesgo`) | ✅ Documentada y no pretende ser científica |
| Integración Open-Meteo con caché y fallback offline | ✅ |
| Gateway UDP → HTTP (`estaciones/gateway_udp.py`) | ✅ |
| Simulador multi-hilo (`estaciones/simulador.py`) | ✅ |
| Servidor XML-RPC (`heladas/management/commands/servidor_rpc.py`) | ✅ |
| Cliente de consola (`clientes/cliente_alertas.py`) | ✅ |
| Panel web con actualización automática (fetch cada 2 s) | ✅ |
| Comando de gestión `crear_demo` (sin secretos en el repo) | ✅ |
| `demo.sh` que levanta todos los procesos | ✅ |
| Notificación opcional por `ntfy.sh` | ✅ Desactivada sin configurar |
| Servidor MCP opcional (`clientes/mcp_heladas.py`) | ⚠️ Importación rota (ver §1.2) |

### 1.2 Bugs confirmados

#### Bug 1 — `reversed()` sobre un slice de QuerySet (error 500 en producción)

**Archivo:** `heladas/views.py`, función `lista_lecturas`, línea 71.

```python
# Código actual — falla en tiempo de ejecución:
ultimas = lecturas.order_by('-fecha')[:limite]
return Response(LecturaSerializer(reversed(ultimas), many=True).data)
```

`reversed()` llama a `QuerySet.__reversed__()`, que Django prohíbe después de aplicar un slice (`AssertionError: Cannot reverse a query once a slice has been taken`). No hay test que llame a `/api/lecturas/ultimas/` directamente, por eso no se detectó.

**Corrección:**

```python
ultimas = list(lecturas.order_by('-fecha')[:limite])
return Response(LecturaSerializer(reversed(ultimas), many=True).data)
```

#### Bug 2 — Import incorrecto del SDK MCP

**Archivo:** `clientes/mcp_heladas.py`, línea 11.

```python
# Código actual — módulo inexistente en mcp >= 2:
from mcp.server.mcpserver import MCPServer
mcp = MCPServer('alerta-heladas')
```

El SDK MCP v2 expone `FastMCP` en `mcp.server.fastmcp`. El archivo no tiene tests propios.

**Corrección:**

```python
from mcp.server.fastmcp import FastMCP
mcp = FastMCP('alerta-heladas')
```

### 1.3 Problemas de calidad de código

| ID | Archivo | Descripción | Regla |
|---|---|---|---|
| Q1 | `heladas/permisos.py:21` | Import inline de `Finca` dentro de la función `fincas_visibles` | Regla `no-inline-imports` del equipo |
| Q2 | `central/settings.py:129` | La clave `MAILERS` no existe en Django; es letra muerta (el backend real sería `EMAIL_BACKEND`) | PEP 20, Clean Code |
| Q3 | `heladas/admin.py` | Archivo vacío: ningún modelo registrado; el admin no es usable | Incompleto |
| Q4 | `demo.sh:9` | Si `productor_demo` ya existe, `crear_demo` no recrea la clave ni la muestra; el profesor podría quedarse bloqueado en la demo | UX de demo |
| Q5 | `estaciones/simulador.py:49` | `mensaje.pop('token')` muta el dict del llamador en la rama `http`; no afecta hoy pero es frágil | Clean Code |
| Q6 | Raíz del repo | No existe `.gitignore`; `db.sqlite3`, `__pycache__/` y `tokens_demo.json` podrían commitearse por error | OWASP A02, buenas prácticas |
| Q7 | `heladas/tests/test_api.py` | No hay test para la vista `lista_lecturas` (`/api/lecturas/ultimas/`), lo que dejó pasar el Bug 1 | Cobertura |
| Q8 | `estaciones/gateway_udp.py` | `GatewayTests` solo cubre datagramas inválidos; falta el camino exitoso | Cobertura |

### 1.4 Lo que falta para la entrega

- Corregir Bug 1 y Bug 2.
- Corregir Q1–Q6.
- Agregar tests para las rutas no cubiertas (Q7, Q8).
- Registrar modelos en `heladas/admin.py`.
- Agregar `.gitignore`.
- Verificar que `demo.sh` funcione de punta a punta en una máquina limpia.
- Documento de defensa (guion y capturas reales).

---

## 2. Arquitectura objetivo

El sistema mantiene la arquitectura cliente–servidor ya planteada. No se introducen servicios nuevos para la demo presencial; sólo se consolida lo existente.

```mermaid
graph TD
    subgraph "Clientes (estaciones simuladas)"
        SIM["simulador.py\n(multi-hilo, UDP o HTTP)"]
    end

    subgraph "Capa de transporte"
        UDP["gateway_udp.py\n:9999 UDP"]
    end

    subgraph "Servidor Django · puerto 8000"
        API["API REST (DRF)\n/api/…  — Token auth"]
        RPC["servidor_rpc.py\n:9000 XML-RPC"]
        WEB["Panel web\n/panel/  — Session auth"]
        DB[("SQLite\ndb.sqlite3")]
        OM["Open-Meteo\n(pronóstico externo)"]
        NTFY["ntfy.sh\n(push opcional)"]

        API -->|lectura + riesgo| DB
        API -->|alerta nueva| NTFY
        API -->|caché pronóstico| OM
        RPC --> DB
        WEB -->|fetch /api/panel/ cada 2 s| API
    end

    subgraph "Clientes de consulta"
        CA["cliente_alertas.py\n(consola, productores)"]
        CR["cliente_rpc.py\n(consola, RPC)"]
        MCP["mcp_heladas.py\n(stdio, opcional)"]
    end

    SIM -->|JSON + token| UDP
    UDP -->|HTTP POST| API
    SIM -->|HTTP POST directo| API
    CA -->|Token auth| API
    CR -->|XML-RPC| RPC
    MCP -->|Token auth| API
```

**Flujo de datos en la demo (escenario helada):**

```
simulador.py  →UDP→  gateway_udp.py  →HTTP POST /api/lecturas/→  Django
                                                                     │
                                                          calcular_riesgo()
                                                          evaluar_lectura()
                                                                     │
                                                          Alerta creada en DB
                                                          notificar() → consola
                                                                     │
                                        panel.html ←fetch /api/panel/←
                                        cliente_alertas.py ←polling alertas←
```

---

## 3. Endpoints y modelo de datos

### 3.1 Endpoints de la API

| Método | URL | Auth | Actor | Descripción |
|---|---|---|---|---|
| `POST` | `/api/token/` | — (Basic) | Cualquier usuario | Obtiene token DRF |
| `POST` | `/api/lecturas/` | Token `EsEstacion` | Estación | Registra lectura; devuelve riesgo calculado y alerta si se generó |
| `GET` | `/api/lecturas/ultimas/` | Token `EsProductorOAdmin` | Productor | Últimas N lecturas de sus fincas (parámetro `finca`, `limite`) |
| `GET` | `/api/fincas/` | Token `EsProductorOAdmin` | Productor | Fincas visibles (propias o todas si staff) |
| `GET` | `/api/fincas/{id}/riesgo/` | Token `EsProductorOAdmin` | Productor | Riesgo actual por estación de una finca |
| `GET` | `/api/fincas/{id}/pronostico/` | Token `EsProductorOAdmin` | Productor | Mínima pronosticada (Open-Meteo, con caché) |
| `GET` | `/api/alertas/` | Token `EsProductorOAdmin` | Productor | Alertas (`pendientes=1`, `desde_id=N`) |
| `PATCH` | `/api/alertas/{id}/` | Token `EsProductorOAdmin` | Productor | Marcar alerta como atendida |
| `GET` | `/api/panel/` | Session o Token `EsProductorOAdmin` | Panel web | Todo lo que necesita el dashboard en un pedido |
| `GET` | `/panel/` | Session | Productor | Panel HTML (vista Django con template) |
| `POST` | `/login/` | — (formulario) | Productor | Login Django; redirige a `/panel/` |
| `POST` | `/logout/` | Session | Productor | Logout Django |

**Puertos adicionales (no HTTP):**

| Puerto | Protocolo | Proceso |
|---|---|---|
| 9999/UDP | UDP | `gateway_udp.py` |
| 9000/TCP | XML-RPC | `servidor_rpc.py` |

### 3.2 Modelo de datos

```
Productor ──< Finca ──< Estacion ──< Lectura
                  │
                  ├──< Alerta
                  │
                  └──1 Pronostico
```

Los usuarios Django sirven dos roles distintos (`estacion` o `productor`) mediante relaciones `OneToOneField`; la misma sesión/token determina qué está permitido gracias a `EsEstacion` y `EsProductorOAdmin`.

La tabla `Pronostico` actúa de caché: se refresca cada 30 minutos y permite continuar la demo sin internet.

### 3.3 Regla de riesgo (no es un modelo científico)

La documentación en `heladas/riesgo.py` lo deja claro. El sistema de puntos es:

| Condición | Puntos |
|---|---|
| Temperatura ≤ 0 °C | ALTO directo (6 pts) |
| Temperatura ≤ 2 °C | +2 |
| Temperatura ≤ 4 °C | +1 |
| Tendencia ≤ −2 °C/h | +2 |
| Tendencia ≤ −1 °C/h | +1 |
| Punto de rocío ≤ 0 °C | +1 |
| Mínima pronosticada ≤ 0 °C | +2 |
| Mínima pronosticada ≤ 2 °C | +1 |

Puntaje ≥ 4 → **ALTO** · Puntaje ≥ 2 → **MEDIO** · si no → **BAJO**

---

## 4. Mapeo de funcionalidades a TPs del curso

| Funcionalidad del proyecto | TP / Unidad |
|---|---|
| `gateway_udp.py` — socket UDP, `bind()`, `recvfrom()`, `sendto()` | Unidad 1 · TP4 — Sockets TCP/UDP |
| `simulador.py` — cliente UDP multi-hilo | Unidad 1 · TP4 |
| `servidor_rpc.py` — `SimpleXMLRPCServer`, `register_function` | Unidad 1 · TP5 — RPC con `xmlrpc` |
| `cliente_rpc.py` — `xmlrpc.client.ServerProxy` | Unidad 1 · TP5 |
| `/panel/` + `panel.html` / `login.html` — vistas Django con templates y formularios | Unidad 2 · Django templates y forms |
| `/api/panel/` — `JsonResponse`-compatible via DRF `Response` | Unidad 2 · `JsonResponse` APIs |
| Todos los endpoints `/api/…` — ViewSets-lite, `@api_view`, `Serializer` | Unidad 3 · TP7/8 — Django REST Framework |
| `EsEstacion`, `EsProductorOAdmin`, `/api/token/` | Unidad 3 · TP9 — DRF con token auth |
| `mcp_heladas.py` — `FastMCP`, herramientas `listar_fincas`, `riesgo_de_helada` | TP optativo — MCP server |

---

## 5. Fases con criterios de aceptación y tests

### Fase 0 — Saneamiento (prerequisito, ~30 min de trabajo)

**Objetivo:** el repositorio queda limpio y todos los tests siguen pasando.

| Tarea | Criterio de aceptación |
|---|---|
| F0-1 Corregir Bug 1 (`reversed` sobre slice) | `GET /api/lecturas/ultimas/` responde 200; nuevo test `test_lista_lecturas_orden_cronologico` pasa |
| F0-2 Corregir Bug 2 (import MCP) | `python -c "from clientes.mcp_heladas import mcp"` sin error (con `mcp>=2` instalado) |
| F0-3 Fix Q1 — mover import inline | `from .models import Finca` al tope de `heladas/permisos.py`; linter no reporta error |
| F0-4 Fix Q2 — eliminar clave `MAILERS` inútil | La clave no aparece en `settings.py`; `python manage.py check` sin advertencias |
| F0-5 Agregar `.gitignore` | `db.sqlite3`, `*.pyc`, `__pycache__/`, `tokens_demo.json`, `.env` ignorados |
| F0-6 Registrar modelos en `heladas/admin.py` | `/admin/` muestra las seis tablas del proyecto |
| F0-7 Fix Q4 — `crear_demo` muestra clave al reiniciar | `crear_demo --reiniciar` borra y recrea el usuario con nueva clave visible |

**Tests de Fase 0:**

```
test_lista_lecturas_orden_cronologico    # GET /api/lecturas/ultimas/ devuelve lecturas en orden ascendente por fecha
test_lista_lecturas_filtro_por_finca    # parámetro ?finca=N filtra correctamente
test_gateway_datagrama_valido           # gateway reenvía y recibe 201 con datos correctos (mock HTTP)
```

**Suite completa tras Fase 0:** 24 tests existentes + 3 nuevos = **27 tests, 0 fallos**.

---

### Fase 1 — Demo autónoma robusta (~1–2 h de trabajo)

**Objetivo:** un único `bash demo.sh` arranca todo; en menos de 60 s el panel muestra una alerta ALTO.

| Tarea | Criterio de aceptación |
|---|---|
| F1-1 Revisar y completar `demo.sh` | Funciona en Python 3.12 y 3.13; muestra la clave del productor al iniciar |
| F1-2 Modo demo acelerado | `demo.sh --helada` corre `simulador.py --escenario helada --intervalo 1.5` tras arrancar Django; la alerta ALTO aparece antes de 60 s reales |
| F1-3 `PRONOSTICO_MODO=demo` en demo.sh | El script exporta la variable para que la demo no dependa de internet |
| F1-4 Instrucción en pantalla | El script imprime qué usuario/clave usar, qué terminales abrir y la URL del panel |

**Tests de Fase 1:** los existentes más:

```
test_demo_crea_alerta_alto_con_escenario_helada   # simula 20 lecturas del perfil 'helada', verifica que haya Alerta de nivel ALTO
```

---

### Fase 2 — Cobertura y calidad final (~1–2 h de trabajo)

**Objetivo:** el código está limpio, la cobertura cubre todos los caminos relevantes y el linter no reporta errores.

| Tarea | Criterio de aceptación |
|---|---|
| F2-1 `flake8` sin errores en todo el proyecto | `flake8 --max-line-length=120 .` retorna código 0 |
| F2-2 Tests de integración del gateway (camino feliz) | `test_gateway_datagrama_valido` pasa (ver Fase 0) |
| F2-3 Test de `lista_alertas` con `desde_id` | Verifica paginación incremental (el cliente de consola depende de esto) |
| F2-4 Test de `atender_alerta` con productor ajeno (403) | Productor B no puede marcar alertas de finca de productor A |
| F2-5 Docstrings en funciones públicas sin documentar | `crear_demo.py`, `gateway_udp.py`, `simulador.py` tienen docstrings de módulo correctos (ya los tienen; revisar completitud) |

**Tests de Fase 2:**

```
test_lista_alertas_desde_id                # paginación incremental
test_productor_ajeno_no_puede_atender_alerta  # 404 (finca no visible)
test_pronostico_usa_cache_vigente          # segunda llamada en < 30 min no llama a requests.get (ya existe, verificar)
```

---

### Fase 3 — Documentación y guion de defensa (~1 h de trabajo)

**Objetivo:** el archivo `docs/DEFENSA.md` cubre el guion de demo y explicación ante el profesor.

Contenido mínimo de `docs/DEFENSA.md`:
1. Pasos para correr la demo desde cero en una PC nueva.
2. Mapa de qué terminal muestra qué proceso.
3. Explicación de cada TP del curso con código concreto a señalar.
4. Capturas actualizadas en `docs/capturas/`.

---

## 6. Guion de demo / defensa

### Requisitos de la demo

La demo debe funcionar en un aula con una sola notebook (sin internet es aceptable si `PRONOSTICO_MODO=demo`). Debe mostrar en vivo, en menos de 60 segundos desde el `bash demo.sh`, una alerta ALTO en el panel web.

### Guion paso a paso

**Terminal 1 (arranca todo):**

```bash
bash demo.sh
# Muestra: Panel en http://127.0.0.1:8000/panel/  clave: XXXX
```

**Navegador:** abrir `http://127.0.0.1:8000/panel/`, entrar con `productor_demo / XXXX`.

**Terminal 2 (cliente de consola — demuestra Unidad 3 TP9):**

```bash
HELADAS_USUARIO=productor_demo HELADAS_CLAVE=XXXX python clientes/cliente_alertas.py
```

**Terminal 3 (simulador — demuestra Unidad 1 TP4 y el flujo UDP→HTTP):**

```bash
python estaciones/simulador.py --escenario helada --intervalo 1.5
# Cada línea muestra: [HH:MM] estacion_tupungato  3.2 °C  68 %  ->  MEDIO
# ... y luego:         [HH:MM] estacion_tupungato  0.4 °C  74 %  ->  ALTO  <<< ALERTA #2
```

**En el panel:** la tarjeta de Tupungato cambia a rojo y pulsa. La terminal 2 imprime la alerta en color.

**Terminal 4 (XML-RPC — demuestra Unidad 1 TP5):**

```bash
python clientes/cliente_rpc.py
# Finca Los Álamos: ALTO 0.4 °C
```

**Explicación de código ante el profesor (puntos clave a señalar):**

| Momento | Archivo / línea | Concepto del curso |
|---|---|---|
| Envío por UDP | `simulador.py:38–43` | `socket.SOCK_DGRAM`, `sendto`, `recvfrom` |
| Gateway traduce UDP→HTTP | `gateway_udp.py:15–31` | el gateway como proxy de protocolo |
| Token auth en la cabecera | `gateway_udp.py:23` | `Authorization: Token …` |
| Permiso `EsEstacion` | `permisos.py:4–8` | permiso personalizado DRF |
| Serializer con validación | `serializers.py:18–31` | `validate_temperatura`, `validate_humedad` |
| Regla de riesgo explicada | `riesgo.py:1–17` (docstring) | modelo no científico, transparente |
| Alerta sin spam | `servicios.py:38–46` | lógica de negocio, 6 h sin repetir |
| Caché del pronóstico | `pronostico.py:42–53` | caché en BD, fallback offline |
| Panel web | `panel.html:62–85` | `fetch`, polling, template Django |
| Login Django | `login.html` + `central/urls.py:12` | `LoginView`, template, formulario |
| XML-RPC server | `servidor_rpc.py:12–28` | `SimpleXMLRPCServer`, `register_function` |

---

## 7. Riesgos

| ID | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| R1 | Python no disponible en la PC del aula | Baja | Alto | Preparar `.venv` y verificar que `demo.sh` funcione antes |
| R2 | Sin internet en el aula | Media | Bajo | `PRONOSTICO_MODO=demo` en `demo.sh` ya cubre esto |
| R3 | Puerto 8000 ocupado en la PC del aula | Media | Medio | Parametrizar el puerto en `demo.sh`; documentarlo |
| R4 | `productor_demo` ya existe y no recuerda la clave | Media | Alto | Fase 0, F0-7: `crear_demo --reiniciar` recrea el usuario con nueva clave |
| R5 | Bug 1 (`reversed()`) expuesto en la demo si alguien navega a `/api/lecturas/ultimas/` | Alta | Medio | Corregir en Fase 0 antes de la demo |
| R6 | Alerta no se dispara dentro de los 60 s | Baja | Alto | El perfil `helada` del simulador está calibrado para disparar MEDIO en el paso 10 y ALTO antes del paso 15 (ver `PERFILES` en `simulador.py`); probar antes |
| R7 | Migraciones faltantes si se agrega un campo | Baja | Bajo | `python manage.py makemigrations && python manage.py migrate` en `demo.sh` ya lo cubre |
| R8 | Profesor pide ver la nota del MCP optativo | Media | Bajo | `mcp_heladas.py` funciona tras corregir Bug 2; no requiere infraestructura extra |

---

## 8. Resumen de criterios de aceptación globales

La entrega se considera lista cuando:

1. `python3 manage.py test` reporta **0 fallos, 0 errores**, con al menos **27 tests**.
2. `flake8 --max-line-length=120 .` retorna código 0 (sin errores de estilo).
3. `bash demo.sh` arranca sin errores en una máquina limpia con Python 3.12+.
4. En menos de 60 s desde el inicio de `demo.sh`, el panel muestra una alerta ALTO para Tupungato.
5. `python clientes/cliente_alertas.py` y `python clientes/cliente_rpc.py` muestran datos en vivo.
6. No hay credenciales, tokens ni contraseñas commiteadas en el repositorio.
7. `docs/DEFENSA.md` existe con el guion completo.
