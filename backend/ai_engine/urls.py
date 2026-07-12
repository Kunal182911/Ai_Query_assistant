from django.urls import path
from . import views

urlpatterns = [
    path('nl-to-sql/', views.nl_to_sql, name='nl-to-sql'),
    path('ask/', views.ask_question, name='ask-question'),
    path('insights/', views.get_insights, name='get-insights'),
]