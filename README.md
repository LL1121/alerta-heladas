# Alerta temprana de heladas (Mendoza)

Proyecto final de **Programación III**: API cliente–servidor con estaciones
simuladas por UDP, Django + DRF (token auth), panel web, XML-RPC y demo en vivo.

## Arranque rápido (demo de aula)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
bash demo.sh
```

Abre `http://127.0.0.1:8000/panel/`.

### Credenciales de demo (solo local / aula)

| Usuario | Clave | Rol |
|---|---|---|
| `admin_demo` | `admin_demo` | Staff/superuser: todas las fincas, Django admin, controles de simulación |
| `productor_demo` | `productor_demo` | Productor: solo sus fincas/estaciones/alertas + simulación |

**Solo `demo.sh` (local) usa esas claves sencillas.** `python manage.py crear_demo` las genera al azar si no definís `DEMO_CLAVE_ADMIN` / `DEMO_CLAVE_PRODUCTOR`, y en producción se usan claves fuertes.

### Controles del panel

Con `DEMO_MODO=1` (lo pone `demo.sh`) aparece **Modo demo / Simulación**:

- **Helada (ALTO)** — el simulador continuo pasa a curva de noche fría; la alerta sale por UDP→API→regla de riesgo
- **Riesgo medio** / **Normal** / **Estación caída** / **Sensor fuera de rango** / **API pronóstico caída**
- **Probar notificación** / **Resetear demo**

El simulador (`estaciones/simulador.py --continuo`) consulta `/api/demo/escenario/` en cada ciclo.

## Tests

```bash
python manage.py test
flake8 --max-line-length=120 --exclude=.venv,__pycache__,migrations .
```

## Documentación

- `docs/PLAN.md` — plan de implementación
- `docs/DEFENSA.md` — guion de defensa ante el profesor
