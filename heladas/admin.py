from django.contrib import admin

from .models import Alerta, DemoEstado, Estacion, Finca, Lectura, Productor, Pronostico

admin.site.register([Productor, Finca, Estacion, Lectura, Pronostico, Alerta, DemoEstado])
