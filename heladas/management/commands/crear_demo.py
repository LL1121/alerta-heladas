"""
Carga los datos de la demo: admin_demo, productor_demo, productor_otro, fincas y estaciones.

productor_demo posee Los Álamos y El Carrizal.
productor_otro posee La Llave (clave al azar; no hace falta loguearse en la defensa).
admin_demo (staff) ve todas.

Claves (nunca fijas por defecto en producción):
  DEMO_CLAVE_ADMIN       clave de admin_demo      (si falta, se genera una al azar)
  DEMO_CLAVE_PRODUCTOR   clave de productor_demo  (DEMO_CLAVE es un alias; si falta, al azar)
demo.sh exporta claves sencillas solo para la demo local de aula.
"""
import json
import os
import secrets

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from rest_framework.authtoken.models import Token

from estaciones.simulador import ruta_tokens
from heladas.models import Alerta, DemoEstado, Estacion, Finca, Lectura, Productor, Pronostico

# nombre, departamento, latitud, longitud, usuario estación, dueño (username productor)
FINCAS = [
    ('Finca Los Álamos', 'Tupungato', -33.37, -69.15, 'estacion_tupungato', 'productor_demo'),
    ('Finca El Carrizal', 'Tunuyán', -33.58, -69.02, 'estacion_tunuyan', 'productor_demo'),
    ('Finca La Llave', 'San Rafael', -34.62, -68.33, 'estacion_sanrafael', 'productor_otro'),
]


class Command(BaseCommand):
    help = 'Crea admin, productores, fincas y estaciones de demostración'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reiniciar',
            action='store_true',
            help='Borra lecturas, alertas, pronósticos y estado demo; regenera las claves',
        )
        parser.add_argument(
            '--mostrar',
            action='store_true',
            help='Vuelve a imprimir los tokens. Las claves solo se muestran si se regeneran.',
        )

    def _usuario_demo(self, username, es_admin, clave_fija, opciones):
        """Crea el usuario y fija su clave al crearlo, con --reiniciar o si hay clave fija."""
        usuario, creado = User.objects.get_or_create(username=username)
        usuario.is_staff = es_admin
        usuario.is_superuser = es_admin
        if creado or opciones['reiniciar'] or clave_fija:
            clave = clave_fija or secrets.token_urlsafe(12)
            usuario.set_password(clave)
            if clave_fija:
                self.stdout.write(
                    f'Usuario {username} listo con la clave configurada en el entorno.'
                )
            else:
                self.stdout.write(self.style.WARNING(
                    f'Usuario {username}. Clave (anotala): {clave}'
                ))
        elif not opciones['mostrar']:
            self.stdout.write(f'Usuario {username} ya existía.')
        usuario.save()
        return usuario, creado

    def handle(self, *args, **opciones):
        if opciones['reiniciar']:
            Lectura.objects.all().delete()
            Alerta.objects.all().delete()
            Pronostico.objects.all().delete()
            DemoEstado.objects.all().delete()
            self.stdout.write('Se borraron lecturas, alertas, pronósticos y estado demo.')

        _, admin_creado = self._usuario_demo(
            'admin_demo',
            True,
            os.environ.get('DEMO_CLAVE_ADMIN', '').strip(),
            opciones,
        )
        clave_productor = (
            os.environ.get('DEMO_CLAVE_PRODUCTOR', '').strip()
            or os.environ.get('DEMO_CLAVE', '').strip()
        )
        usuario_demo, creado_demo = self._usuario_demo(
            'productor_demo', False, clave_productor, opciones,
        )
        # productor_otro: siempre clave al azar (no se usa en la demo de aula)
        usuario_otro, creado_otro = self._usuario_demo(
            'productor_otro', False, '', opciones,
        )
        creado = admin_creado or creado_demo or creado_otro

        productor_demo, _ = Productor.objects.get_or_create(
            usuario=usuario_demo,
            defaults={'nombre': 'Cooperativa Valle de Uco (demo)'},
        )
        productor_otro, _ = Productor.objects.get_or_create(
            usuario=usuario_otro,
            defaults={'nombre': 'Productor vecino (demo)'},
        )
        dueños = {
            'productor_demo': productor_demo,
            'productor_otro': productor_otro,
        }

        archivo = ruta_tokens()
        archivo.parent.mkdir(parents=True, exist_ok=True)

        tokens = {}
        tokens_nuevos = False
        for nombre, departamento, latitud, longitud, usuario_estacion, dueño in FINCAS:
            productor = dueños[dueño]
            finca, _ = Finca.objects.get_or_create(
                nombre=nombre,
                defaults={
                    'productor': productor,
                    'departamento': departamento,
                    'latitud': latitud,
                    'longitud': longitud,
                },
            )
            if finca.productor_id != productor.id:
                finca.productor = productor
                finca.departamento = departamento
                finca.latitud = latitud
                finca.longitud = longitud
                finca.save()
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

        DemoEstado.actual()  # asegura el singleton en normal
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
            self.stdout.write(
                'productor_demo ve Los Álamos y El Carrizal; '
                'productor_otro ve La Llave; admin_demo ve todas.'
            )
        else:
            self.stdout.write(
                'Tokens de estación ya existían y no se reimprimen. '
                'Usá --mostrar para verlos otra vez.'
            )
