from unittest import mock

from django.test import SimpleTestCase, override_settings

from heladas.notificaciones import notificar


class NotificacionesTests(SimpleTestCase):
    def alerta(self):
        return mock.Mock(nivel='ALTO', temperatura=-1.0, motivo='Helada en curso', finca=mock.Mock(nombre='Los Álamos'))

    @override_settings(NTFY_TOPICO='')
    @mock.patch('heladas.notificaciones.requests.post')
    def test_sin_topico_no_manda_nada(self, falso_post):
        self.assertFalse(notificar(self.alerta()))
        falso_post.assert_not_called()

    @override_settings(NTFY_TOPICO='heladas-demo-prueba')
    @mock.patch('heladas.notificaciones.requests.post')
    def test_con_topico_manda_a_ntfy(self, falso_post):
        self.assertTrue(notificar(self.alerta()))
        self.assertEqual(falso_post.call_args.args[0], 'https://ntfy.sh/heladas-demo-prueba')
