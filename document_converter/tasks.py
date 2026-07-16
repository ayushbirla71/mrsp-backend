from celery import shared_task
from django.core.files.storage import default_storage
import os
import tempfile
from .models import DocumentConversion
from .document_processor import process_document

@shared_task
def process_document_async(conversion_id):
    """
    Async task to process document conversion
    """
    try:
        conversion = DocumentConversion.objects.get(id=conversion_id)
        conversion.status = 'processing'
        conversion.save()
        
        # Get the file path
        file_path = conversion.uploaded_file.path
        
        # Process the document
        xml_content = process_document(file_path, conversion.file_type)
        
        # Update the conversion record
        conversion.xml_content = xml_content
        conversion.status = 'completed'
        conversion.save()
        
        return f"Document {conversion.original_filename} processed successfully"
        
    except DocumentConversion.DoesNotExist:
        return f"Conversion with ID {conversion_id} not found"
    except Exception as e:
        try:
            conversion = DocumentConversion.objects.get(id=conversion_id)
            conversion.status = 'failed'
            conversion.error_message = str(e)
            conversion.save()
        except:
            pass
        return f"Error processing document: {str(e)}"
