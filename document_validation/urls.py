from django.urls import path
from . import views

urlpatterns = [
    path('', views.DocumentValidationListCreateView.as_view(), name='document_validation_list_create'),
    path('<uuid:pk>/', views.DocumentValidationDetailView.as_view(), name='document_validation_detail'),
    path('<uuid:pk>/reprocess/', views.ReprocessValidationView.as_view(), name='reprocess_validation'),
    path('<uuid:pk>/excel-data/', views.ExcelDataView.as_view(), name='get_excel_data'),
    path('<uuid:pk>/excel-data/update/', views.UpdateExcelDataView.as_view(), name='update_excel_data'),
    path('<uuid:pk>/export-excel/', views.ExportExcelFileView.as_view(), name='export_excel_file'),
]
