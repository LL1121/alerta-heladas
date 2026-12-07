"""
Simulador de estaciones meteorológicas.

Simula una noche de 5 horas en ~1 minuto: cada lectura representa 10 minutos.
La última lectura cae en la hora actual, así que la noche simulada termina "ahora".

  python estaciones/simulador.py                      # noche tranquila, por UDP
  python estaciones/simulador.py --escenario helada   # Tupungato se congela
  python estaciones/simulador.py --transporte http    # sin gateway, directo a la API
"""
import argparse
import json
import os
import random
import socket
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ZONA = timezone(timedelta(hours=-3))  # Mendoza

# temperatura inicial, cuánto baja por lectura, humedad inicial
PERFILES = {
    'tranquila': (13.0, 0.12, 45),
    'helada': (7.5, 0.38, 62),
}


def ruta_tokens():
    """Archivo de tokens. En el servidor, TOKENS_DEMO_PATH apunta al volumen compartido."""
    configurada = os.environ.get('TOKENS_DEMO_PATH', '').strip()
    if configurada:
        return Path(configurada)
    return Path(__file__).resolve().parent / 'tokens_demo.json'


def generar_lectura(paso, perfil):
    inicial, baja, humedad = PERFILES[perfil]
    temperatura = inicial - baja * paso + random.uniform(-0.2, 0.2)
    humedad = min(95, humedad + paso * 0.6 + random.uniform(-2, 2))
    return round(temperatura, 1), round(humedad, 1)


def enviar_udp(sock, destino, mensaje):
    sock.sendto(json.dumps(mensaje).encode('utf-8'), destino)
    try:
        datos, _ = sock.recvfrom(2048)
        return json.loads(datos.decode('utf-8'))
    except socket.timeout:
        return {'estado': None, 'error': 'sin respuesta (UDP no garantiza la entrega)'}


def encabezados(token):
    """Igual que el gateway: API_HOST evita el Host `heladas_web`, que Django rechaza."""
    headers = {'Authorization': f'Token {token}'}
    host = os.environ.get('API_HOST', '').strip()
    if host:
        headers['Host'] = host
    return headers


def enviar_http(url_api, mensaje):
    cuerpo = {clave: valor for clave, valor in mensaje.items() if clave != 'token'}
    token = mensaje['token']
    try:
        respuesta = requests.post(
            f'{url_api}/api/lecturas/',
            json=cuerpo,
            headers=encabezados(token),
            timeout=5,
        )
        cuerpo_respuesta = respuesta.json()
        return {
            'estado': respuesta.status_code,
            'riesgo': cuerpo_respuesta.get('riesgo'),
            'alerta': cuerpo_respuesta.get('alerta'),
        }
    except requests.RequestException:
        return {'estado': None, 'error': 'La API no responde'}


def estacion(nombre, token, perfil, argumentos, inicio):
    sock = None
    if argumentos.transporte == 'udp':
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(3)
    destino = (argumentos.gateway, argumentos.puerto)

    for paso in range(argumentos.lecturas):
        temperatura, humedad = generar_lectura(paso, perfil)
        fecha = inicio + timedelta(minutes=argumentos.minutos * paso)
        mensaje = {'token': token, 'temperatura': temperatura, 'humedad': humedad, 'fecha': fecha.isoformat()}
        if sock:
            resultado = enviar_udp(sock, destino, mensaje)
        else:
            resultado = enviar_http(argumentos.api, mensaje)

        aviso = f"  <<< ALERTA #{resultado['alerta']}" if resultado.get('alerta') else ''
        print(f"[{fecha:%H:%M}] {nombre:20} {temperatura:5.1f} °C {humedad:4.0f} % -> "
              f"{resultado.get('riesgo') or resultado.get('error')}{aviso}")
        time.sleep(argumentos.intervalo)

    if sock:
        sock.close()


def main():
    parser = argparse.ArgumentParser(description='Simulador de estaciones meteorológicas')
    parser.add_argument('--escenario', choices=['tranquila', 'helada'], default='tranquila')
    parser.add_argument(
        '--congelar',
        default='estacion_tupungato',
        help='Estación que se congela en el escenario helada',
    )
    parser.add_argument('--transporte', choices=['udp', 'http'], default='udp')
    parser.add_argument('--gateway', default='127.0.0.1')
    parser.add_argument('--puerto', type=int, default=9999)
    parser.add_argument('--api', default='http://127.0.0.1:8000')
    parser.add_argument('--lecturas', type=int, default=30)
    parser.add_argument(
        '--minutos',
        type=int,
        default=10,
        help='Minutos de la noche que representa cada lectura',
    )
    parser.add_argument(
        '--intervalo',
        type=float,
        default=2,
        help='Segundos reales entre lecturas',
    )
    argumentos = parser.parse_args()

    archivo = ruta_tokens()
    if not archivo.exists():
        print(f"No encuentro {archivo.name}. Corré antes 'python manage.py crear_demo'.")
        return 1
    tokens = json.loads(archivo.read_text(encoding='utf-8'))

    ahora = datetime.now(ZONA).replace(second=0, microsecond=0)
    inicio = ahora - timedelta(minutes=argumentos.minutos * (argumentos.lecturas - 1))
    print(f'Simulando de {inicio:%H:%M} a {ahora:%H:%M} ({argumentos.escenario}, por {argumentos.transporte.upper()})')

    hilos = []
    for nombre, token in tokens.items():
        perfil = 'helada' if argumentos.escenario == 'helada' and nombre == argumentos.congelar else 'tranquila'
        hilo = threading.Thread(target=estacion, args=(nombre, token, perfil, argumentos, inicio))
        hilo.start()
        hilos.append(hilo)
    for hilo in hilos:
        hilo.join()
    print('Fin de la noche simulada.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
