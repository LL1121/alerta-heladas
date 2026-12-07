"""Avisos de alerta. La consola del servidor siempre; el celular solo si hay tópico de ntfy."""
import logging

import requests
from django.conf import settings

log = logging.getLogger(__name__)


def notificar(alerta):
    texto = f'[{alerta.nivel}] Riesgo de helada en {alerta.finca.nombre}: {alerta.temperatura} °C. {alerta.motivo}'
    print(f'*** ALERTA *** {texto}', flush=True)

    if not settings.NTFY_TOPICO:
        return False
    try:
        requests.post(
            f'https://ntfy.sh/{settings.NTFY_TOPICO}',
            data=texto.encode('utf-8'),
            headers={'Title': 'Alerta de helada', 'Priority': 'urgent' if alerta.nivel == 'ALTO' else 'high',
                     'Tags': 'snowflake'},
            timeout=3,
        )
        return True
    except requests.RequestException as error:
        log.warning('No se pudo mandar la notificación a ntfy: %s', error)
        return False
