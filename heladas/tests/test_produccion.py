"""Settings de producción, healthcheck y archivos de deploy."""
import json
import os
import subprocess
import sys
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from rest_framework.authtoken.models import Token

from heladas.models import Finca

SONDA = r"""
import json
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "central.settings")
try:
    from central import settings as cfg
except Exception as exc:
    print(json.dumps({"error": type(exc).__name__, "mensaje": str(exc)}))
    raise SystemExit(1)

proxy = cfg.SECURE_PROXY_SSL_HEADER
base = cfg.DATABASES["default"]
print(json.dumps({
    "DEBUG": cfg.DEBUG,
    "SECRET_KEY": cfg.SECRET_KEY,
    "ALLOWED_HOSTS": cfg.ALLOWED_HOSTS,
    "CSRF_TRUSTED_ORIGINS": cfg.CSRF_TRUSTED_ORIGINS,
    "PROXY": list(proxy) if proxy else None,
    "ENGINE": base["ENGINE"],
    "NAME": str(base["NAME"]),
    "USER": base.get("USER", ""),
    "HOST": base.get("HOST", ""),
    "PASSWORD": base.get("PASSWORD", ""),
    "OPTIONS": base.get("OPTIONS", {}),
    "MIDDLEWARE": cfg.MIDDLEWARE,
    "SESSION_COOKIE_SECURE": cfg.SESSION_COOKIE_SECURE,
    "CSRF_COOKIE_SECURE": cfg.CSRF_COOKIE_SECURE,
    "CSRF_COOKIE_HTTPONLY": cfg.CSRF_COOKIE_HTTPONLY,
    "CSRF_COOKIE_SAMESITE": cfg.CSRF_COOKIE_SAMESITE,
    "SESSION_COOKIE_SAMESITE": cfg.SESSION_COOKIE_SAMESITE,
}))
"""


def entorno_limpio(**extra):
    env = {
        'PATH': os.environ.get('PATH', ''),
        'HOME': os.environ.get('HOME', ''),
        'LANG': os.environ.get('LANG', 'C.UTF-8'),
        'PYTHONUNBUFFERED': '1',
    }
    env.update(extra)
    return env


