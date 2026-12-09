import json
import os
import random
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from estaciones.gateway_udp import procesar_datagrama
from estaciones.simulador import generar_lectura
from heladas.models import Alerta, Estacion, Finca, Lectura, Productor

MENDOZA = ZoneInfo('America/Argentina/Mendoza')


@override_settings(PRONOSTICO_MODO='offline')
class ApiTests(APITestCase):
    def setUp(self):
        self.usuario_productor = User.objects.create_user('productor', password='clave-de-test-123')
        productor = Productor.objects.create(usuario=self.usuario_productor, nombre='Productor')
        self.finca = Finca.objects.create(
            productor=productor,
            nombre='Los Álamos',
            departamento='Tupungato',
            latitud=-33.37,
            longitud=-69.15,
        )
        self.finca_otra = Finca.objects.create(
            productor=productor,
            nombre='El Carrizal',
            departamento='Tunuyán',
            latitud=-33.58,
            longitud=-69.02,
        )
        otro = Productor.objects.create(usuario=User.objects.create_user('otro'), nombre='Otro')
        Finca.objects.create(
            productor=otro,
            nombre='Ajena',
            departamento='Maipú',
            latitud=-33,
            longitud=-68.7,
        )

        self.usuario_estacion = User.objects.create(username='estacion1')
        self.estacion = Estacion.objects.create(
            finca=self.finca,
            nombre='E1',
            usuario=self.usuario_estacion,
        )
        self.usuario_estacion_otra = User.objects.create(username='estacion2')
        self.estacion_otra = Estacion.objects.create(
            finca=self.finca_otra,
            nombre='E2',
            usuario=self.usuario_estacion_otra,
        )
        self.token_estacion = Token.objects.create(user=self.usuario_estacion).key
        self.token_estacion_otra = Token.objects.create(user=self.usuario_estacion_otra).key
        self.token_productor = Token.objects.create(user=self.usuario_productor).key

    def como(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')

    def mandar(self, temperatura, humedad, fecha):
        return self.client.post(
            '/api/lecturas/',
            {
                'temperatura': temperatura,
                'humedad': humedad,
                'fecha': fecha.isoformat(),
            },
            format='json',
        )

    def test_sin_token_devuelve_401(self):
        self.assertEqual(self.client.post('/api/lecturas/', {}).status_code, 401)
        self.assertEqual(self.client.get('/api/fincas/').status_code, 401)

    def test_token_del_productor(self):
        respuesta = self.client.post(
            '/api/token/',
            {'username': 'productor', 'password': 'clave-de-test-123'},
        )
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
        self.assertEqual(
            self.mandar(20, 150, datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA)).status_code,
            400,
        )

    def test_productor_no_puede_mandar_lecturas(self):
        self.como(self.token_productor)
        self.assertEqual(
            self.mandar(5, 50, datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA)).status_code,
            403,
        )

    def test_estacion_no_puede_consultar_fincas(self):
        self.como(self.token_estacion)
        self.assertEqual(self.client.get('/api/fincas/').status_code, 403)

    def test_productor_ve_solo_sus_fincas(self):
        self.como(self.token_productor)
        nombres = [f['nombre'] for f in self.client.get('/api/fincas/').json()]
        self.assertEqual(nombres, ['Los Álamos', 'El Carrizal'])

    def test_noche_fria_dispara_una_sola_alerta_alta(self):
        self.como(self.token_estacion)
        inicio = datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA)
        for paso in range(20):
            self.mandar(
                round(7.5 - 0.38 * paso, 1),
                62 + paso * 0.6,
                inicio + timedelta(minutes=10 * paso),
            )
        niveles = list(Alerta.objects.order_by('fecha').values_list('nivel', flat=True))
        self.assertEqual(niveles, ['MEDIO', 'ALTO'])

        self.como(self.token_productor)
        alertas = self.client.get('/api/alertas/', {'pendientes': '1'}).json()
        self.assertEqual(alertas[0]['nivel'], 'ALTO')
        atendida = self.client.patch(
            f"/api/alertas/{alertas[0]['id']}/",
            {'atendida': True},
            format='json',
        )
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
        self.assertRedirects(
            self.client.get('/panel/'),
            '/login/?next=/panel/',
            fetch_redirect_response=False,
        )

    def test_lista_lecturas_orden_cronologico(self):
        """Regresión Bug 1: reversed() sobre un slice de QuerySet no debe fallar."""
        self.como(self.token_estacion)
        inicio = datetime(2026, 7, 1, 20, 0, tzinfo=MENDOZA)
        for paso in range(3):
            self.mandar(15 - paso, 50, inicio + timedelta(minutes=10 * paso))

        self.como(self.token_productor)
        respuesta = self.client.get('/api/lecturas/ultimas/')
        self.assertEqual(respuesta.status_code, 200)
        fechas = [item['fecha'] for item in respuesta.json()]
        self.assertEqual(fechas, sorted(fechas))
        self.assertEqual(len(fechas), 3)

    def test_lista_lecturas_filtro_por_finca(self):
        self.como(self.token_estacion)
        self.mandar(12, 50, datetime(2026, 7, 1, 21, 0, tzinfo=MENDOZA))
        self.como(self.token_estacion_otra)
        self.mandar(11, 55, datetime(2026, 7, 1, 21, 10, tzinfo=MENDOZA))

        self.como(self.token_productor)
        filtradas = self.client.get(
            '/api/lecturas/ultimas/',
            {'finca': self.finca.id},
        ).json()
        self.assertEqual(len(filtradas), 1)
        self.assertEqual(filtradas[0]['estacion'], 'E1')

    @override_settings(PRONOSTICO_MODO='demo', PRONOSTICO_DEMO_MINIMA=-2.0)
    def test_demo_crea_alerta_alto_con_escenario_helada(self):
        """Perfil 'helada' del simulador: 20 lecturas deben disparar ALTO."""
        rng = random.Random(42)
        self.como(self.token_estacion)
        inicio = datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA)
        for paso in range(20):
            temperatura, humedad = generar_lectura(
                'estacion_tupungato',
                paso,
                escenario='helada',
                rng=rng,
                total_pasos=20,
            )
            self.mandar(temperatura, humedad, inicio + timedelta(minutes=10 * paso))

        niveles = list(Alerta.objects.order_by('fecha').values_list('nivel', flat=True))
        self.assertIn('ALTO', niveles)
        self.assertEqual(niveles[-1], 'ALTO')

    def test_lista_alertas_desde_id(self):
        """El cliente de consola usa desde_id para polling incremental."""
        self.como(self.token_estacion)
        inicio = datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA)
        for paso in range(20):
            self.mandar(
                round(7.5 - 0.38 * paso, 1),
                62 + paso * 0.6,
                inicio + timedelta(minutes=10 * paso),
            )
        alertas = list(Alerta.objects.order_by('id'))
        self.assertGreaterEqual(len(alertas), 2)

        self.como(self.token_productor)
        primeras = self.client.get('/api/alertas/').json()
        self.assertEqual(len(primeras), len(alertas))

        solo_nuevas = self.client.get(
            '/api/alertas/',
            {'desde_id': alertas[0].id},
        ).json()
        ids = [alerta['id'] for alerta in solo_nuevas]
        self.assertNotIn(alertas[0].id, ids)
        self.assertIn(alertas[-1].id, ids)

    def test_productor_ajeno_no_puede_atender_alerta(self):
        self.como(self.token_estacion)
        self.mandar(1.5, 70, datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA))
        alerta = Alerta.objects.get()

        otro = User.objects.get(username='otro')
        token_otro = Token.objects.create(user=otro).key
        self.como(token_otro)
        respuesta = self.client.patch(
            f'/api/alertas/{alerta.id}/',
            {'atendida': True},
            format='json',
        )
        # 404: la alerta no es visible para el productor ajeno
        self.assertEqual(respuesta.status_code, 404)
        alerta.refresh_from_db()
        self.assertFalse(alerta.atendida)


