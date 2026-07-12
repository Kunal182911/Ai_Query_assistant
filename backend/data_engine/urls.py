from django.urls import path
from . import views

urlpatterns = [
    path('upload/', views.upload_dataset, name='upload-dataset'),
    path('schema/<int:dataset_id>/', views.get_schema, name='get-schema'),
    path('execute-sql/', views.execute_sql, name='execute-sql'),
    path('inspect-db/', views.inspect_database_schema, name='inspect-db'),
    path('table-preview/', views.get_table_preview, name='table-preview'),
]