def importar_settings(env):
    resultado = subprocess.run(
        [sys.executable, '-c', SONDA],
        env=env,
        cwd=settings.BASE_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    linea = resultado.stdout.strip().splitlines()[-1] if resultado.stdout.strip() else ''
    datos = json.loads(linea) if linea else {}
    return resultado.returncode, datos, resultado.stderr


class ProduccionSettingsTests(SimpleTestCase):
    def test_sin_entorno_sigue_en_sqlite_y_debug(self):
        codigo, datos, error = importar_settings(entorno_limpio())
        self.assertEqual(codigo, 0, error)
        self.assertTrue(datos['DEBUG'])
        self.assertEqual(datos['ENGINE'], 'django.db.backends.sqlite3')
        self.assertTrue(datos['NAME'].endswith('db.sqlite3'))
        self.assertIsNone(datos['PROXY'])
        self.assertFalse(datos['SESSION_COOKIE_SECURE'])
        self.assertFalse(datos['CSRF_COOKIE_SECURE'])
        self.assertEqual(datos['SECRET_KEY'], 'clave-solo-para-desarrollo-local')
        self.assertIn('whitenoise.middleware.WhiteNoiseMiddleware', datos['MIDDLEWARE'])

    def test_produccion_usa_postgres_proxy_y_origenes(self):
        env = entorno_limpio(
            DJANGO_DEBUG='0',
            DJANGO_SECRET_KEY='x' * 40,
            DJANGO_ALLOWED_HOSTS='heladas.lyntrix.com.ar',
            DJANGO_CSRF_TRUSTED_ORIGINS='https://heladas.lyntrix.com.ar',
            DB_USER='heladas_user',
            DB_PASSWORD='placeholder_seguro',
            DB_NAME='heladas_db',
            DATABASE_URL=(
                'postgresql://${DB_USER}:${DB_PASSWORD}'
                '@postgres_core:5432/${DB_NAME}?schema=public'
            ),
        )
        codigo, datos, error = importar_settings(env)
        self.assertEqual(codigo, 0, error)
        self.assertFalse(datos['DEBUG'])
        self.assertEqual(datos['SECRET_KEY'], 'x' * 40)
        self.assertEqual(datos['ALLOWED_HOSTS'], ['heladas.lyntrix.com.ar'])
        self.assertEqual(datos['CSRF_TRUSTED_ORIGINS'], ['https://heladas.lyntrix.com.ar'])
        self.assertEqual(datos['PROXY'], ['HTTP_X_FORWARDED_PROTO', 'https'])
        self.assertTrue(datos['SESSION_COOKIE_SECURE'])
        self.assertTrue(datos['CSRF_COOKIE_SECURE'])
        self.assertFalse(datos['CSRF_COOKIE_HTTPONLY'])
        self.assertEqual(datos['CSRF_COOKIE_SAMESITE'], 'Lax')
        self.assertEqual(datos['SESSION_COOKIE_SAMESITE'], 'Lax')
        self.assertEqual(datos['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual(datos['NAME'], 'heladas_db')
        self.assertEqual(datos['USER'], 'heladas_user')
        self.assertEqual(datos['HOST'], 'postgres_core')
        self.assertEqual(datos['PASSWORD'], 'placeholder_seguro')
        self.assertNotIn('schema', datos['OPTIONS'])
        self.assertIn('whitenoise.middleware.WhiteNoiseMiddleware', datos['MIDDLEWARE'])

    def test_produccion_sin_clave_falla(self):
        env = entorno_limpio(
            DJANGO_DEBUG='0',
            DJANGO_ALLOWED_HOSTS='heladas.lyntrix.com.ar',
            DJANGO_CSRF_TRUSTED_ORIGINS='https://heladas.lyntrix.com.ar',
        )
        codigo, datos, _error = importar_settings(env)
        self.assertEqual(codigo, 1)
        self.assertEqual(datos['error'], 'ImproperlyConfigured')
        self.assertIn('DJANGO_SECRET_KEY', datos['mensaje'])

    def test_produccion_sin_csrf_falla(self):
        env = entorno_limpio(
            DJANGO_DEBUG='0',
            DJANGO_SECRET_KEY='x' * 40,
            DJANGO_ALLOWED_HOSTS='heladas.lyntrix.com.ar',
        )
        codigo, datos, _error = importar_settings(env)
        self.assertEqual(codigo, 1)
        self.assertEqual(datos['error'], 'ImproperlyConfigured')
        self.assertIn('DJANGO_CSRF_TRUSTED_ORIGINS', datos['mensaje'])

    def test_compose_de_produccion_no_publica_ni_levanta_postgres(self):
        texto = (settings.BASE_DIR / 'docker-compose.yml').read_text(encoding='utf-8')
        self.assertNotIn('\nports:', '\n' + texto)
        self.assertNotIn('image: postgres', texto)
        self.assertIn('external: true', texto)
        self.assertIn('container_name: heladas_web', texto)
        self.assertIn('container_name: heladas_gateway', texto)
        self.assertIn('container_name: heladas_simulador', texto)
        self.assertNotIn('profiles:', texto)  # el simulador continuo arranca con el stack
        self.assertIn('--continuo', texto)
        self.assertIn('proxy_net', texto)
        ci = (settings.BASE_DIR / 'docker-compose.ci.yml').read_text(encoding='utf-8')
        self.assertNotIn('\nports:', '\n' + ci)
        self.assertIn('image: postgres:16-alpine', ci)

    def test_init_sql_y_caddy_y_env_de_ejemplo(self):
        sql = (settings.BASE_DIR / 'docs/deploy/init.sql').read_text(encoding='utf-8')
        self.assertIn("PASSWORD 'placeholder_seguro'", sql)
        self.assertIn('heladas_user', sql)
        self.assertIn('heladas_db', sql)

        snippet = (settings.BASE_DIR / 'docs/deploy/Caddyfile.snippet').read_text(encoding='utf-8')
        self.assertIn('heladas.lyntrix.com.ar', snippet)
        self.assertIn('import lyntrix_ssl', snippet)
        self.assertIn('reverse_proxy heladas_web:8000', snippet)

        ejemplo = (settings.BASE_DIR / '.env.example').read_text(encoding='utf-8')
        self.assertIn('DB_USER=heladas_user', ejemplo)
        self.assertIn('DB_PASSWORD=placeholder_seguro', ejemplo)
        self.assertIn('DB_NAME=heladas_db', ejemplo)
        self.assertIn('postgres_core:5432', ejemplo)
        self.assertIn('?schema=public', ejemplo)
        self.assertIn('DJANGO_DEBUG=0', ejemplo)
        self.assertIn('PRONOSTICO_MODO=online', ejemplo)
        self.assertIn('API_HOST=heladas.lyntrix.com.ar', ejemplo)


class SaludYDemoTests(TestCase):
    def test_salud_consulta_la_base(self):
        respuesta = self.client.get('/salud/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {'estado': 'ok'})

    def test_crear_demo_imprime_credenciales_una_vez(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        ruta = Path(temporal.name) / 'tokens_demo.json'
        entorno = mock.patch.dict(os.environ, {'TOKENS_DEMO_PATH': str(ruta)})
        entorno.start()
        self.addCleanup(entorno.stop)

        primera = StringIO()
        call_command('crear_demo', stdout=primera)
        texto = primera.getvalue()
        self.assertIn('Clave (anotala):', texto)
        usuario = User.objects.get(username='estacion_tupungato')
        clave_token = Token.objects.get(user=usuario).key
        self.assertIn(f'Token estacion_tupungato: {clave_token}', texto)
        guardado = json.loads(ruta.read_text(encoding='utf-8'))
        self.assertEqual(guardado['estacion_tupungato'], clave_token)

        segunda = StringIO()
        call_command('crear_demo', stdout=segunda)
        self.assertNotIn('Clave (anotala):', segunda.getvalue())
        self.assertNotIn(clave_token, segunda.getvalue())

        tercera = StringIO()
        call_command('crear_demo', '--mostrar', stdout=tercera)
        self.assertIn(clave_token, tercera.getvalue())
        self.assertNotIn('Clave (anotala):', tercera.getvalue())

        # Roles: productor_demo no ve La Llave; productor_otro sí
        propias = set(
            Finca.objects.filter(productor__usuario__username='productor_demo')
            .values_list('nombre', flat=True)
        )
        ajenas = set(
            Finca.objects.filter(productor__usuario__username='productor_otro')
            .values_list('nombre', flat=True)
        )
        self.assertEqual(propias, {'Finca Los Álamos', 'Finca El Carrizal'})
        self.assertEqual(ajenas, {'Finca La Llave'})
        self.assertTrue(User.objects.get(username='admin_demo').is_staff)
