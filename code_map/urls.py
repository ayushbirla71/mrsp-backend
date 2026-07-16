"""URL Configuration for Code Map APIs"""
from django.urls import path
from .views import (
    # Stage 1: Codebook Generation
    CodebookGenerateAPIView,
    CodebookDetailAPIView,
    CodebookStatusAPIView,
    CodebookListAPIView,
    # Stage 2: Response Mapping
    MappingGenerateAPIView,
    MappingDetailAPIView,
    MappingStatusAPIView,
    # Stage 3: Reports
    ReportGenerateAPIView,
    ReportDetailAPIView,
    ReportSummaryAPIView,
    ReportChartDataAPIView,
    ReportCategoryUsageAPIView,
    ReportParentCategoryAPIView,
    ReportStatusAPIView,
    ReportListAPIView,
    # Update APIs
    CodebookUpdateAPIView,
    CodebookCategoryUpdateAPIView,
    MappingUpdateAPIView,
    SingleMappedResponseUpdateAPIView,
    # Filter APIs
    CodebookFilterAPIView,
    MappingFilterAPIView,
    CodebookCategoryFilterAPIView,
    MappedResponseFilterAPIView,
)

urlpatterns = [
    # =========================================================
    # STAGE 1: Codebook Generation (sj1.py)
    # =========================================================

    # Generate codebook from Excel
    path('generate/', CodebookGenerateAPIView.as_view(), name='codebook_generate'),

    # Get codebook by codebook_id
    path('codebook/<str:codebook_id>/', CodebookDetailAPIView.as_view(), name='codebook_detail'),

    # Get status by upload ID
    path('status/<uuid:upload_id>/', CodebookStatusAPIView.as_view(), name='codebook_status'),

    # List all codebooks
    path('list/', CodebookListAPIView.as_view(), name='codebook_list'),

    # =========================================================
    # STAGE 2: Response Mapping (sj2.py)
    # =========================================================

    # Map responses to codebook
    path('map/', MappingGenerateAPIView.as_view(), name='mapping_generate'),

    # Get mapped responses by codebook_id
    path('mapping/<str:codebook_id>/', MappingDetailAPIView.as_view(), name='mapping_detail'),

    # Get mapping status by ID
    path('mapping-status/<uuid:mapping_id>/', MappingStatusAPIView.as_view(), name='mapping_status'),

    # =========================================================
    # UPDATE APIs
    # =========================================================

    # Update codebook (entire codebook_json or status)
    path('codebook/<str:codebook_id>/update/', CodebookUpdateAPIView.as_view(), name='codebook_update'),

    # Update single category in codebook
    path('codebook/<str:codebook_id>/category/', CodebookCategoryUpdateAPIView.as_view(), name='codebook_category_update'),

    # Update mapping (entire mapped_json or status)
    path('mapping/<str:codebook_id>/update/', MappingUpdateAPIView.as_view(), name='mapping_update'),

    # Update single response in mapping
    path('mapping/<str:codebook_id>/response/', SingleMappedResponseUpdateAPIView.as_view(), name='mapping_response_update'),

    # =========================================================
    # FILTER APIs
    # =========================================================

    # Filter codebooks
    path('codebooks/filter/', CodebookFilterAPIView.as_view(), name='codebook_filter'),

    # Filter mappings
    path('mappings/filter/', MappingFilterAPIView.as_view(), name='mapping_filter'),

    # Filter categories within a codebook
    path('codebook/<str:codebook_id>/categories/filter/', CodebookCategoryFilterAPIView.as_view(), name='codebook_category_filter'),

    # Filter responses within a mapping
    path('mapping/<str:codebook_id>/responses/filter/', MappedResponseFilterAPIView.as_view(), name='mapping_response_filter'),

    # =========================================================
    # STAGE 3: REPORT APIs
    # =========================================================

    # Generate or regenerate report
    path('report/', ReportGenerateAPIView.as_view(), name='report_generate'),

    # Get full report by codebook_id
    path('report/<str:codebook_id>/', ReportDetailAPIView.as_view(), name='report_detail'),

    # Get report summary only
    path('report/<str:codebook_id>/summary/', ReportSummaryAPIView.as_view(), name='report_summary'),

    # Get chart-ready data
    path('report/<str:codebook_id>/charts/', ReportChartDataAPIView.as_view(), name='report_charts'),

    # Get category usage data
    path('report/<str:codebook_id>/category-usage/', ReportCategoryUsageAPIView.as_view(), name='report_category_usage'),

    # Get parent category aggregation
    path('report/<str:codebook_id>/parent-categories/', ReportParentCategoryAPIView.as_view(), name='report_parent_categories'),

    # Get report status by ID
    path('report-status/<uuid:report_id>/', ReportStatusAPIView.as_view(), name='report_status'),

    # List all reports for current user
    path('reports/', ReportListAPIView.as_view(), name='report_list'),
]

