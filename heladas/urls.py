from django.urls import path

from heladas import views

urlpatterns = [
    path('lecturas/', views.recibir_lectura, name='recibir_lectura'),          # POST (estaciones)
    path('lecturas/ultimas/', views.lista_lecturas, name='lista_lecturas'),    # GET
    path('fincas/', views.lista_fincas, name='lista_fincas'),
    path('fincas/<int:id>/riesgo/', views.riesgo_finca, name='riesgo_finca'),
    path('fincas/<int:id>/pronostico/', views.pronostico_finca, name='pronostico_finca'),
    path('alertas/', views.lista_alertas, name='lista_alertas'),
    path('alertas/<int:id>/', views.atender_alerta, name='atender_alerta'),
    path('panel/', views.datos_panel, name='datos_panel'),
    path('demo/escenario/', views.leer_escenario_demo, name='leer_escenario_demo'),
    path('demo/simular/', views.cambiar_escenario_demo, name='cambiar_escenario_demo'),
]
