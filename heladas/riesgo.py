"""
Regla de riesgo de helada.

No es un modelo científico: es una regla simple por puntos, pensada para que se
pueda explicar y probar. Usa lo que mide la estación y el pronóstico.

  Temperatura actual <= 0 °C ............ ALTO directo (helada en curso)
  Temperatura actual <= 2 °C ............ +2   | <= 4 °C ... +1
  Baja de temperatura <= -2 °C/h ........ +2   | <= -1 °C/h ... +1
  Punto de rocío <= 0 °C ................ +1   (aire seco: enfría más rápido)
  Mínima pronosticada (12 h) <= 0 °C .... +2   | <= 2 °C ... +1

  Puntaje >= 4 -> ALTO | >= 2 -> MEDIO | si no, BAJO
"""
import math

BAJO, MEDIO, ALTO = 'BAJO', 'MEDIO', 'ALTO'


def punto_de_rocio(temperatura, humedad):
    """Fórmula de Magnus (aproximación usada en meteorología)."""
    a, b = 17.62, 243.12
    gamma = (a * temperatura) / (b + temperatura) + math.log(humedad / 100)
    return round((b * gamma) / (a - gamma), 1)


def tendencia_por_hora(lecturas):
    """Variación de temperatura en °C por hora entre la primera y la última lectura.
    lecturas: lista de (fecha, temperatura) ordenada. Necesita al menos 3 y 20 minutos."""
    if len(lecturas) < 3:
        return None
    (fecha_ini, temp_ini), (fecha_fin, temp_fin) = lecturas[0], lecturas[-1]
    horas = (fecha_fin - fecha_ini).total_seconds() / 3600
    if horas < 1 / 3:
        return None
    return round((temp_fin - temp_ini) / horas, 2)


def calcular_riesgo(temperatura, rocio, tendencia=None, minima_pronostico=None):
    puntaje = 0
    motivos = []

    if temperatura <= 0:
        return {'nivel': ALTO, 'puntaje': 6, 'motivos': [f'Helada en curso: {temperatura} °C']}

    if temperatura <= 2:
        puntaje += 2
        motivos.append(f'Temperatura muy baja ({temperatura} °C)')
    elif temperatura <= 4:
        puntaje += 1
        motivos.append(f'Temperatura baja ({temperatura} °C)')

    if tendencia is not None:
        if tendencia <= -2:
            puntaje += 2
            motivos.append(f'Baja rápido ({tendencia} °C/h)')
        elif tendencia <= -1:
            puntaje += 1
            motivos.append(f'Viene bajando ({tendencia} °C/h)')

    if rocio <= 0:
        puntaje += 1
        motivos.append(f'Punto de rocío bajo ({rocio} °C)')

    if minima_pronostico is not None:
        if minima_pronostico <= 0:
            puntaje += 2
            motivos.append(f'El pronóstico da mínima de {minima_pronostico} °C')
        elif minima_pronostico <= 2:
            puntaje += 1
            motivos.append(f'El pronóstico da mínima de {minima_pronostico} °C')

    if puntaje >= 4:
        nivel = ALTO
    elif puntaje >= 2:
        nivel = MEDIO
    else:
        nivel = BAJO
    return {'nivel': nivel, 'puntaje': puntaje, 'motivos': motivos}
