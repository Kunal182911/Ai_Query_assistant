from django.urls import path
from . import views

urlpatterns = [
    path('chart/', views.create_chart, name='create-chart'),
    path('forecast/', views.create_forecast, name='create-forecast'),
    path('pdf/', views.create_pdf, name='create-pdf'),
]