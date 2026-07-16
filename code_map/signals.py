"""Signals for auto-updating reports when codebook or mapping changes"""
import threading
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import CodebookUpload, MappedResponses, CodeMapReport


def regenerate_report_async(codebook_id: str):
    """Background task to regenerate report"""
    from .services import generate_report
    
    try:
        codebook = CodebookUpload.objects.get(codebook_id=codebook_id)
        mapped = MappedResponses.objects.filter(codebook=codebook).first()
        
        if not mapped or mapped.status != 'completed':
            print(f"⏭️ Skipping report generation - mapping not ready for {codebook_id}")
            return
        
        if not codebook.codebook_json or not mapped.mapped_json:
            print(f"⏭️ Skipping report generation - no data for {codebook_id}")
            return
        
        # Get or create report
        report, created = CodeMapReport.objects.get_or_create(
            codebook=codebook,
            defaults={'created_by': codebook.created_by, 'status': 'pending'}
        )
        
        report.status = 'processing'
        report.save()
        
        # Generate report
        report_data = generate_report(
            codebook_json=codebook.codebook_json,
            mapped_json=mapped.mapped_json,
            codebook_id=codebook_id
        )
        
        # Update report model
        summary = report_data["summary"]
        report.total_responses = summary["total_responses"]
        report.total_categories = summary["total_categories"]
        report.total_net_categories = summary["total_net_categories"]
        report.total_sub_categories = summary["total_sub_categories"]
        report.avg_codes_per_response = summary["avg_codes_per_response"]
        report.avg_confidence = summary["avg_confidence"]
        
        report.category_usage = report_data["category_usage"]
        report.code_position_report = report_data["code_position_report"]
        report.control_summary = report_data["control_summary"]
        report.parent_category_summary = report_data["parent_category_summary"]
        report.confidence_distribution = report_data["confidence_distribution"]
        report.sentiment_summary = report_data["sentiment_summary"]
        report.top_categories = report_data["top_categories"]
        report.response_length_stats = report_data["response_length_stats"]
        report.chart_data = report_data["chart_data"]
        
        report.codebook_version_hash = report_data["codebook_version_hash"]
        report.mapping_version_hash = report_data["mapping_version_hash"]
        report.report_version += 1
        report.status = 'completed'
        report.error_message = None
        report.save()
        
        print(f"✅ Report auto-updated for {codebook_id} (version {report.report_version})")
        
    except Exception as e:
        print(f"❌ Error regenerating report for {codebook_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        try:
            report = CodeMapReport.objects.get(codebook__codebook_id=codebook_id)
            report.status = 'failed'
            report.error_message = str(e)
            report.save()
        except:
            pass


@receiver(post_save, sender=MappedResponses)
def on_mapping_save(sender, instance, **kwargs):
    """Auto-regenerate report when mapping is saved and completed"""
    if instance.status == 'completed' and instance.mapped_json:
        print(f"🔄 Mapping updated for {instance.codebook.codebook_id} - triggering report regeneration")
        thread = threading.Thread(
            target=regenerate_report_async,
            args=(instance.codebook.codebook_id,)
        )
        thread.start()


@receiver(post_save, sender=CodebookUpload)
def on_codebook_save(sender, instance, **kwargs):
    """Auto-regenerate report when codebook is updated"""
    if instance.status == 'completed' and instance.codebook_json:
        # Only regenerate if mapping exists and is completed
        mapped = MappedResponses.objects.filter(
            codebook=instance,
            status='completed'
        ).first()
        
        if mapped and mapped.mapped_json:
            # Check if codebook actually changed (compare hash)
            try:
                report = CodeMapReport.objects.get(codebook=instance)
                import hashlib
                import json
                current_hash = hashlib.md5(
                    json.dumps(instance.codebook_json, sort_keys=True).encode()
                ).hexdigest()
                
                if report.codebook_version_hash != current_hash:
                    print(f"🔄 Codebook changed for {instance.codebook_id} - triggering report regeneration")
                    thread = threading.Thread(
                        target=regenerate_report_async,
                        args=(instance.codebook_id,)
                    )
                    thread.start()
            except CodeMapReport.DoesNotExist:
                # No report yet, will be created when mapping completes
                pass

