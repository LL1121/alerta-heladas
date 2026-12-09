"""Lógica del modo demo: cambio de escenario vivo y acciones de simulación."""
from django.utils import timezone

from .models import Alerta, DemoEstado, Lectura, Pronostico
from .notificaciones import notificar
from .permisos import demo_habilitado, fincas_visibles

ESCENARIOS_VALIDOS = {clave for clave, _ in DemoEstado.ESCENARIOS}


def serializar_estado(estado=None):
    estado = estado or DemoEstado.actual()
    return {
        'habilitado': demo_habilitado(),
        'escenario': estado.escenario,
        'estacion_objetivo': estado.estacion_objetivo,
        'forzar_fallo_pronostico': estado.forzar_fallo_pronostico,
        'mensaje': estado.mensaje,
        'actualizado': estado.actualizado,
    }


def aplicar_escenario(escenario, estacion_objetivo='estacion_tupungato', usuario=None):
    """Cambia el escenario vivo. El simulador lo lee y adapta las lecturas."""
    if escenario not in ESCENARIOS_VALIDOS:
        raise ValueError(f'Escenario desconocido: {escenario}')

    estado = DemoEstado.actual()
    estado.escenario = escenario
    estado.estacion_objetivo = estacion_objetivo or 'estacion_tupungato'
    estado.forzar_fallo_pronostico = escenario == DemoEstado.PRONOSTICO_CAIDO
    estado.mensaje = _mensaje_para(escenario, estado.estacion_objetivo)
    estado.save()

    if escenario == DemoEstado.PRONOSTICO_CAIDO:
        Pronostico.objects.all().delete()

    if escenario == DemoEstado.NORMAL:
        # Al volver a normal no borramos historial; solo el flag de fallo
        estado.forzar_fallo_pronostico = False
        estado.save(update_fields=['forzar_fallo_pronostico', 'actualizado'])

    return serializar_estado(estado)


def resetear_demo():
    """Vuelve a normal y limpia lecturas/alertas/pronósticos para una demo limpia."""
    Lectura.objects.all().delete()
    Alerta.objects.all().delete()
    Pronostico.objects.all().delete()
    estado = DemoEstado.actual()
    estado.escenario = DemoEstado.NORMAL
    estado.estacion_objetivo = 'estacion_tupungato'
    estado.forzar_fallo_pronostico = False
    estado.mensaje = 'Demo reiniciada: estaciones en comportamiento normal.'
    estado.save()
    return serializar_estado(estado)


def probar_notificacion(usuario):
    """Dispara una notificación de prueba (consola y ntfy si hay tópico)."""
    finca = fincas_visibles(usuario).first()
    if finca is None:
        return {'enviada': False, 'detalle': 'No hay fincas visibles para notificar.'}

    alerta = Alerta(
        finca=finca,
        nivel=Alerta.ALTO,
        puntaje=6,
        motivo='Notificación de prueba del modo demo',
        temperatura=-0.5,
        fecha=timezone.now(),
        atendida=False,
    )
    # No se guarda: es solo un ensayo del canal de aviso
    enviada = notificar(alerta)
    return {
        'enviada': True,
        'ntfy': enviada,
        'detalle': f'Aviso de prueba para {finca.nombre} (consola'
                   + ('; ntfy)' if enviada else '; ntfy apagado)'),
    }


def _mensaje_para(escenario, estacion):
    textos = {
        DemoEstado.NORMAL: 'Estaciones en comportamiento normal.',
        DemoEstado.HELADA: f'Noche fría: {estacion} baja hacia helada (pipeline real).',
        DemoEstado.MEDIO: f'Riesgo medio: {estacion} se mantiene en torno a 3–4 °C.',
        DemoEstado.OFFLINE: f'{estacion} deja de enviar lecturas.',
        DemoEstado.FUERA_DE_RANGO: f'{estacion} manda una lectura inválida.',
        DemoEstado.PRONOSTICO_CAIDO: 'Open-Meteo simulada caída; se usa fallback.',
    }
    return textos.get(escenario, escenario)
