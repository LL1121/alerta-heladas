from django.conf import settings
from rest_framework.permissions import BasePermission

from .models import Finca

USUARIOS_DEMO = {'admin_demo', 'productor_demo'}


def demo_habilitado():
    return bool(getattr(settings, 'DEMO_MODO', False))


def puede_controlar_demo(usuario):
    if not demo_habilitado() or not getattr(usuario, 'is_authenticated', False):
        return False
    return usuario.is_staff or usuario.username in USUARIOS_DEMO


class EsEstacion(BasePermission):
    """Solo los usuarios que son estaciones pueden mandar lecturas."""
    message = 'Solo una estación meteorológica puede enviar lecturas.'

    def has_permission(self, request, view):
        return hasattr(request.user, 'estacion')


class EsProductorOAdmin(BasePermission):
    """Las estaciones mandan datos pero no consultan fincas ni alertas."""
    message = 'Este usuario no puede consultar datos.'

    def has_permission(self, request, view):
        return request.user.is_staff or hasattr(request.user, 'productor')


class PuedeSimularDemo(BasePermission):
    """Controles de simulación: solo con DEMO_MODO y usuarios demo/staff/productor."""
    message = 'La simulación está deshabilitada o no tenés permiso.'

    def has_permission(self, request, view):
        return puede_controlar_demo(request.user)


def fincas_visibles(usuario):
    if usuario.is_staff:
        return Finca.objects.all()
    return Finca.objects.filter(productor__usuario=usuario)
