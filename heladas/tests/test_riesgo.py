from datetime import datetime, timedelta

from django.test import SimpleTestCase

from heladas.riesgo import ALTO, BAJO, MEDIO, calcular_riesgo, punto_de_rocio, tendencia_por_hora


class PuntoDeRocioTests(SimpleTestCase):
    def test_valores_conocidos(self):
        self.assertAlmostEqual(punto_de_rocio(20, 50), 9.3, delta=0.2)
        self.assertAlmostEqual(punto_de_rocio(10, 100), 10, delta=0.1)


class TendenciaTests(SimpleTestCase):
    def test_con_pocas_lecturas_no_hay_tendencia(self):
        ahora = datetime(2026, 7, 1, 3, 0)
        self.assertIsNone(tendencia_por_hora([(ahora, 5), (ahora + timedelta(minutes=30), 4)]))

    def test_baja_de_dos_grados_en_una_hora(self):
        ahora = datetime(2026, 7, 1, 3, 0)
        lecturas = [(ahora + timedelta(minutes=30 * i), 6 - i) for i in range(3)]
        self.assertEqual(tendencia_por_hora(lecturas), -2.0)


class CalcularRiesgoTests(SimpleTestCase):
    def test_bajo_cero_es_alto_directo(self):
        self.assertEqual(calcular_riesgo(-0.5, -3)['nivel'], ALTO)

    def test_noche_templada_es_bajo(self):
        resultado = calcular_riesgo(12, 5, tendencia=-0.5, minima_pronostico=8)
        self.assertEqual(resultado['nivel'], BAJO)
        self.assertEqual(resultado['motivos'], [])

    def test_frio_y_bajando_es_alto(self):
        resultado = calcular_riesgo(3, -1, tendencia=-2.5)
        self.assertEqual(resultado['puntaje'], 4)
        self.assertEqual(resultado['nivel'], ALTO)

    def test_solo_el_pronostico_da_medio(self):
        self.assertEqual(calcular_riesgo(8, 3, minima_pronostico=-1)['nivel'], MEDIO)
