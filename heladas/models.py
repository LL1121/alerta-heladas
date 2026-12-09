from django.contrib.auth.models import User
from django.db import models


class Productor(models.Model):
    usuario = models.OneToOneField(User, on_delete=models.CASCADE, related_name='productor')
    nombre = models.CharField(max_length=120)
    telefono = models.CharField(max_length=30, blank=True)

    def __str__(self):
        return self.nombre


class Finca(models.Model):
    productor = models.ForeignKey(Productor, on_delete=models.CASCADE, related_name='fincas')
    nombre = models.CharField(max_length=120)
    departamento = models.CharField(max_length=60)
    cultivo = models.CharField(max_length=60, default='Vid')
    latitud = models.FloatField()
    longitud = models.FloatField()

    def __str__(self):
        return self.nombre


class Estacion(models.Model):
    """Estación meteorológica (simulada). Cada una tiene su propio usuario y token."""
    finca = models.ForeignKey(Finca, on_delete=models.CASCADE, related_name='estaciones')
    nombre = models.CharField(max_length=120)
    usuario = models.OneToOneField(User, on_delete=models.CASCADE, related_name='estacion')
    activa = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


class Lectura(models.Model):
    estacion = models.ForeignKey(Estacion, on_delete=models.CASCADE, related_name='lecturas')
    temperatura = models.FloatField()       # °C
    humedad = models.FloatField()           # % de humedad relativa
    punto_rocio = models.FloatField()       # °C, lo calcula el servidor
    fecha = models.DateTimeField()          # hora de la medición (la manda la estación)
    recibida = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['fecha']

    def __str__(self):
        return f'{self.estacion} {self.temperatura}°C'


class Pronostico(models.Model):
    """Última consulta a Open-Meteo para una finca (sirve de caché y de respaldo sin internet)."""
    finca = models.OneToOneField(Finca, on_delete=models.CASCADE, related_name='pronostico')
    consultado = models.DateTimeField()
    horas = models.JSONField()              # [["2026-12-07T00:00", 20.1], ...]
    fuente = models.CharField(max_length=20, default='open-meteo')


class Alerta(models.Model):
    MEDIO = 'MEDIO'
    ALTO = 'ALTO'
    NIVELES = [(MEDIO, 'Riesgo medio'), (ALTO, 'Riesgo alto')]

    finca = models.ForeignKey(Finca, on_delete=models.CASCADE, related_name='alertas')
    nivel = models.CharField(max_length=5, choices=NIVELES)
    puntaje = models.PositiveSmallIntegerField()
    motivo = models.TextField()
    temperatura = models.FloatField()
    fecha = models.DateTimeField()
    atendida = models.BooleanField(default=False)

    class Meta:
        ordering = ['-fecha']

    def __str__(self):
        return f'{self.finca} {self.nivel}'


class DemoEstado(models.Model):
    """Singleton: escenario vivo que el simulador consulta en cada ciclo."""

    NORMAL = 'normal'
    HELADA = 'helada'
    MEDIO = 'medio'
    OFFLINE = 'offline'
    FUERA_DE_RANGO = 'fuera_de_rango'
    PRONOSTICO_CAIDO = 'pronostico_caido'
    ESCENARIOS = [
        (NORMAL, 'Noche normal'),
        (HELADA, 'Noche de helada'),
        (MEDIO, 'Riesgo medio'),
        (OFFLINE, 'Estación sin datos'),
        (FUERA_DE_RANGO, 'Sensor fuera de rango'),
        (PRONOSTICO_CAIDO, 'API de pronóstico caída'),
    ]

    escenario = models.CharField(max_length=32, choices=ESCENARIOS, default=NORMAL)
    estacion_objetivo = models.CharField(
        max_length=64,
        default='estacion_tupungato',
        help_text='Estación afectada por helada/offline/fuera_de_rango',
    )
    forzar_fallo_pronostico = models.BooleanField(default=False)
    actualizado = models.DateTimeField(auto_now=True)
    mensaje = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f'Demo: {self.escenario}'

    @classmethod
    def actual(cls):
        estado, _ = cls.objects.get_or_create(pk=1)
        return estado
