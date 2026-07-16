import pandas as pd
from deep_translator import GoogleTranslator
import time
import os
import logging
from typing import Tuple, Dict, Any

# Set up logging
logger = logging.getLogger(__name__)


class FileTranslator:
    """
    File translation service using Google Translator
    """
    
    def __init__(self, source_language='auto', target_language='en'):
        self.source_language = source_language
        self.target_language = target_language
        self.translator = GoogleTranslator(source=source_language, target=target_language)
        
    def translate_text(self, text: str) -> str:
        """
        Translate a single text string
        """
        if pd.isna(text) or str(text).strip() == '':
            return text
        
        try:
            # Convert to string and limit length to avoid API limits
            text_str = str(text)
            if len(text_str) > 5000:  # Google Translate limit
                text_str = text_str[:5000]
            
            translated = self.translator.translate(text_str)
            return translated if translated else text
            
        except Exception as e:
            return f"Translation Error: {str(e)}"
    
    def translate_excel_file(self, file_path: str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """
        Translate an entire Excel file and return translated DataFrame with statistics
        """
        start_time = time.time()

        try:
            logger.info(f"Reading file: {file_path}")
            print(f"📖 Reading file: {file_path}")

            # Read Excel file
            if file_path.endswith('.csv'):
                df = pd.read_csv(file_path)
            else:
                df = pd.read_excel(file_path, engine='openpyxl')

            if df.empty:
                raise Exception("File is empty")

            logger.info(f"File loaded successfully. Shape: {df.shape}")
            print(f"📊 File loaded: {df.shape[0]} rows, {df.shape[1]} columns")

            # Initialize counters
            total_cells = df.size
            translated_cells = 0
            error_cells = 0

            logger.info(f"Starting translation of {total_cells} cells")
            print(f"🔄 Translating {total_cells} cells...")

            # Create a copy for translation
            df_translated = df.copy()

            # Translate each cell
            cell_count = 0
            for col in df_translated.columns:
                logger.info(f"Processing column: {col}")
                print(f"📝 Processing column: {col}")

                for idx in df_translated.index:
                    cell_count += 1
                    original_value = df_translated.at[idx, col]

                    # Skip if cell is empty or NaN
                    if pd.isna(original_value) or str(original_value).strip() == '':
                        continue

                    # Show progress every 10 cells
                    if cell_count % 10 == 0:
                        print(f"   Progress: {cell_count}/{total_cells} cells processed")

                    # Translate the cell
                    translated_value = self.translate_text(original_value)
                    df_translated.at[idx, col] = translated_value

                    # Count results
                    if "Translation Error:" in str(translated_value):
                        error_cells += 1
                        logger.warning(f"Translation error for cell [{idx}, {col}]: {original_value}")
                    else:
                        translated_cells += 1

                    # Small delay to avoid rate limiting
                    time.sleep(0.1)

            processing_time = time.time() - start_time

            # Generate statistics
            stats = {
                'total_cells': total_cells,
                'translated_cells': translated_cells,
                'error_cells': error_cells,
                'empty_cells': total_cells - translated_cells - error_cells,
                'processing_time': processing_time,
                'success_rate': (translated_cells / total_cells) * 100 if total_cells > 0 else 0
            }

            logger.info(f"Translation completed. Stats: {stats}")
            print(f"✅ Translation completed! Success rate: {stats['success_rate']:.1f}%")

            return df_translated, stats

        except Exception as e:
            processing_time = time.time() - start_time
            error_msg = f"File translation failed: {str(e)}"
            logger.error(error_msg)
            print(f"❌ {error_msg}")
            raise Exception(error_msg)
    
    def save_translated_file(self, df: pd.DataFrame, original_file_path: str, output_file_path: str = None) -> str:
        """
        Save translated DataFrame back to file (overwrites original or saves to new path)
        """
        try:
            if output_file_path is None:
                output_file_path = original_file_path
            
            # Determine file format and save accordingly
            if output_file_path.endswith('.csv'):
                df.to_csv(output_file_path, index=False)
            else:
                # Save as Excel
                with pd.ExcelWriter(output_file_path, engine='openpyxl') as writer:
                    df.to_excel(writer, sheet_name='Translated', index=False)
            
            return output_file_path
            
        except Exception as e:
            raise Exception(f"Failed to save translated file: {str(e)}")
    
    def generate_translation_report(self, stats: Dict[str, Any], source_lang: str, target_lang: str) -> str:
        """
        Generate a detailed translation report
        """
        report = f"""
Translation Report
==================
Source Language: {source_lang}
Target Language: {target_lang}
Processing Time: {stats['processing_time']:.2f} seconds

Statistics:
-----------
Total Cells: {stats['total_cells']}
Translated Cells: {stats['translated_cells']}
Error Cells: {stats['error_cells']}
Empty/Skipped Cells: {stats['empty_cells']}
Success Rate: {stats['success_rate']:.2f}%

Performance:
------------
Cells per second: {stats['translated_cells'] / stats['processing_time']:.2f}
Average time per cell: {stats['processing_time'] / stats['total_cells']:.3f} seconds
"""
        return report


def get_language_name(language_code: str) -> str:
    """
    Get human-readable language name from code
    """
    language_map = {
        'auto': 'Auto Detect',
        'en': 'English',
        'es': 'Spanish',
        'fr': 'French',
        'de': 'German',
        'it': 'Italian',
        'pt': 'Portuguese',
        'ru': 'Russian',
        'ja': 'Japanese',
        'ko': 'Korean',
        'zh': 'Chinese',
        'ar': 'Arabic',
        'hi': 'Hindi',
        'bn': 'Bengali',
        'ur': 'Urdu',
        'ta': 'Tamil',
        'te': 'Telugu',
        'ml': 'Malayalam',
        'kn': 'Kannada',
        'gu': 'Gujarati',
        'pa': 'Punjabi',
        'mr': 'Marathi',
        'or': 'Odia',
        'as': 'Assamese',
    }
    return language_map.get(language_code, language_code)