@override_settings(PRONOSTICO_MODO='offline')
class GatewayTests(APITestCase):
    def setUp(self):
        productor = Productor.objects.create(
            usuario=User.objects.create_user('p'),
            nombre='P',
        )
        finca = Finca.objects.create(
            productor=productor,
            nombre='F',
            departamento='Tupungato',
            latitud=-33.37,
            longitud=-69.15,
        )
        usuario = User.objects.create(username='est_gw')
        Estacion.objects.create(finca=finca, nombre='GW', usuario=usuario)
        self.token = Token.objects.create(user=usuario).key

    def test_datagrama_invalido(self):
        self.assertEqual(procesar_datagrama(b'hola', 'http://localhost:1')['estado'], 400)
        self.assertEqual(
            procesar_datagrama(b'{"temperatura": 3}', 'http://localhost:1')['estado'],
            400,
        )

    def test_gateway_datagrama_valido(self):
        payload = {
            'token': self.token,
            'temperatura': 8.0,
            'humedad': 60.0,
            'fecha': datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA).isoformat(),
        }

        class RespuestaFalsa:
            status_code = 201
            headers = {'Content-Type': 'application/json'}

            def json(self):
                return {'riesgo': 'BAJO', 'alerta': None}

        with mock.patch.dict(os.environ, {'API_HOST': ''}):
            with mock.patch(
                'estaciones.gateway_udp.requests.post',
                return_value=RespuestaFalsa(),
            ) as falso_post:
                resultado = procesar_datagrama(
                    json.dumps(payload).encode('utf-8'),
                    'http://api.local',
                )

        self.assertEqual(resultado, {'estado': 201, 'riesgo': 'BAJO', 'alerta': None})
        args, kwargs = falso_post.call_args
        self.assertEqual(args[0], 'http://api.local/api/lecturas/')
        self.assertEqual(kwargs['headers']['Authorization'], f'Token {self.token}')
        self.assertNotIn('Host', kwargs['headers'])
        self.assertNotIn('token', kwargs['json'])
        self.assertEqual(kwargs['json']['temperatura'], 8.0)

    def test_gateway_manda_el_host_publico(self):
        payload = {
            'token': self.token,
            'temperatura': 8.0,
            'humedad': 60.0,
            'fecha': datetime(2026, 7, 1, 23, 0, tzinfo=MENDOZA).isoformat(),
        }

        class RespuestaFalsa:
            status_code = 201
            headers = {'Content-Type': 'application/json'}

            def json(self):
                return {'riesgo': 'BAJO', 'alerta': None}

        with mock.patch.dict(os.environ, {'API_HOST': 'heladas.lyntrix.com.ar'}):
            with mock.patch(
                'estaciones.gateway_udp.requests.post',
                return_value=RespuestaFalsa(),
            ) as falso_post:
                procesar_datagrama(
                    json.dumps(payload).encode('utf-8'),
                    'http://heladas_web:8000',
                )

        headers = falso_post.call_args.kwargs['headers']
        self.assertEqual(headers['Host'], 'heladas.lyntrix.com.ar')
        self.assertEqual(headers['Authorization'], f'Token {self.token}')
