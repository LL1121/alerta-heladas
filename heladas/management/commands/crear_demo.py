"""
Carga los datos de la demo: un productor, tres fincas reales de Mendoza y una estación por finca.
Cada estación tiene su usuario y su token; los tokens se guardan en estaciones/tokens_demo.json
para que los use el simulador (ese archivo no se sube al repo).
"""
import json
import os
import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from rest_framework.authtoken.models import Token

from heladas.models import Alerta, Estacion, Finca, Lectura, Productor, Pronostico

FINCAS = [
    # nombre, departamento, latitud, longitud, usuario de la estación
    ('Finca Los Álamos', 'Tupungato', -33.37, -69.15, 'estacion_tupungato'),
    ('Finca El Carrizal', 'Tunuyán', -33.58, -69.02, 'estacion_tunuyan'),
    ('Finca La Llave', 'San Rafael', -34.62, -68.33, 'estacion_sanrafael'),
]
ARCHIVO_TOKENS = Path(settings.BASE_DIR) / 'estaciones' / 'tokens_demo.json'


class Command(BaseCommand):
    help = 'Crea productor, fincas y estaciones de demostración'

    def add_arguments(self, parser):
        parser.add_argument('--reiniciar', action='store_true', help='Borra lecturas, alertas y pronósticos')

    def handle(self, *args, **opciones):
        if opciones['reiniciar']:
            Lectura.objects.all().delete()
            Alerta.objects.all().delete()
            Pronostico.objects.all().delete()
            self.stdout.write('Se borraron lecturas, alertas y pronósticos.')

        usuario, creado = User.objects.get_or_create(username='productor_demo')
        # Con --reiniciar (o al crear) se regenera la clave para que la demo no quede bloqueada
        if creado or opciones['reiniciar']:
            clave = os.environ.get('DEMO_CLAVE') or secrets.token_urlsafe(9)
            usuario.set_password(clave)
            usuario.save()
            if os.environ.get('DEMO_CLAVE'):
                self.stdout.write('Usuario productor_demo listo con la clave de DEMO_CLAVE.')
            else:
                self.stdout.write(self.style.WARNING(
                    f'Usuario productor_demo. Clave (anotala): {clave}'
                ))
        productor, _ = Productor.objects.get_or_create(
            usuario=usuario,
            defaults={'nombre': 'Cooperativa Valle de Uco (demo)'},
        )

        tokens = {}
        for nombre, departamento, latitud, longitud, usuario_estacion in FINCAS:
            finca, _ = Finca.objects.get_or_create(
                nombre=nombre,
                defaults={
                    'productor': productor,
                    'departamento': departamento,
                    'latitud': latitud,
                    'longitud': longitud,
                },
            )
            cuenta, _ = User.objects.get_or_create(username=usuario_estacion)
            cuenta.set_unusable_password()  # la estación entra solo con token
            cuenta.save()
            Estacion.objects.get_or_create(
                usuario=cuenta,
                defaults={
                    'finca': finca,
                    'nombre': f'Estación {departamento}',
                },
            )
            token, _ = Token.objects.get_or_create(user=cuenta)
            tokens[usuario_estacion] = token.key

        ARCHIVO_TOKENS.write_text(json.dumps(tokens, indent=2))
        self.stdout.write(self.style.SUCCESS(
            f'Listo: {len(tokens)} estaciones. Tokens en {ARCHIVO_TOKENS.name}'
        ))
