"""
Gateway UDP (Unidad 1, TP4): recibe las lecturas que mandan las estaciones por UDP
y las reenvía a la API REST con el token de cada estación.

Estación --UDP (JSON)--> gateway --HTTP POST + Token--> API Django
"""
import argparse
import json
import os
import socket

import requests


def encabezados(token):
    """Arma el POST a la API.

    Django rechaza un Host con '_' (RFC 1034), así que `heladas_web:8000` no
    sirve aunque esté en ALLOWED_HOSTS. API_HOST es el nombre público.
    """
    headers = {'Authorization': f'Token {token}'}
    host = os.environ.get('API_HOST', '').strip()
    if host:
        headers['Host'] = host
    return headers


def procesar_datagrama(datos, url_api):
    """Recibe los bytes de un datagrama y devuelve el diccionario de respuesta para la estación."""
    try:
        mensaje = json.loads(datos.decode('utf-8'))
        token = mensaje.pop('token')
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, AttributeError):
        return {'estado': 400, 'error': 'Mensaje inválido: se espera JSON con token'}

    try:
        respuesta = requests.post(
            f'{url_api}/api/lecturas/',
            json=mensaje,
            headers=encabezados(token),
            timeout=5,
        )
    except requests.RequestException:
        return {'estado': 503, 'error': 'La API no responde'}

    cuerpo = respuesta.json() if respuesta.headers.get('Content-Type', '').startswith('application/json') else {}
    if respuesta.status_code == 201:
        return {'estado': 201, 'riesgo': cuerpo['riesgo'], 'alerta': cuerpo['alerta']}
    return {'estado': respuesta.status_code, 'error': cuerpo}


def main():
    parser = argparse.ArgumentParser(description='Gateway UDP -> API REST')
    parser.add_argument('--puerto', type=int, default=9999)
    parser.add_argument('--api', default='http://127.0.0.1:8000')
    argumentos = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(('0.0.0.0', argumentos.puerto))  # 0.0.0.0 para que lleguen estaciones de otras PCs
    print(f'Gateway UDP escuchando en el puerto {argumentos.puerto}, reenvía a {argumentos.api}', flush=True)

    try:
        while True:
            datos, direccion = sock.recvfrom(2048)
            respuesta = procesar_datagrama(datos, argumentos.api)
            sock.sendto(json.dumps(respuesta).encode('utf-8'), direccion)
            print(f'{direccion[0]}:{direccion[1]} -> {respuesta}', flush=True)
    except KeyboardInterrupt:
        print('\nGateway detenido')
    finally:
        sock.close()


if __name__ == '__main__':
    main()
