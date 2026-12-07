from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from estaciones.gateway_udp import procesar_datagrama
from heladas.models import Alerta, Estacion, Finca, Lectura, Productor

MENDOZA = ZoneInfo('America/Argentina/Mendoza')


@override_settings(PRONOSTICO_MODO='offline')
class ApiTests(APITestCase):
    def setUp(self):
        self.usuario_productor = User.objects.create_user('productor', password='clave-de-test-123')
        productor = Productor.objects.create(usuario=self.usuario_productor, nombre='Productor')
        self.finca = Finca.objects.create(productor=productor, nombre='Los Álamos', departamento='Tupungato',
                                          latitud=-33.37, longitud=-69.15)
        otro = Productor.objects.create(usuario=User.objects.create_user('otro'), nombre='Otro')
        Finca.objects.create(productor=otro, nombre='Ajena', departamento='Maipú', latitud=-33, longitud=-68.7)

        self.usuario_estacion = User.objects.create(username='estacion1')
        self.estacion = Estacion.objects.create(finca=self.finca, nombre='E1', usuario=self.usuario_estacion)
        self.token_estacion = Token.objects.create(user=self.usuario_estacion).key
        self.token_productor = Token.objects.create(user=self.usuario_productor).key

    def como(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')

    def mandar(self, temperatura, humedad, fecha):
        return self.client.post('/api/lecturas/', {'temperatura': temperatura, 'humedad': humedad,
                                                   'fecha': fecha.isoformat()}, format='json')

    def test_sin_token_devuelve_401(self):
        self.assertEqual(self.client.post('/api/lecturas/', {}).status_code, 401)
        self.assertEqual(self.client.get('/api/fincas/').status_code, 401)

    def test_token_del_productor(self):
        respuesta = self.client.post('/api/token/', {'username': 'productor', 'password': 'clave-de-test-123'})
        self.assertEqual(respuesta.json()['token'], self.token_productor)

    def test_estacion_manda_lectura_y_el_servidor_calcula_el_rocio(self):
        self.como(self.token_estacion)
        respuesta = self.mandar(20, 50, datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA))
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.json()['riesgo'], 'BAJO')
        lectura = Lectura.objects.get()
        self.assertEqual(lectura.estacion, self.estacion)
        self.assertAlmostEqual(lectura.punto_rocio, 9.3, delta=0.2)

    def test_datos_invalidos_devuelven_400(self):
        self.como(self.token_estacion)
        self.assertEqual(self.mandar(20, 150, datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA)).status_code, 400)

    def test_productor_no_puede_mandar_lecturas(self):
        self.como(self.token_productor)
        self.assertEqual(self.mandar(5, 50, datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA)).status_code, 403)

    def test_estacion_no_puede_consultar_fincas(self):
        self.como(self.token_estacion)
        self.assertEqual(self.client.get('/api/fincas/').status_code, 403)

    def test_productor_ve_solo_sus_fincas(self):
        self.como(self.token_productor)
        nombres = [f['nombre'] for f in self.client.get('/api/fincas/').json()]
        self.assertEqual(nombres, ['Los Álamos'])

    def test_noche_fria_dispara_una_sola_alerta_alta(self):
        self.como(self.token_estacion)
        inicio = datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA)
        for paso in range(20):
            self.mandar(round(7.5 - 0.38 * paso, 1), 62 + paso * 0.6, inicio + timedelta(minutes=10 * paso))
        niveles = list(Alerta.objects.order_by('fecha').values_list('nivel', flat=True))
        self.assertEqual(niveles, ['MEDIO', 'ALTO'])

        self.como(self.token_productor)
        alertas = self.client.get('/api/alertas/', {'pendientes': '1'}).json()
        self.assertEqual(alertas[0]['nivel'], 'ALTO')
        atendida = self.client.patch(f"/api/alertas/{alertas[0]['id']}/", {'atendida': True}, format='json')
        self.assertTrue(atendida.json()['atendida'])

    def test_riesgo_y_panel_para_el_productor(self):
        self.como(self.token_estacion)
        self.mandar(1.5, 70, datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA))
        self.como(self.token_productor)
        riesgo = self.client.get(f'/api/fincas/{self.finca.id}/riesgo/').json()
        self.assertEqual(riesgo['estaciones'][0]['riesgo']['nivel'], 'MEDIO')
        panel = self.client.get('/api/panel/').json()
        self.assertEqual(len(panel['fincas'][0]['serie']), 1)

    def test_panel_web_pide_login(self):
        self.assertRedirects(self.client.get('/panel/'), '/login/?next=/panel/', fetch_redirect_response=False)


class GatewayTests(APITestCase):
    def test_datagrama_invalido(self):
        self.assertEqual(procesar_datagrama(b'hola', 'http://localhost:1')['estado'], 400)
        self.assertEqual(procesar_datagrama(b'{"temperatura": 3}', 'http://localhost:1')['estado'], 400)
