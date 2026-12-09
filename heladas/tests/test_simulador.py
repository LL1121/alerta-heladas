import random
import unittest

from estaciones.simulador import generar_lectura, perfil_de


class SimuladorRealistaTests(unittest.TestCase):
    def test_perfiles_distintos_por_estacion(self):
        rng_a = random.Random(1)
        rng_b = random.Random(1)
        t_tupu, _ = generar_lectura('estacion_tupungato', 0, 'normal', rng=rng_a)
        t_sr, _ = generar_lectura('estacion_sanrafael', 0, 'normal', rng=rng_b)
        self.assertLess(t_tupu, t_sr)
        self.assertLess(
            perfil_de('estacion_tupungato')['temp_normal'],
            perfil_de('estacion_sanrafael')['temp_normal'],
        )

    def test_semilla_reproduce_lecturas(self):
        a = [generar_lectura('estacion_tupungato', i, 'helada', rng=random.Random(42), total_pasos=20)
             for i in range(10)]
        b = [generar_lectura('estacion_tupungato', i, 'helada', rng=random.Random(42), total_pasos=20)
             for i in range(10)]
        self.assertEqual(a, b)

    def test_helada_baja_hacia_cero(self):
        rng = random.Random(7)
        primera, _ = generar_lectura('estacion_tupungato', 0, 'helada', rng=rng, total_pasos=20)
        rng = random.Random(7)
        # Avanzamos el mismo RNG como lo haría el loop
        for paso in range(19):
            ultima, hum = generar_lectura(
                'estacion_tupungato', paso, 'helada', rng=rng, total_pasos=20,
            )
        self.assertLess(ultima, primera)
        self.assertLess(ultima, 2.0)
        self.assertGreater(hum, 50)

    def test_fuera_de_rango(self):
        temp, hum = generar_lectura(
            'estacion_tupungato',
            0,
            'fuera_de_rango',
            estado={'objetivo': 'estacion_tupungato'},
        )
        self.assertGreater(temp, 60)
        self.assertGreater(hum, 100)

    def test_firma_legacy_helada(self):
        """Compatibilidad: generar_lectura(paso, 'helada')."""
        random.seed(0)
        temp, hum = generar_lectura(5, 'helada')
        self.assertTrue(-5 < temp < 15)
        self.assertTrue(20 < hum <= 96)
