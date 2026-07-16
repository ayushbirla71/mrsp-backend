"""Models for Code Map application"""
import uuid
from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()


class CodebookUpload(models.Model):
    """Stores uploaded Excel files and their generated codebooks"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    codebook_id = models.CharField(max_length=255, unique=True, db_index=True, help_text="Unique identifier for this codebook")

    # File upload
    uploaded_file = models.FileField(upload_to='codebooks/')
    original_filename = models.CharField(max_length=255)
    response_column = models.CharField(max_length=255, help_text="Name of the response column in Excel")

    # Generated codebook - stores the entire JSON array output from sj1.py
    codebook_json = models.JSONField(default=list, help_text="Complete codebook JSON array (like sj1.json output)")

    # Metadata
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='codebooks')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Processing status
    status = models.CharField(
        max_length=50,
        choices=[
            ('pending', 'Pending'),
            ('processing', 'Processing'),
            ('completed', 'Completed'),
            ('failed', 'Failed'),
        ],
        default='pending'
    )
    error_message = models.TextField(blank=True, null=True)

    class Meta:
        db_table = 'codebook_upload'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.codebook_id} - {self.original_filename}"


class MappedResponses(models.Model):
    """Stores mapped responses from stage 2 (sj2.py) - links to CodebookUpload via codebook_id"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Link to the codebook
    codebook = models.ForeignKey(
        CodebookUpload,
        on_delete=models.CASCADE,
        related_name='mapped_responses',
        to_field='codebook_id',
        db_column='codebook_id'
    )

    # Mapped responses output - stores the entire JSON array output from sj2.py
    mapped_json = models.JSONField(default=list, help_text="Complete mapped responses JSON array")

    # Metadata
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mapped_responses')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Processing status
    status = models.CharField(
        max_length=50,
        choices=[
            ('pending', 'Pending'),
            ('processing', 'Processing'),
            ('completed', 'Completed'),
            ('failed', 'Failed'),
        ],
        default='pending'
    )
    error_message = models.TextField(blank=True, null=True)

    class Meta:
        db_table = 'mapped_responses'
        ordering = ['-created_at']

    def __str__(self):
        return f"Mapping for {self.codebook.codebook_id}"


class CodeMapReport(models.Model):
    """Stores generated reports from stage 3 (sj3.py) - auto-updates when mapping/codebook changes"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Link to the codebook (one report per codebook)
    codebook = models.OneToOneField(
        CodebookUpload,
        on_delete=models.CASCADE,
        related_name='report',
        to_field='codebook_id',
        db_column='codebook_id'
    )

    # =========================================================
    # SUMMARY METRICS
    # =========================================================
    total_responses = models.IntegerField(default=0)
    total_categories = models.IntegerField(default=0)
    total_net_categories = models.IntegerField(default=0)
    total_sub_categories = models.IntegerField(default=0)
    avg_codes_per_response = models.FloatField(default=0.0)
    avg_confidence = models.FloatField(default=0.0)

    # =========================================================
    # REPORT JSON DATA (for charts/graphs)
    # =========================================================

    # Category usage report - count & percentage per category
    category_usage = models.JSONField(
        default=list,
        help_text="[{numericCode, category, parentCategory, count, percent, isNetCategory}]"
    )

    # Code position analysis - which codes appear in which positions
    code_position_report = models.JSONField(
        default=list,
        help_text="[{numericCode, category, total, Code1, Code2, ...}]"
    )

    # Control codes summary (997, 998, etc.)
    control_summary = models.JSONField(
        default=list,
        help_text="[{numericCode, count, percent}]"
    )

    # Parent category aggregation (for pie charts)
    parent_category_summary = models.JSONField(
        default=list,
        help_text="[{parentCategory, totalCount, percent, childCategories: [...]}]"
    )

    # Confidence distribution (for histograms)
    confidence_distribution = models.JSONField(
        default=list,
        help_text="[{range, count, percent}] - e.g. 0.0-0.1, 0.1-0.2, etc."
    )

    # Sentiment analysis (if categories have sentiment)
    sentiment_summary = models.JSONField(
        default=dict,
        help_text="{positive: {count, percent}, negative: {count, percent}, neutral: {count, percent}}"
    )

    # Top categories (for quick dashboard view)
    top_categories = models.JSONField(
        default=list,
        help_text="Top 10 most used categories"
    )

    # Response length analysis
    response_length_stats = models.JSONField(
        default=dict,
        help_text="{avgLength, minLength, maxLength, distribution: [...]}"
    )

    # =========================================================
    # CHART-READY DATA
    # =========================================================

    # Pre-formatted data for various chart types
    chart_data = models.JSONField(
        default=dict,
        help_text="Pre-formatted data for pie, bar, line charts"
    )

    # Metadata
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reports')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Version tracking for cache invalidation
    report_version = models.IntegerField(default=1)
    codebook_version_hash = models.CharField(max_length=64, blank=True, null=True)
    mapping_version_hash = models.CharField(max_length=64, blank=True, null=True)

    # Processing status
    status = models.CharField(
        max_length=50,
        choices=[
            ('pending', 'Pending'),
            ('processing', 'Processing'),
            ('completed', 'Completed'),
            ('failed', 'Failed'),
        ],
        default='pending'
    )
    error_message = models.TextField(blank=True, null=True)

    class Meta:
        db_table = 'code_map_report'
        ordering = ['-updated_at']

    def __str__(self):
        return f"Report for {self.codebook.codebook_id}"
