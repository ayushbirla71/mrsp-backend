from celery import shared_task
import time
import logging
from .models import Translation
from .translator import FileTranslator, get_language_name

# Set up logging
logger = logging.getLogger(__name__)


def _translate_file_core(translation_id):
    """
    Core translation logic (shared between async and sync versions)
    """
    start_time = time.time()

    try:
        logger.info(f"Starting translation for ID: {translation_id}")
        print(f"🔄 Starting translation for ID: {translation_id}")

        translation = Translation.objects.get(id=translation_id)

        logger.info(f"Found translation: {translation.original_filename}")
        print(f"📁 Processing file: {translation.original_filename}")

        translation.status = 'processing'
        translation.save()

        # Get file path
        file_path = translation.uploaded_file.path
        logger.info(f"File path: {file_path}")
        print(f"📂 File path: {file_path}")

        # Check if file exists
        import os
        if not os.path.exists(file_path):
            raise Exception(f"File not found: {file_path}")

        # Initialize translator
        logger.info(f"Initializing translator: {translation.source_language} -> {translation.target_language}")
        print(f"🌍 Translating: {translation.source_language} -> {translation.target_language}")

        translator = FileTranslator(
            source_language=translation.source_language,
            target_language=translation.target_language
        )

        # Translate the file
        logger.info("Starting file translation...")
        print("🔄 Translating file content...")
        df_translated, stats = translator.translate_excel_file(file_path)

        logger.info(f"Translation stats: {stats}")
        print(f"📊 Translation completed - {stats['translated_cells']}/{stats['total_cells']} cells")

        # Save translated file back to the same location (overwrite original)
        logger.info("Saving translated file...")
        print("💾 Saving translated file...")
        translator.save_translated_file(df_translated, file_path)

        # Generate translation report
        report = translator.generate_translation_report(
            stats,
            get_language_name(translation.source_language),
            get_language_name(translation.target_language)
        )

        # Update translation record
        translation.total_cells_count = stats['total_cells']
        translation.translated_cells_count = stats['translated_cells']
        translation.error_cells_count = stats['error_cells']
        translation.processing_time = stats['processing_time']
        translation.translation_report = report
        translation.status = 'completed'
        translation.save()

        logger.info(f"Translation completed for {translation.original_filename}")
        print(f"✅ Translation completed for {translation.original_filename}")
        return f"Successfully translated {translation.original_filename}"
        
    except Translation.DoesNotExist:
        error_msg = f"Translation instance with ID {translation_id} not found"
        logger.error(error_msg)
        print(f"❌ {error_msg}")
        return error_msg
    except Exception as e:
        processing_time = time.time() - start_time
        error_msg = f"Translation failed: {str(e)}"
        logger.error(error_msg)
        print(f"❌ {error_msg}")

        try:
            translation = Translation.objects.get(id=translation_id)
            translation.status = 'failed'
            translation.error_log = error_msg
            translation.processing_time = processing_time
            translation.save()
            logger.info(f"Updated translation status to failed for ID: {translation_id}")
        except Exception as save_error:
            logger.error(f"Failed to update translation status: {str(save_error)}")

        return f"Error translating file: {str(e)}"


@shared_task
def translate_file_async(translation_id):
    """
    Async task wrapper for file translation
    """
    return _translate_file_core(translation_id)


def translate_file_sync(translation_id):
    """
    Synchronous version of file translation (fallback when Celery is not available)
    """
    return _translate_file_core(translation_id)
