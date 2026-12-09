import json
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import requests
from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from heladas.models import DemoEstado, Finca, Productor, Pronostico
from heladas.pronostico import minima_en_ventana, obtener_minima

FIXTURE = json.loads((Path(__file__).parents[1] / 'fixtures' / 'open_meteo_tupungato.json').read_text())
MENDOZA = ZoneInfo('America/Argentina/Mendoza')
MEDIANOCHE = datetime(2026, 12, 7, 0, 0, tzinfo=MENDOZA)


def respuesta_falsa(*args, **kwargs):
    respuesta = mock.Mock()
    respuesta.json.return_value = FIXTURE
    respuesta.raise_for_status.return_value = None
    return respuesta


class PronosticoTests(TestCase):
    def setUp(self):
        productor = Productor.objects.create(usuario=User.objects.create(username='p'), nombre='P')
        self.finca = Finca.objects.create(productor=productor, nombre='F', departamento='Tupungato',
                                          latitud=-33.37, longitud=-69.15)

    def test_minima_de_las_proximas_12_horas(self):
        horas = list(zip(FIXTURE['hourly']['time'], FIXTURE['hourly']['temperature_2m']))
        self.assertEqual(minima_en_ventana(horas, MEDIANOCHE), 15.4)

    @override_settings(PRONOSTICO_MODO='online')
    @mock.patch('heladas.pronostico.requests.get', side_effect=respuesta_falsa)
    def test_online_consulta_y_guarda(self, falso_get):
        resultado = obtener_minima(self.finca, MEDIANOCHE)
        self.assertEqual(resultado, {'minima': 15.4, 'fuente': 'open-meteo'})
        self.assertTrue(Pronostico.objects.filter(finca=self.finca).exists())
        obtener_minima(self.finca, MEDIANOCHE)
        self.assertEqual(falso_get.call_count, 1)  # la segunda vez usa lo guardado

    @override_settings(PRONOSTICO_MODO='online')
    @mock.patch('heladas.pronostico.requests.get', side_effect=requests.ConnectionError)
    def test_sin_internet_no_rompe(self, _):
        self.assertEqual(obtener_minima(self.finca, MEDIANOCHE), {'minima': None, 'fuente': 'sin datos'})

    @override_settings(DEMO_MODO=True, PRONOSTICO_MODO='demo', PRONOSTICO_DEMO_MINIMA=-3.0)
    def test_modo_demo_sigue_el_escenario(self):
        estado = DemoEstado.actual()
        estado.escenario = DemoEstado.NORMAL
        estado.save()
        normal = obtener_minima(self.finca)
        self.assertEqual(normal['minima'], 6.0)
        self.assertEqual(normal['fuente'], 'demo/normal')

        estado.escenario = DemoEstado.MEDIO
        estado.save()
        medio = obtener_minima(self.finca)
        self.assertEqual(medio['minima'], 1.5)
        self.assertEqual(medio['fuente'], 'demo/medio')

        estado.escenario = DemoEstado.HELADA
        estado.save()
        helada = obtener_minima(self.finca)
        self.assertEqual(helada['minima'], -3.0)  # PRONOSTICO_DEMO_MINIMA
        self.assertEqual(helada['fuente'], 'demo/helada')
