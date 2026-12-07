from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView
from rest_framework.authtoken.views import obtain_auth_token

from central.salud import salud
from heladas import views

urlpatterns = [
    path('salud/', salud, name='salud'),
    path('', RedirectView.as_view(url='/panel/')),
    path('admin/', admin.site.urls),
    path('login/', auth_views.LoginView.as_view(template_name='heladas/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('panel/', views.panel, name='panel'),
    path('api/token/', obtain_auth_token, name='token'),
    path('api/', include('heladas.urls')),
]
