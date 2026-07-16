from django.urls import path
from . import views

urlpatterns = [
    path('', views.BadOpenEndsListCreateView.as_view(), name='bad_open_ends_list_create'),
    path('with-rephrase/', views.BadOpenEndsWithRephraseView.as_view(), name='bad_open_ends_with_rephrase'),
    path('with-media-rephrase/', views.BadOpenEndsWithMediaRephraseView.as_view(), name='bad_open_ends_with_media_rephrase'),
    path('<uuid:pk>/', views.BadOpenEndsDetailView.as_view(), name='bad_open_ends_detail'),
    path('<uuid:pk>/reprocess/', views.ReprocessBadOpenEndsView.as_view(), name='reprocess_bad_open_ends'),
    path('<uuid:pk>/excel-data/', views.ExcelDataView.as_view(), name='get_excel_data'),
    path('<uuid:pk>/excel-data/update/', views.UpdateExcelDataView.as_view(), name='update_excel_data'),
    path('<uuid:pk>/export-excel/', views.ExportExcelFileView.as_view(), name='export_excel_file'),
]