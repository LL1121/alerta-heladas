"""POST de simulación con sesión + CSRF (como el panel detrás de Caddy/HTTPS)."""
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from heladas.models import DemoEstado, Productor


@override_settings(DEMO_MODO=True, PRONOSTICO_MODO='demo')
class DemoCsrfSessionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin_demo', password='admin_demo')
        Productor.objects.create(
            usuario=User.objects.create_user('productor_demo', password='productor_demo'),
            nombre='Cooperativa',
        )
        DemoEstado.actual()
        self.client = Client(enforce_csrf_checks=True)

    def _login_y_csrf(self, username, password):
        self.assertTrue(self.client.login(username=username, password=password))
        # Carga el panel: ensure_csrf_cookie deja csrftoken
        respuesta = self.client.get('/panel/')
        self.assertEqual(respuesta.status_code, 200)
        token = self.client.cookies.get('csrftoken')
        self.assertIsNotNone(token, 'Falta cookie csrftoken tras GET /panel/')
        return token.value

    def test_simular_con_sesion_y_csrf_ok(self):
        csrf = self._login_y_csrf('admin_demo', 'admin_demo')
        respuesta = self.client.post(
            '/api/demo/simular/',
            data='{"accion": "reset"}',
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()['escenario'], 'normal')

    def test_simular_sin_csrf_falla(self):
        self.assertTrue(self.client.login(username='admin_demo', password='admin_demo'))
        self.client.get('/panel/')
        respuesta = self.client.post(
            '/api/demo/simular/',
            data='{"accion": "helada"}',
            content_type='application/json',
        )
        self.assertEqual(respuesta.status_code, 403)

    def test_productor_demo_con_csrf_puede_resetear(self):
        csrf = self._login_y_csrf('productor_demo', 'productor_demo')
        # get_token en el request del test client también es válido
        self.assertTrue(csrf)
        respuesta = self.client.post(
            '/api/demo/simular/',
            data='{"accion": "normal"}',
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(respuesta.status_code, 200, respuesta.content)

    def test_panel_expone_cookie_csrf(self):
        self.assertTrue(self.client.login(username='admin_demo', password='admin_demo'))
        respuesta = self.client.get('/panel/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('csrftoken', self.client.cookies)
        html = respuesta.content.decode()
        self.assertIn('CSRF_TEMPLATE', html)
        self.assertIn('csrfToken()', html)
        self.assertIn('Modo demostración', html)
        self.assertNotIn('DEMO_MODO=1', html)
