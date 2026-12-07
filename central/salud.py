"""Chequeo vivo para el healthcheck del contenedor. No exige sesión."""
from django.db import connection
from django.http import JsonResponse


def salud(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
    except Exception:
        return JsonResponse({'estado': 'error'}, status=503)
    return JsonResponse({'estado': 'ok'})
