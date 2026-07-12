from django.urls import path
from . import views
from . import views_pipeline

urlpatterns = [
    path('health/', views.health_check, name='health-check'),
    path('datasets/', views.dataset_list, name='dataset-list'),
    path('datasets/<int:pk>/', views.dataset_detail, name='dataset-detail'),
    path('queries/', views.query_log_list, name='query-log-list'),
    path('reports/', views.report_list, name='report-list'),
    path('upload-dataset/', views_pipeline.upload_dataset, name='upload-dataset'),
    path('dataset-info/', views_pipeline.dataset_info, name='dataset-info'),
    path('ask/', views_pipeline.ask, name='ask'),
    path('report/<int:query_log_id>/', views_pipeline.generate_report, name='generate-report'),
]
