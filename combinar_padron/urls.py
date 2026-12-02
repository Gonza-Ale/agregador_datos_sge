from django.urls import path
from . import views

urlpatterns = [
    path('', views.procesar_archivos, name='cargar_archivos'),
]