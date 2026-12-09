"""
Carga los datos de la demo: admin, productor, tres fincas de Mendoza y una estación por finca.

Claves fijas de aula (solo demo local, documentadas en README):
  admin_demo / admin_demo
  productor_demo / productor_demo

Los tokens de estación se guardan en estaciones/tokens_demo.json (no se sube al repo).
"""
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from rest_framework.authtoken.models import Token

from heladas.models import Alerta, DemoEstado, Estacion, Finca, Lectura, Productor, Pronostico

FINCAS = [
    # nombre, departamento, latitud, longitud, usuario de la estación
    ('Finca Los Álamos', 'Tupungato', -33.37, -69.15, 'estacion_tupungato'),
    ('Finca El Carrizal', 'Tunuyán', -33.58, -69.02, 'estacion_tunuyan'),
    ('Finca La Llave', 'San Rafael', -34.62, -68.33, 'estacion_sanrafael'),
]
ARCHIVO_TOKENS = Path(settings.BASE_DIR) / 'estaciones' / 'tokens_demo.json'


class Command(BaseCommand):
    help = 'Crea admin, productor, fincas y estaciones de demostración'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reiniciar',
            action='store_true',
            help='Borra lecturas, alertas y pronósticos; reinicia escenario demo',
        )

    def handle(self, *args, **opciones):
        if opciones['reiniciar']:
            Lectura.objects.all().delete()
            Alerta.objects.all().delete()
            Pronostico.objects.all().delete()
            DemoEstado.objects.all().delete()
            self.stdout.write('Se borraron lecturas, alertas, pronósticos y estado demo.')

        clave_admin = settings.DEMO_CLAVE_ADMIN
        clave_productor = settings.DEMO_CLAVE_PRODUCTOR

        admin, _ = User.objects.get_or_create(username='admin_demo')
        admin.set_password(clave_admin)
        admin.is_staff = True
        admin.is_superuser = True
        admin.save()
        self.stdout.write(self.style.WARNING(
            f'Usuario admin_demo (staff). Clave: {clave_admin}'
        ))

        usuario, _ = User.objects.get_or_create(username='productor_demo')
        usuario.set_password(clave_productor)
        usuario.is_staff = False
        usuario.is_superuser = False
        usuario.save()
        self.stdout.write(self.style.WARNING(
            f'Usuario productor_demo. Clave: {clave_productor}'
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
            # Si la finca ya existía sin productor correcto, la reasignamos al demo
            if finca.productor_id != productor.id:
                finca.productor = productor
                finca.save(update_fields=['productor'])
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

        DemoEstado.actual()  # asegura el singleton en normal
        ARCHIVO_TOKENS.write_text(json.dumps(tokens, indent=2))
        self.stdout.write(self.style.SUCCESS(
            f'Listo: {len(tokens)} estaciones. Tokens en {ARCHIVO_TOKENS.name}'
        ))
        self.stdout.write(
            'Credenciales solo para demo local (no usar en producción).'
        )
