from rest_framework.permissions import BasePermission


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


def fincas_visibles(usuario):
    from .models import Finca
    if usuario.is_staff:
        return Finca.objects.all()
    return Finca.objects.filter(productor__usuario=usuario)
