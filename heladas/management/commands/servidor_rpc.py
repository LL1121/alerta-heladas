"""
Servidor XML-RPC (Unidad 1, TP5): expone el riesgo como funciones remotas.
El cliente llama riesgo_finca("Finca Los Álamos") como si fuera una función local.
"""
from xmlrpc.server import SimpleXMLRPCServer

from django.core.management.base import BaseCommand

from heladas.models import Alerta, Finca
from heladas.servicios import riesgo_de_estacion


def riesgo_finca(nombre):
    finca = Finca.objects.filter(nombre__iexact=nombre).first()
    if finca is None:
        return {'error': f'No existe la finca {nombre}'}
    estacion = finca.estaciones.first()
    riesgo = riesgo_de_estacion(estacion) if estacion else None
    if riesgo is None:
        return {'finca': finca.nombre, 'nivel': 'SIN DATOS'}
    return {'finca': finca.nombre, 'nivel': riesgo['nivel'], 'temperatura': riesgo['temperatura'],
            'motivos': riesgo['motivos']}


def alertas_activas():
    return [f'{a.nivel} - {a.finca.nombre} - {a.temperatura} °C' for a in Alerta.objects.filter(atendida=False)[:10]]


def listar_fincas():
    return list(Finca.objects.values_list('nombre', flat=True))


class Command(BaseCommand):
    help = 'Levanta el servidor XML-RPC de consultas de riesgo'

    def add_arguments(self, parser):
        parser.add_argument('--puerto', type=int, default=9000)

    def handle(self, *args, **opciones):
        servidor = SimpleXMLRPCServer(('0.0.0.0', opciones['puerto']), allow_none=True, logRequests=False)
        servidor.register_function(riesgo_finca, 'riesgo_finca')
        servidor.register_function(alertas_activas, 'alertas_activas')
        servidor.register_function(listar_fincas, 'listar_fincas')
        self.stdout.write(f'Servidor RPC escuchando en el puerto {opciones["puerto"]}...')
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            self.stdout.write('\nServidor RPC detenido')
