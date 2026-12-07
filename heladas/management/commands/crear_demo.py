"""
Carga los datos de la demo: un productor, tres fincas reales de Mendoza y una estación por finca.
Cada estación tiene su usuario y su token. La clave y los tokens se imprimen una sola vez
(la primera, o con --reiniciar / --mostrar). El archivo no se sube al repo: en local queda
en estaciones/tokens_demo.json y en el servidor en TOKENS_DEMO_PATH.
"""
import json
import os
import secrets

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from rest_framework.authtoken.models import Token

from estaciones.simulador import ruta_tokens
from heladas.models import Alerta, Estacion, Finca, Lectura, Productor, Pronostico

FINCAS = [
    # nombre, departamento, latitud, longitud, usuario de la estación
    ('Finca Los Álamos', 'Tupungato', -33.37, -69.15, 'estacion_tupungato'),
    ('Finca El Carrizal', 'Tunuyán', -33.58, -69.02, 'estacion_tunuyan'),
    ('Finca La Llave', 'San Rafael', -34.62, -68.33, 'estacion_sanrafael'),
]


class Command(BaseCommand):
    help = 'Crea productor, fincas y estaciones de demostración'

    def add_arguments(self, parser):
        parser.add_argument('--reiniciar', action='store_true', help='Borra lecturas, alertas y pronósticos')
        parser.add_argument(
            '--mostrar',
            action='store_true',
            help='Vuelve a imprimir los tokens. La clave solo se muestra si se regenera.',
        )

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
        elif not opciones['mostrar']:
            self.stdout.write('Usuario productor_demo ya existía.')
        productor, _ = Productor.objects.get_or_create(
            usuario=usuario,
            defaults={'nombre': 'Cooperativa Valle de Uco (demo)'},
        )

        archivo = ruta_tokens()
        archivo.parent.mkdir(parents=True, exist_ok=True)

        tokens = {}
        tokens_nuevos = False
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
            token, token_creado = Token.objects.get_or_create(user=cuenta)
            if token_creado:
                tokens_nuevos = True
            tokens[usuario_estacion] = token.key

        archivo.write_text(json.dumps(tokens, indent=2) + '\n', encoding='utf-8')
        imprimir = tokens_nuevos or creado or opciones['reiniciar'] or opciones['mostrar']
        if imprimir:
            for nombre_estacion, clave_token in tokens.items():
                self.stdout.write(self.style.WARNING(
                    f'Token {nombre_estacion}: {clave_token}'
                ))
            self.stdout.write(self.style.SUCCESS(
                f'Listo: {len(tokens)} estaciones. Tokens en {archivo.name}'
            ))
        else:
            self.stdout.write(
                'Tokens de estación ya existían y no se reimprimen. '
                'Usá --mostrar para verlos otra vez.'
            )
