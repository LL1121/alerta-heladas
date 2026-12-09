"""
Simulador de estaciones meteorológicas.

Por defecto corre en modo continuo: lee el escenario vivo del servidor
(GET /api/demo/escenario/) y adapta las lecturas. Así los botones del panel
cambian el comportamiento en vivo y la alerta de helada sale por el pipeline
real (UDP → API → regla de riesgo).

Perfiles por estación (altitud/ubicación): Tupungato más frío, San Rafael más templado.
Curva nocturna no lineal, random walk, rachas de viento y humedad ligada a la temperatura.

  python estaciones/simulador.py --continuo                 # normal, consulta el servidor
  python estaciones/simulador.py --escenario helada         # una noche fría (una pasada)
  python estaciones/simulador.py --semilla 42 --lecturas 20 # reproducible para tests
  python estaciones/simulador.py --transporte http
"""
import argparse
import json
import os
import math
import random
import socket
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ZONA = timezone(timedelta(hours=-3))  # Mendoza

# Perfil base por estación: temp noche templada, temp objetivo helada, humedad base, rocio_offset
PERFILES_ESTACION = {
    'estacion_tupungato': {
        'nombre_corto': 'Tupungato',
        'temp_normal': 9.5,
        'temp_helada': -0.8,
        'temp_medio': 3.2,
        'humedad_base': 58,
        'enfriamiento': 1.15,  # baja más rápido (valle alto)
    },
    'estacion_tunuyan': {
        'nombre_corto': 'Tunuyán',
        'temp_normal': 12.0,
        'temp_helada': 2.5,
        'temp_medio': 5.5,
        'humedad_base': 52,
        'enfriamiento': 1.0,
    },
    'estacion_sanrafael': {
        'nombre_corto': 'San Rafael',
        'temp_normal': 14.0,
        'temp_helada': 4.0,
        'temp_medio': 7.0,
        'humedad_base': 48,
        'enfriamiento': 0.85,
    },
}

# Alias legacy para tests / CLI --escenario helada|tranquila
PERFILES_LEGACY = {
    'tranquila': 'normal',
    'helada': 'helada',
}


def ruta_tokens():
    """Archivo de tokens. En el servidor, TOKENS_DEMO_PATH apunta al volumen compartido."""
    configurada = os.environ.get('TOKENS_DEMO_PATH', '').strip()
    if configurada:
        return Path(configurada)
    return Path(__file__).resolve().parent / 'tokens_demo.json'


def perfil_de(estacion_id):
    return PERFILES_ESTACION.get(estacion_id, {
        'nombre_corto': estacion_id,
        'temp_normal': 12.0,
        'temp_helada': 1.0,
        'temp_medio': 4.0,
        'humedad_base': 50,
        'enfriamiento': 1.0,
    })


def _curva_enfriamiento(paso, total, intensidad):
    """Baja más rápido al principio y se aplana hacia el amanecer (sigmoid-like)."""
    if total <= 1:
        return 1.0
    progreso = min(1.0, max(0.0, paso / (total - 1)))
    # 1 - exp(-k x) normalizado: rápido al inicio
    k = 2.8 * intensidad
    crudo = 1 - math.exp(-k * progreso)
    techo = 1 - math.exp(-k)
    return crudo / techo if techo else progreso


def _humedad_desde_temp(temp, humedad_base, rng):
    """Humedad relativa sube cuando baja la temperatura (rocío más cerca)."""
    # A ~0 °C esperamos humedad alta; a 15 °C más seca
    factor = max(0.0, min(1.0, (12.0 - temp) / 14.0))
    humedad = humedad_base + factor * 35 + rng.uniform(-1.5, 1.5)
    return round(min(96.0, max(25.0, humedad)), 1)


