"""Consulta del pronóstico horario a Open-Meteo (https://open-meteo.com), gratis y sin clave."""
from datetime import datetime, timedelta

import requests
from django.conf import settings
from django.utils import timezone

from .models import DemoEstado, Pronostico

URL_OPEN_METEO = 'https://api.open-meteo.com/v1/forecast'


def pedir_a_open_meteo(latitud, longitud):
    parametros = {
        'latitude': latitud,
        'longitude': longitud,
        'hourly': 'temperature_2m',
        'forecast_days': 2,
        'timezone': 'America/Argentina/Mendoza',
    }
    respuesta = requests.get(URL_OPEN_METEO, params=parametros, timeout=5)
    respuesta.raise_for_status()
    datos = respuesta.json()
    return list(zip(datos['hourly']['time'], datos['hourly']['temperature_2m']))


def minima_en_ventana(horas, desde, cantidad_horas=12):
    """Temperatura mínima pronosticada entre 'desde' y 'desde + cantidad_horas'."""
    inicio = timezone.localtime(desde).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    fin = inicio + timedelta(hours=cantidad_horas)
    valores = [temp for hora, temp in horas
               if temp is not None and inicio <= datetime.fromisoformat(hora) <= fin]
    return min(valores) if valores else None


def _fallo_pronostico_forzado():
    """El modo demo puede simular Open-Meteo caída sin tocar settings globales."""
    if not getattr(settings, 'DEMO_MODO', False):
        return False
    return DemoEstado.actual().forzar_fallo_pronostico


def obtener_minima(finca, desde=None):
    """Devuelve {'minima': float o None, 'fuente': str}. Nunca corta el flujo si no hay internet."""
    desde = desde or timezone.now()
    modo = settings.PRONOSTICO_MODO

    if _fallo_pronostico_forzado():
        guardado = Pronostico.objects.filter(finca=finca).first()
        if guardado is None:
            return {'minima': None, 'fuente': 'sin datos (API caída)'}
        return {
            'minima': minima_en_ventana(guardado.horas, desde),
            'fuente': f'caché ({guardado.fuente})',
        }

    if modo == 'demo':
        return {'minima': settings.PRONOSTICO_DEMO_MINIMA, 'fuente': 'demo'}

    guardado = Pronostico.objects.filter(finca=finca).first()
    vigente = (
        guardado
        and timezone.now() - guardado.consultado
        < timedelta(minutes=settings.PRONOSTICO_MINUTOS_CACHE)
    )

    if modo == 'online' and not vigente:
        try:
            horas = pedir_a_open_meteo(finca.latitud, finca.longitud)
            guardado, _ = Pronostico.objects.update_or_create(
                finca=finca,
                defaults={
                    'consultado': timezone.now(),
                    'horas': horas,
                    'fuente': 'open-meteo',
                },
            )
        except (requests.RequestException, KeyError, ValueError):
            pass  # sin internet o API caída: seguimos con lo que haya guardado

    if guardado is None:
        return {'minima': None, 'fuente': 'sin datos'}
    return {'minima': minima_en_ventana(guardado.horas, desde), 'fuente': guardado.fuente}
