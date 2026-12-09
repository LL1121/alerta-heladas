from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from heladas.models import Alerta, DemoEstado, Estacion, Finca, Productor

MENDOZA = ZoneInfo('America/Argentina/Mendoza')


@override_settings(DEMO_MODO=True, PRONOSTICO_MODO='demo', PRONOSTICO_DEMO_MINIMA=-2.0)
class DemoSimulacionTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin_demo', password='admin_demo')
        self.token_admin = Token.objects.create(user=self.admin).key

        self.usuario_productor = User.objects.create_user(
            'productor_demo',
            password='productor_demo',
        )
        productor = Productor.objects.create(
            usuario=self.usuario_productor,
            nombre='Cooperativa',
        )
        self.token_productor = Token.objects.create(user=self.usuario_productor).key

        self.finca = Finca.objects.create(
            productor=productor,
            nombre='Los Álamos',
            departamento='Tupungato',
            latitud=-33.37,
            longitud=-69.15,
        )
        otro_user = User.objects.create_user('otro', password='x')
        otro = Productor.objects.create(usuario=otro_user, nombre='Otro')
        self.finca_ajena = Finca.objects.create(
            productor=otro,
            nombre='Ajena',
            departamento='Maipú',
            latitud=-33,
            longitud=-68.7,
        )
        self.token_otro = Token.objects.create(user=otro_user).key

        estacion_user = User.objects.create(username='estacion_tupungato')
        Estacion.objects.create(
            finca=self.finca,
            nombre='E Tupungato',
            usuario=estacion_user,
        )
        DemoEstado.actual()

    def como(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')

    def test_leer_escenario_con_demo_modo(self):
        respuesta = self.client.get('/api/demo/escenario/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['escenario'], 'normal')

    def test_cambiar_escenario_requiere_auth(self):
        self.client.credentials()
        respuesta = self.client.post('/api/demo/simular/', {'accion': 'helada'}, format='json')
        self.assertEqual(respuesta.status_code, 401)

    def test_admin_puede_poner_helada(self):
        self.como(self.token_admin)
        respuesta = self.client.post('/api/demo/simular/', {'accion': 'helada'}, format='json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['escenario'], 'helada')
        self.assertEqual(DemoEstado.actual().escenario, 'helada')

    def test_productor_demo_puede_simular(self):
        self.como(self.token_productor)
        respuesta = self.client.post('/api/demo/simular/', {'accion': 'medio'}, format='json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['escenario'], 'medio')

    def test_resetear_limpia_alertas(self):
        Alerta.objects.create(
            finca=self.finca,
            nivel='ALTO',
            puntaje=5,
            motivo='test',
            temperatura=0,
            fecha=datetime(2026, 7, 1, 3, 0, tzinfo=MENDOZA),
        )
        self.como(self.token_admin)
        respuesta = self.client.post('/api/demo/simular/', {'accion': 'reset'}, format='json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['escenario'], 'normal')
        self.assertEqual(Alerta.objects.count(), 0)

    def test_productor_no_ve_finca_ajena(self):
        self.como(self.token_productor)
        nombres = [f['nombre'] for f in self.client.get('/api/fincas/').json()]
        self.assertEqual(nombres, ['Los Álamos'])
        self.assertNotIn('Ajena', nombres)

    def test_admin_ve_todas_las_fincas(self):
        self.como(self.token_admin)
        nombres = sorted(f['nombre'] for f in self.client.get('/api/fincas/').json())
        self.assertEqual(nombres, ['Ajena', 'Los Álamos'])

    def test_panel_incluye_bloque_demo(self):
        self.como(self.token_admin)
        panel = self.client.get('/api/panel/').json()
        self.assertTrue(panel['demo']['habilitado'])
        self.assertTrue(panel['demo']['puede_controlar'])
        self.assertTrue(panel['demo']['es_admin'])

    def test_notificacion_de_prueba(self):
        self.como(self.token_productor)
        respuesta = self.client.post(
            '/api/demo/simular/',
            {'accion': 'notificacion'},
            format='json',
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.json()['notificacion']['enviada'])


@override_settings(DEMO_MODO=False)
class DemoDeshabilitadaTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin_demo', password='admin_demo')
        self.token = Token.objects.create(user=self.admin).key

    def test_leer_escenario_prohibido(self):
        self.assertEqual(self.client.get('/api/demo/escenario/').status_code, 403)

    def test_simular_prohibido(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token}')
        respuesta = self.client.post('/api/demo/simular/', {'accion': 'helada'}, format='json')
        self.assertEqual(respuesta.status_code, 403)
