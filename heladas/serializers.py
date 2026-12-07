from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .models import Alerta, Estacion, Finca, Lectura


class LecturaSerializer(serializers.ModelSerializer):
    estacion = serializers.StringRelatedField(read_only=True)
    fecha = serializers.DateTimeField(required=False)

    class Meta:
        model = Lectura
        fields = ['id', 'estacion', 'temperatura', 'humedad', 'punto_rocio', 'fecha']
        read_only_fields = ['id', 'punto_rocio']

    def validate_temperatura(self, valor):
        if valor < -40 or valor > 60:
            raise serializers.ValidationError('Temperatura fuera de rango (-40 a 60 °C).')
        return valor

    def validate_humedad(self, valor):
        if valor <= 0 or valor > 100:
            raise serializers.ValidationError('La humedad tiene que estar entre 0 y 100 %.')
        return valor

    def validate_fecha(self, valor):
        # La estación manda la hora de la medición; en modo demo la noche va "acelerada"
        if valor > timezone.now() + timedelta(hours=24):
            raise serializers.ValidationError('La fecha no puede estar más de 24 h en el futuro.')
        return valor


class EstacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Estacion
        fields = ['id', 'nombre', 'finca', 'activa']


class FincaSerializer(serializers.ModelSerializer):
    productor = serializers.StringRelatedField()
    estaciones = EstacionSerializer(many=True, read_only=True)

    class Meta:
        model = Finca
        fields = ['id', 'nombre', 'departamento', 'cultivo', 'latitud', 'longitud', 'productor', 'estaciones']


class AlertaSerializer(serializers.ModelSerializer):
    finca_nombre = serializers.CharField(source='finca.nombre', read_only=True)

    class Meta:
        model = Alerta
        fields = ['id', 'finca', 'finca_nombre', 'nivel', 'puntaje', 'motivo', 'temperatura', 'fecha', 'atendida']
        read_only_fields = ['id', 'finca', 'finca_nombre', 'nivel', 'puntaje', 'motivo', 'temperatura', 'fecha']
