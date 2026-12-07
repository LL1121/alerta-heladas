"""Lógica que se ejecuta cada vez que llega una lectura."""
from datetime import timedelta

from .models import Alerta, Lectura
from .notificaciones import notificar
from .pronostico import obtener_minima
from .riesgo import ALTO, BAJO, MEDIO, calcular_riesgo, tendencia_por_hora

ORDEN = {BAJO: 0, MEDIO: 1, ALTO: 2}
HORAS_SIN_REPETIR = 6


def riesgo_de_estacion(estacion, hasta=None):
    """Calcula el riesgo con la última lectura de la estación, su tendencia de la última hora y el pronóstico."""
    lecturas = estacion.lecturas.all()
    if hasta:
        lecturas = lecturas.filter(fecha__lte=hasta)
    ultima = lecturas.last()
    if ultima is None:
        return None
    ultima_hora = lecturas.filter(fecha__gte=ultima.fecha - timedelta(hours=1))
    tendencia = tendencia_por_hora([
        (lectura.fecha, lectura.temperatura) for lectura in ultima_hora
    ])
    pronostico = obtener_minima(estacion.finca, ultima.fecha)
    resultado = calcular_riesgo(
        ultima.temperatura,
        ultima.punto_rocio,
        tendencia,
        pronostico['minima'],
    )
    resultado.update({
        'temperatura': ultima.temperatura,
        'humedad': ultima.humedad,
        'punto_rocio': ultima.punto_rocio,
        'tendencia': tendencia,
        'minima_pronostico': pronostico['minima'],
        'fuente_pronostico': pronostico['fuente'],
        'fecha': ultima.fecha,
    })
    return resultado


def evaluar_lectura(lectura: Lectura):
    """Si el riesgo es MEDIO o ALTO y no hay una alerta igual o peor sin atender en las últimas 6 horas, crea una.
    Así no se le llena el celular al productor: una alerta por nivel y por noche hasta que la marque atendida."""
    riesgo = riesgo_de_estacion(lectura.estacion, hasta=lectura.fecha)
    if riesgo['nivel'] == BAJO:
        return riesgo, None

    finca = lectura.estacion.finca
    recientes = finca.alertas.filter(atendida=False, fecha__gte=lectura.fecha - timedelta(hours=HORAS_SIN_REPETIR))
    if any(ORDEN[a.nivel] >= ORDEN[riesgo['nivel']] for a in recientes):
        return riesgo, None

    alerta = Alerta.objects.create(
        finca=finca,
        nivel=riesgo['nivel'],
        puntaje=riesgo['puntaje'],
        motivo='; '.join(riesgo['motivos']),
        temperatura=lectura.temperatura,
        fecha=lectura.fecha,
    )
    notificar(alerta)
    return riesgo, alerta
