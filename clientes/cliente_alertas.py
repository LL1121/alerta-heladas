"""
Cliente de consola del productor: se loguea, pide un token y queda escuchando alertas nuevas.
"""
import os
import time
from getpass import getpass

import requests

URL_API = os.environ.get('HELADAS_API', 'http://127.0.0.1:8000')
COLORES = {'ALTO': '\033[41;97m', 'MEDIO': '\033[43;30m'}
NORMAL = '\033[0m'


def pedir_token(usuario, clave):
    respuesta = requests.post(f'{URL_API}/api/token/', json={'username': usuario, 'password': clave}, timeout=5)
    if respuesta.status_code != 200:
        return None
    return respuesta.json()['token']


def mostrar_fincas(cabeceras):
    for finca in requests.get(f'{URL_API}/api/fincas/', headers=cabeceras, timeout=5).json():
        print(f"  - {finca['nombre']} ({finca['departamento']}), {len(finca['estaciones'])} estación/es")


def escuchar_alertas(cabeceras, cada=2, vueltas=None):
    ultimo_id = 0
    vistas = 0
    while vueltas is None or vistas < vueltas:
        respuesta = requests.get(
            f'{URL_API}/api/alertas/',
            params={'desde_id': ultimo_id},
            headers=cabeceras,
            timeout=5,
        )
        for alerta in sorted(respuesta.json(), key=lambda a: a['id']):
            color = COLORES.get(alerta['nivel'], '')
            resumen = (
                f"{alerta['finca_nombre']}: {alerta['temperatura']} °C "
                f"-> {alerta['motivo']}"
            )
            print(f"\a{color} {alerta['nivel']} {NORMAL} {resumen}")
            ultimo_id = max(ultimo_id, alerta['id'])
        vistas += 1
        time.sleep(cada)


def main():
    usuario = os.environ.get('HELADAS_USUARIO') or input('Usuario: ')
    clave = os.environ.get('HELADAS_CLAVE') or getpass('Clave: ')
    try:
        token = pedir_token(usuario, clave)
        if token is None:
            print('Usuario o clave incorrectos.')
            return
        cabeceras = {'Authorization': f'Token {token}'}
        print('Sesión iniciada. Tus fincas:')
        mostrar_fincas(cabeceras)
        print('Esperando alertas (Ctrl+C para salir)...')
        vueltas = int(os.environ['HELADAS_VUELTAS']) if os.environ.get('HELADAS_VUELTAS') else None
        escuchar_alertas(cabeceras, vueltas=vueltas)
    except requests.exceptions.ConnectionError:
        print("Error de conexión: ¿iniciaste el servidor con 'python manage.py runserver'?")
    except KeyboardInterrupt:
        print('\nChau!')


if __name__ == '__main__':
    main()
