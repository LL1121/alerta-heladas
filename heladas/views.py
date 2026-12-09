from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .demo import (
    aplicar_escenario,
    probar_notificacion,
    resetear_demo,
    serializar_estado,
)
from .models import Alerta, Lectura
from .permisos import (
    EsEstacion,
    EsProductorOAdmin,
    PuedeSimularDemo,
    demo_habilitado,
    fincas_visibles,
    puede_controlar_demo,
)
from .pronostico import obtener_minima
from .riesgo import punto_de_rocio
from .serializers import AlertaSerializer, FincaSerializer, LecturaSerializer
from .servicios import evaluar_lectura, riesgo_de_estacion


# ---------------- Estaciones: envío de lecturas ----------------
@api_view(['POST'])
@permission_classes([IsAuthenticated, EsEstacion])
def recibir_lectura(request):
    serializer = LecturaSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    datos = serializer.validated_data
    lectura = serializer.save(
        estacion=request.user.estacion,  # la estación sale del token, no del JSON
        punto_rocio=punto_de_rocio(datos['temperatura'], datos['humedad']),
        fecha=datos.get('fecha') or timezone.now(),
    )
    riesgo, alerta = evaluar_lectura(lectura)
    return Response({
        'lectura': LecturaSerializer(lectura).data,
        'riesgo': riesgo['nivel'],
        'alerta': alerta.id if alerta else None,
    }, status=status.HTTP_201_CREATED)


# ---------------- Productores: consultas ----------------
@api_view(['GET'])
@permission_classes([IsAuthenticated, EsProductorOAdmin])
def lista_fincas(request):
    return Response(FincaSerializer(fincas_visibles(request.user), many=True).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated, EsProductorOAdmin])
def riesgo_finca(request, id):
    finca = get_object_or_404(fincas_visibles(request.user), id=id)
    estaciones = []
    for estacion in finca.estaciones.all():
        estaciones.append({'estacion': estacion.nombre, 'riesgo': riesgo_de_estacion(estacion)})
    return Response({'finca': finca.nombre, 'estaciones': estaciones})


@api_view(['GET'])
@permission_classes([IsAuthenticated, EsProductorOAdmin])
def pronostico_finca(request, id):
    finca = get_object_or_404(fincas_visibles(request.user), id=id)
    return Response({'finca': finca.nombre, **obtener_minima(finca)})


@api_view(['GET'])
@permission_classes([IsAuthenticated, EsProductorOAdmin])
def lista_lecturas(request):
    lecturas = Lectura.objects.filter(estacion__finca__in=fincas_visibles(request.user))
    finca = request.query_params.get('finca')
    if finca:
        lecturas = lecturas.filter(estacion__finca_id=finca)
    limite = int(request.query_params.get('limite', 50))
    # list() evita AssertionError: Cannot reverse a query once a slice has been taken
    ultimas = list(lecturas.order_by('-fecha')[:limite])
    return Response(LecturaSerializer(reversed(ultimas), many=True).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated, EsProductorOAdmin])
def lista_alertas(request):
    alertas = Alerta.objects.filter(finca__in=fincas_visibles(request.user))
    if request.query_params.get('pendientes') == '1':
        alertas = alertas.filter(atendida=False)
    desde_id = request.query_params.get('desde_id')
    if desde_id:
        alertas = alertas.filter(id__gt=desde_id)
    return Response(AlertaSerializer(alertas[:50], many=True).data)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated, EsProductorOAdmin])
def atender_alerta(request, id):
    alerta = get_object_or_404(Alerta, id=id, finca__in=fincas_visibles(request.user))
    serializer = AlertaSerializer(alerta, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated, EsProductorOAdmin])
def datos_panel(request):
    """Todo lo que necesita el panel web en un solo pedido."""
    fincas = []
    for finca in fincas_visibles(request.user):
        estacion = finca.estaciones.first()
        lecturas = list(Lectura.objects.filter(estacion__finca=finca).order_by('-fecha')[:40])[::-1]
        fincas.append({
            'id': finca.id,
            'nombre': finca.nombre,
            'departamento': finca.departamento,
            'riesgo': riesgo_de_estacion(estacion) if estacion else None,
            'serie': [
                {
                    'fecha': lectura.fecha,
                    'temperatura': lectura.temperatura,
                    'punto_rocio': lectura.punto_rocio,
                }
                for lectura in lecturas
            ],
        })
    alertas = Alerta.objects.filter(
        finca__in=fincas_visibles(request.user),
        atendida=False,
    )[:10]
    demo = serializar_estado() if demo_habilitado() else {'habilitado': False}
    demo['puede_controlar'] = puede_controlar_demo(request.user)
    demo['es_admin'] = request.user.is_staff
    return Response({
        'fincas': fincas,
        'alertas': AlertaSerializer(alertas, many=True).data,
        'demo': demo,
    })


# ---------------- Modo demo / simulación ----------------
@api_view(['GET'])
@permission_classes([AllowAny])
def leer_escenario_demo(request):
    """El simulador consulta esto en cada ciclo. Solo responde si DEMO_MODO=1."""
    if not demo_habilitado():
        return Response({'detail': 'Demo deshabilitada'}, status=status.HTTP_403_FORBIDDEN)
    return Response(serializar_estado())


@api_view(['POST'])
@permission_classes([IsAuthenticated, PuedeSimularDemo])
def cambiar_escenario_demo(request):
    """Botones del panel: cambian el escenario vivo (el simulador reacciona solo)."""
    accion = request.data.get('accion') or request.data.get('escenario')
    if accion == 'reset':
        return Response(resetear_demo())
    if accion == 'notificacion':
        resultado = probar_notificacion(request.user)
        estado = serializar_estado()
        estado['notificacion'] = resultado
        return Response(estado)

    estacion = request.data.get('estacion_objetivo', 'estacion_tupungato')
    try:
        return Response(aplicar_escenario(accion, estacion_objetivo=estacion))
    except ValueError as error:
        return Response({'detail': str(error)}, status=status.HTTP_400_BAD_REQUEST)


# ---------------- Panel web ----------------
@login_required
@ensure_csrf_cookie
def panel(request):
    """Asegura la cookie csrftoken para que el JS pueda POSTear a /api/demo/simular/."""
    return render(request, 'heladas/panel.html', {
        'demo_modo': demo_habilitado(),
        'puede_simular': puede_controlar_demo(request.user),
    })