def generar_lectura(estacion_id, paso, escenario='normal', rng=None, total_pasos=20, estado=None):
    """
    Genera (temperatura, humedad) realista para una estación y escenario.

    Compatibilidad: generar_lectura(paso, 'helada') sigue funcionando
    (estacion genérica + escenario legacy).
    """
    # Firma legacy: (paso, perfil_str)
    if isinstance(estacion_id, int) and isinstance(paso, str):
        paso_leg, perfil_leg = estacion_id, paso
        return generar_lectura(
            'estacion_tupungato',
            paso_leg,
            escenario=PERFILES_LEGACY.get(perfil_leg, perfil_leg),
            rng=rng,
            total_pasos=total_pasos,
            estado=estado,
        )

    rng = rng or random.Random()
    perfil = perfil_de(estacion_id)
    escenario = PERFILES_LEGACY.get(escenario, escenario)
    estado = estado if estado is not None else {}

    if escenario == 'fuera_de_rango' and estacion_id == estado.get('objetivo', 'estacion_tupungato'):
        return 999.0, 150.0  # el serializer de la API lo rechaza

    if escenario == 'helada':
        inicio = perfil['temp_normal'] - 1.5 * perfil['enfriamiento']
        objetivo = perfil['temp_helada']
        fraccion = _curva_enfriamiento(paso, total_pasos, perfil['enfriamiento'])
        base = inicio + (objetivo - inicio) * fraccion
    elif escenario == 'medio':
        inicio = perfil['temp_normal']
        objetivo = perfil['temp_medio']
        fraccion = _curva_enfriamiento(paso, max(12, total_pasos // 2), 1.0)
        base = inicio + (objetivo - inicio) * min(1.0, fraccion)
    else:  # normal / offline (offline se saltea en el loop) / pronostico_caido
        # Oscilación suave nocturna alrededor de temp_normal
        onda = math.sin(paso / 5.0) * 0.6
        base = perfil['temp_normal'] - 0.08 * paso * perfil['enfriamiento'] + onda
        base = max(perfil['temp_normal'] - 3.5, base)

    # Random walk persistente + racha de viento ocasional (calienta 0.4–1.2 °C)
    deriva = estado.setdefault('deriva', {}).setdefault(estacion_id, 0.0)
    deriva += rng.uniform(-0.15, 0.15)
    deriva = max(-0.8, min(0.8, deriva))
    estado['deriva'][estacion_id] = deriva

    racha = 0.0
    if rng.random() < 0.08:
        racha = rng.uniform(0.4, 1.2)

    temperatura = round(base + deriva + racha + rng.uniform(-0.12, 0.12), 1)
    humedad = _humedad_desde_temp(temperatura, perfil['humedad_base'], rng)
    return temperatura, humedad


def consultar_escenario(url_api):
    headers = {}
    host = os.environ.get('API_HOST', '').strip()
    if host:
        headers['Host'] = host
    try:
        respuesta = requests.get(f'{url_api}/api/demo/escenario/', headers=headers, timeout=3)
        if respuesta.status_code != 200:
            return {'escenario': 'normal', 'estacion_objetivo': 'estacion_tupungato'}
        return respuesta.json()
    except requests.RequestException:
        return {'escenario': 'normal', 'estacion_objetivo': 'estacion_tupungato'}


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
        try:
            cuerpo_respuesta = respuesta.json()
        except ValueError:
            cuerpo_respuesta = {}
        return {
            'estado': respuesta.status_code,
            'riesgo': cuerpo_respuesta.get('riesgo'),
            'alerta': cuerpo_respuesta.get('alerta'),
            'error': cuerpo_respuesta if respuesta.status_code >= 400 else None,
        }
    except requests.RequestException:
        return {'estado': None, 'error': 'La API no responde'}


def _enviar(argumentos, sock, destino, mensaje):
    if sock:
        return enviar_udp(sock, destino, mensaje)
    return enviar_http(argumentos.api, mensaje)


def ciclo_estacion(nombre, token, argumentos, rng, estado_compartido, lock):
    sock = None
    if argumentos.transporte == 'udp':
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(3)
    destino = (argumentos.gateway, argumentos.puerto)
    paso_local = 0
    escenario_prev = None

    try:
        while True:
            with lock:
                continuo = estado_compartido.get('continuo', False)
                objetivo = estado_compartido.get('estacion_objetivo', 'estacion_tupungato')
                override = estado_compartido.get('override', {}).get(nombre)
                escenario = override or estado_compartido.get('escenario', 'normal')
                if escenario != escenario_prev:
                    paso_local = 0
                    escenario_prev = escenario

            if not continuo and paso_local >= argumentos.lecturas:
                break

            # Offline: esta estación no manda
            if escenario == 'offline' and nombre == objetivo:
                print(f"[----] {nombre:20} (sin datos / offline)", flush=True)
                time.sleep(argumentos.intervalo)
                paso_local += 1
                continue

            total = 18 if escenario in ('helada', 'medio') else max(20, argumentos.lecturas)
            temperatura, humedad = generar_lectura(
                nombre,
                paso_local,
                escenario=escenario,
                rng=rng,
                total_pasos=total,
                estado={
                    'objetivo': objetivo,
                    'deriva': estado_compartido.setdefault('deriva', {}),
                },
            )

            if continuo:
                fecha = datetime.now(ZONA)
            else:
                inicio = estado_compartido['inicio']
                fecha = inicio + timedelta(minutes=argumentos.minutos * paso_local)

            mensaje = {
                'token': token,
                'temperatura': temperatura,
                'humedad': humedad,
                'fecha': fecha.isoformat(),
            }
            resultado = _enviar(argumentos, sock, destino, mensaje)
            aviso = f"  <<< ALERTA #{resultado['alerta']}" if resultado.get('alerta') else ''
            riesgo = resultado.get('riesgo')
            if resultado.get('estado') == 400:
                riesgo = 'rechazada (fuera de rango)'
            print(
                f"[{fecha:%H:%M}] {nombre:20} {temperatura:5.1f} °C {humedad:4.0f} % "
                f"[{escenario}] -> {riesgo or resultado.get('error')}{aviso}",
                flush=True,
            )
            paso_local += 1
            time.sleep(argumentos.intervalo)
    finally:
        if sock:
            sock.close()


def main():
    parser = argparse.ArgumentParser(description='Simulador de estaciones meteorológicas')
    parser.add_argument(
        '--escenario',
        choices=['tranquila', 'helada', 'normal', 'medio'],
        default='normal',
        help='Escenario inicial (en --continuo el servidor puede cambiarlo)',
    )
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
        help='Minutos de la noche que representa cada lectura (modo una pasada)',
    )
    parser.add_argument(
        '--intervalo',
        type=float,
        default=2,
        help='Segundos reales entre lecturas',
    )
    parser.add_argument(
        '--continuo',
        action='store_true',
        help='Corre sin fin y consulta /api/demo/escenario/ en cada ciclo',
    )
    parser.add_argument(
        '--semilla',
        type=int,
        default=None,
        help='Semilla RNG para lecturas reproducibles',
    )
    argumentos = parser.parse_args()

    archivo = ruta_tokens()
    if not archivo.exists():
        print(f"No encuentro {archivo.name}. Corré antes 'python manage.py crear_demo'.")
        return 1
    tokens = json.loads(archivo.read_text(encoding='utf-8'))

    escenario_inicial = PERFILES_LEGACY.get(argumentos.escenario, argumentos.escenario)
    # Por defecto continuo (consulta el servidor). Una pasada solo si --escenario
    # helada/medio/tranquila sin --continuo.
    continuo = argumentos.continuo
    if not continuo and argumentos.escenario in ('helada', 'tranquila', 'medio'):
        continuo = False
    elif not argumentos.continuo and argumentos.escenario in ('normal',):
        continuo = True  # normal ⇒ continuo para la demo del aula

    ahora = datetime.now(ZONA).replace(second=0, microsecond=0)
    inicio = ahora - timedelta(minutes=argumentos.minutos * (argumentos.lecturas - 1))
    modo = 'continuo' if continuo else 'una pasada'
    print(
        f'Simulador ({modo}, {argumentos.transporte.upper()}, '
        f'escenario inicial={escenario_inicial})',
        flush=True,
    )

    lock = threading.Lock()
    estado_compartido = {
        'escenario': escenario_inicial,
        'estacion_objetivo': argumentos.congelar,
        'continuo': continuo,
        'paso': 0,
        'inicio': inicio,
        'deriva': {},
        'override': {},
    }

    master = random.Random(argumentos.semilla)

    def actualizador():
        while continuo:
            datos = consultar_escenario(argumentos.api)
            with lock:
                estado_compartido['escenario'] = datos.get('escenario', 'normal')
                estado_compartido['estacion_objetivo'] = datos.get(
                    'estacion_objetivo',
                    argumentos.congelar,
                )
            time.sleep(max(1.0, argumentos.intervalo / 2))

    if continuo:
        threading.Thread(target=actualizador, daemon=True).start()

    hilos = []
    for nombre, token in tokens.items():
        if not continuo and escenario_inicial == 'helada':
            estado_compartido['override'][nombre] = (
                'helada' if nombre == argumentos.congelar else 'normal'
            )
        elif not continuo:
            estado_compartido['override'][nombre] = escenario_inicial

        semilla_est = master.randint(0, 10**9) if argumentos.semilla is not None else None
        rng = random.Random(semilla_est)
        hilo = threading.Thread(
            target=ciclo_estacion,
            args=(nombre, token, argumentos, rng, estado_compartido, lock),
            daemon=continuo,
        )
        hilo.start()
        hilos.append(hilo)

    if continuo:
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print('\nSimulador detenido.', flush=True)
    else:
        for hilo in hilos:
            hilo.join()
        print('Fin de la noche simulada.', flush=True)


if __name__ == '__main__':
    sys.exit(main())
