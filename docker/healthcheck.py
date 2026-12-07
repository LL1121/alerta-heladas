"""Healthcheck HTTP de heladas_web. No publica nada: corre dentro del contenedor."""
import os
import sys
import urllib.error
import urllib.request


def main():
    bruto = os.environ.get('DJANGO_ALLOWED_HOSTS', 'heladas.lyntrix.com.ar')
    host = bruto.split(',')[0].strip() or 'heladas.lyntrix.com.ar'
    pedido = urllib.request.Request(
        'http://127.0.0.1:8000/salud/',
        headers={'Host': host},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=3) as respuesta:
            return 0 if respuesta.status == 200 else 1
    except (urllib.error.URLError, TimeoutError, OSError):
        return 1


if __name__ == '__main__':
    sys.exit(main())
