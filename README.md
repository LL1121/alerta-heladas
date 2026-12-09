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
| `productor_demo` | `productor_demo` | Solo Los Álamos y El Carrizal + simulación |

`productor_otro` tiene La Llave (clave al azar) para aislar roles; no hace falta usarlo en la demo.

**Solo `demo.sh` (local) usa esas claves sencillas.** `python manage.py crear_demo` las genera al azar si no definís `DEMO_CLAVE_ADMIN` / `DEMO_CLAVE_PRODUCTOR`.

### Controles del panel

Con `DEMO_MODO=1` aparece **Modo demostración**:

- **Helada (ALTO)** — curva de noche fría + mínima demo bajo cero; alerta por UDP→API→riesgo
- **Riesgo medio** / **Normal** (mínima demo suave → BAJO) / **Estación caída** / **Sensor fuera de rango** / **API pronóstico caída**
- **Probar notificación** / **Resetear demo**

El simulador continuo consulta `/api/demo/escenario/` en cada ciclo.

## Tests

```bash
python manage.py test
flake8 --max-line-length=120 --exclude=.venv,__pycache__,migrations .
```

## Documentación

- `docs/PLAN.md` — plan de implementación
- `docs/DEFENSA.md` — guion de defensa ante el profesor
