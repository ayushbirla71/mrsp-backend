
import pandas as pd
import numpy as np
from openai import OpenAI
import re
import json
from typing import Dict, List, Any, Tuple
import os
import logging
from django.conf import settings

# Configure logging
logger = logging.getLogger(__name__)

# Configuration
OPENAI_MODEL = "gpt-4o-mini"

# Defer OpenAI client initialization until needed
client = None

def get_openai_client():
    global client
    if client is None:
        try:
            api_key = getattr(settings, 'OPENAI_API_KEY', None)
            if not api_key:
                logger.error("❌ OPENAI_API_KEY not found in Django settings!")
                raise ValueError("OPENAI_API_KEY is not configured in settings.py")

            logger.info(f"🔑 Initializing OpenAI client with API key: {api_key[:20]}...")
            client = OpenAI(api_key=api_key)

            # Test the connection
            logger.info("🧪 Testing OpenAI API connection...")
            test_response = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role": "user", "content": "test"}],
                max_tokens=5,
                timeout=10
            )
            logger.info("✅ OpenAI API connection successful!")

        except Exception as e:
            logger.error(f"❌ OpenAI client initialization error: {e}")
            print(f"❌ OpenAI client initialization error: {e}")
            raise e
    return client

class SurveyValidator:
    def __init__(self, excel_path: str):
        self.excel_path = excel_path
        self.data_map = None
        self.responses = None
        self.validation_rules = {}
        
    def _detect_sheet_type(self, df: pd.DataFrame) -> str:
        """
        Detect if a sheet contains validation rules or survey responses
        Returns: 'rules' or 'responses'
        """
        # Check first column for validation rule patterns
        if len(df) > 0 and len(df.columns) > 0:
            first_col_values = df.iloc[:20, 0].astype(str).tolist()

            # Look for validation rule indicators
            has_values_pattern = any('Values:' in str(v) for v in first_col_values)
            has_question_pattern = any(':' in str(v) and len(str(v)) > 5 and not str(v).startswith('[') for v in first_col_values)

            # If it has few columns and question patterns, it's likely rules
            if (has_values_pattern or has_question_pattern) and len(df.columns) <= 5:
                return 'rules'

            # If it has many columns with data-like names (record, uuid, etc.), it's responses
            if len(df.columns) > 10:
                return 'responses'

        # Default: assume more columns = responses, fewer = rules
        return 'responses' if len(df.columns) > 5 else 'rules'

    def load_data(self):
        """Load data from Excel sheets with auto-detection"""
        try:
            logger.info(f"📂 Loading data from: {self.excel_path}")

            # Load both sheets
            xl_file = pd.ExcelFile(self.excel_path, engine='openpyxl')
            logger.info(f"📋 Available sheets: {xl_file.sheet_names}")

            # Try to load A1 and Datamap sheets
            sheet_a1 = None
            sheet_datamap = None

            if 'A1' in xl_file.sheet_names:
                sheet_a1 = pd.read_excel(self.excel_path, sheet_name='A1', engine='openpyxl')
                logger.info(f"  - A1 sheet: {sheet_a1.shape[0]} rows, {sheet_a1.shape[1]} columns")

            if 'Datamap' in xl_file.sheet_names:
                sheet_datamap = pd.read_excel(self.excel_path, sheet_name='Datamap', engine='openpyxl')
                logger.info(f"  - Datamap sheet: {sheet_datamap.shape[0]} rows, {sheet_datamap.shape[1]} columns")

            # Auto-detect which sheet contains what
            if sheet_a1 is not None and sheet_datamap is not None:
                a1_type = self._detect_sheet_type(sheet_a1)
                datamap_type = self._detect_sheet_type(sheet_datamap)

                logger.info(f"🔍 Auto-detection: A1 = {a1_type}, Datamap = {datamap_type}")

                if a1_type == 'rules':
                    self.data_map = sheet_a1
                    self.responses = sheet_datamap
                    logger.info(f"✅ Using A1 as validation rules, Datamap as responses")
                else:
                    self.data_map = sheet_datamap
                    self.responses = sheet_a1
                    logger.info(f"✅ Using Datamap as validation rules, A1 as responses")
            elif sheet_a1 is not None:
                # Only A1 exists - assume it's responses
                self.responses = sheet_a1
                self.data_map = pd.DataFrame()
                logger.warning(f"⚠️ Only A1 sheet found - no validation rules available")
            elif sheet_datamap is not None:
                # Only Datamap exists - assume it's responses
                self.responses = sheet_datamap
                self.data_map = pd.DataFrame()
                logger.warning(f"⚠️ Only Datamap sheet found - no validation rules available")
            else:
                raise ValueError("No A1 or Datamap sheets found in Excel file")

            logger.info(f"✅ Data loaded successfully")
            logger.info(f"📊 Validation rules shape: {self.data_map.shape}")
            logger.info(f"📊 Survey responses shape: {self.responses.shape}")
            print(f"✅ Data loaded successfully")
            print(f"Validation rules: {self.data_map.shape[0]} rows, {self.data_map.shape[1]} columns")
            print(f"Survey responses: {self.responses.shape[0]} rows, {self.responses.shape[1]} columns")

        except Exception as e:
            logger.error(f"❌ Error loading data: {e}")
            print(f"❌ Error loading data: {e}")
            raise
    
    def parse_data_map(self):
        """Parse data_map sheet to extract validation rules"""
        rules = {}
        current_question = None
        current_values = None
        current_question_prefix = None
        
        for idx, row in self.data_map.iterrows():
            # Convert row to string and clean
            row_text = ' '.join([str(cell) for cell in row if pd.notna(cell)]).strip()
            
            if not row_text:
                continue
                
            # Check for main question codes like C2: or S3:
            main_question_match = re.search(r'^([A-Z]\d+):', row_text)
            if main_question_match:
                current_question_prefix = main_question_match.group(1)
                current_question = current_question_prefix
                continue
            
            # Check for standalone question codes like [S1]
            standalone_question_match = re.search(r'^\[([A-Z]\d+)\]', row_text)
            if standalone_question_match:
                current_question = standalone_question_match.group(1)
                current_question_prefix = current_question
                continue
                
            # Check for Values: pattern
            values_match = re.search(r'Values:\s*(\d+)-(\d+)', row_text)
            if values_match:
                min_val, max_val = int(values_match.group(1)), int(values_match.group(2))
                current_values = list(range(min_val, max_val + 1))
                
                # Apply to current question if it exists
                if current_question:
                    rules[current_question] = {
                        'type': 'range' if max_val - min_val > 2 else 'set',
                        'valid_values': current_values,
                        'min': min_val,
                        'max': max_val
                    }
                continue
            
            # Check for sub-questions like [C2r1], [C2r2], etc.
            sub_question_match = re.search(r'\[([A-Z]\d+r\d+)\]', row_text)
            if sub_question_match:
                sub_code = sub_question_match.group(1)
                
                # Extract prefix (e.g., C2 from C2r1)
                sub_prefix = re.match(r'^([A-Z]\d+)', sub_code).group(1)
                
                # Use current_values if available, or inherit from parent question
                values_to_use = current_values
                if not values_to_use and sub_prefix in rules:
                    values_to_use = rules[sub_prefix]['valid_values']
                elif not values_to_use and current_question_prefix == sub_prefix:
                    # If we're still in the same question group, wait for values
                    continue
                    
                if values_to_use:
                    rules[sub_code] = {
                        'type': 'range' if len(values_to_use) > 3 else 'set',
                        'valid_values': values_to_use,
                        'min': min(values_to_use),
                        'max': max(values_to_use)
                    }
        
        # Post-process: ensure all sub-questions inherit parent values
        for code, rule in list(rules.items()):
            if 'r' in code:  # This is a sub-question like C2r1
                prefix = re.match(r'^([A-Z]\d+)', code).group(1)
                if prefix in rules and prefix != code:
                    # Inherit parent question's values
                    parent_rule = rules[prefix]
                    rules[code] = {
                        'type': parent_rule['type'],
                        'valid_values': parent_rule['valid_values'],
                        'min': parent_rule['min'],
                        'max': parent_rule['max']
                    }
        
        self.validation_rules = rules
        return rules

    def debug_rules(self):
        """Debug method to print parsed rules"""
        print("\n🔍 DEBUG: Parsed Validation Rules")
        print("-" * 50)
        for code, rule in self.validation_rules.items():
            print(f"{code}: {rule['valid_values']} (type: {rule['type']})")
        print("-" * 50)
    
    def validate_single_response(self, user_id: str, response_row: pd.Series) -> List[str]:
        """Validate a single user's responses"""
        errors = []
        
        for column in response_row.index:
            if column in self.validation_rules:
                value = response_row[column]
                
                # Skip NaN values
                if pd.isna(value):
                    continue
                
                rule = self.validation_rules[column]
                
                try:
                    # Convert to appropriate type
                    if isinstance(value, str):
                        value = float(value) if '.' in value else int(value)
                    
                    # Validate against rules
                    if value not in rule['valid_values']:
                        expected = f"{rule['min']}-{rule['max']}" if rule['type'] == 'range' else str(rule['valid_values'])
                        errors.append(f"{column}: Got '{value}', expected {expected}")
                        
                except (ValueError, TypeError):
                    errors.append(f"{column}: Invalid value type '{value}'")
        
        return errors
    
    def validate_all_responses(self) -> Dict[str, List[str]]:
        """Validate all user responses"""
        all_errors = {}
        
        for idx, row in self.responses.iterrows():
            # Try to get user ID from common column names
            user_id = None
            for col in ['user_id', 'uuid', 'respondent_id', 'id']:
                if col in row.index and pd.notna(row[col]):
                    user_id = str(row[col])
                    break
            
            if not user_id:
                user_id = f"User_{idx + 1}"
            
            errors = self.validate_single_response(user_id, row)
            if errors:
                all_errors[user_id] = errors
        
        return all_errors
    
    def generate_ai_enhanced_report(self, validation_errors: Dict[str, List[str]]) -> str:
        """Use OpenAI to generate an enhanced validation report"""
        logger.info("🤖 Starting AI-enhanced report generation...")

        if not validation_errors:
            logger.info("✅ No validation errors found - returning success message")
            return "✅ All survey responses are valid. No validation errors found."

        # Prepare summary for AI
        total_errors = sum(len(errors) for errors in validation_errors.values())
        logger.info(f"📊 Preparing AI report for {len(validation_errors)} users with {total_errors} total errors")

        prompt = f"""
        Generate a professional survey validation report based on the following data:

        Total Users with Errors: {len(validation_errors)}
        Total Validation Errors: {total_errors}

        Detailed Errors:
        {chr(10).join([f"User {uid}: {chr(10).join([f'  - {err}' for err in errs])}" for uid, errs in validation_errors.items()])}

        Please create a comprehensive report that includes:
        1. Executive Summary
        2. Error Statistics
        3. Detailed Findings by User
        4. Recommendations for data cleaning

        Format it professionally with clear sections and bullet points.
        """

        try:
            logger.info("📤 Calling OpenAI API for report generation...")
            client = get_openai_client()
            response = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": "You are a data quality analyst creating professional validation reports."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1500,
                temperature=0.3
            )
            logger.info("✅ OpenAI API response received successfully")
            report = response.choices[0].message.content
            logger.info(f"📝 Generated AI report ({len(report)} characters)")
            return report
        except Exception as e:
            logger.error(f"❌ OpenAI API error: {type(e).__name__}: {e}")
            print(f"⚠️ OpenAI API error: {e}")
            logger.warning("⚠️ Falling back to basic report generation")
            return self.generate_basic_report(validation_errors)

    def generate_basic_report(self, validation_errors: Dict[str, List[str]]) -> str:
        """Generate a basic text report without AI"""
        if not validation_errors:
            return "✅ All survey responses are valid. No validation errors found."
        
        report_lines = [
            "=" * 60,
            "SURVEY VALIDATION REPORT",
            "=" * 60,
            f"Total Users with Errors: {len(validation_errors)}",
            f"Total Validation Errors: {sum(len(errors) for errors in validation_errors.values())}",
            "",
            "DETAILED FINDINGS:",
            "-" * 30
        ]
        
        for user_id, errors in validation_errors.items():
            report_lines.append(f"\n👤 User: {user_id}")
            report_lines.append(f"   Errors Found: {len(errors)}")
            for error in errors:
                report_lines.append(f"   ❌ {error}")
        
        report_lines.extend([
            "",
            "=" * 60,
            "END OF REPORT",
            "=" * 60
        ])
        
        return "\n".join(report_lines)
    
    def run_validation(self, use_ai: bool = True, debug: bool = False) -> Dict[str, Any]:
        """Run complete validation process"""
        logger.info("=" * 60)
        logger.info("🔄 Starting survey validation...")
        logger.info(f"AI Report: {'ENABLED' if use_ai else 'DISABLED'}")
        logger.info("=" * 60)
        print("🔄 Starting survey validation...")

        # Load data
        self.load_data()

        # Parse validation rules
        logger.info("📋 Parsing validation rules...")
        print("📋 Parsing validation rules...")
        rules = self.parse_data_map()
        logger.info(f"✅ Found {len(rules)} validation rules")
        print(f"✅ Found {len(rules)} validation rules")

        # Debug rules if requested
        if debug:
            self.debug_rules()

        # Validate responses
        logger.info("🔍 Validating responses...")
        print("🔍 Validating responses...")
        validation_errors = self.validate_all_responses()
        logger.info(f"📊 Validation complete: {len(validation_errors)} users with errors")

        # Generate report
        logger.info("📝 Generating report...")
        print("📝 Generating report...")
        if use_ai:
            logger.info("🤖 Using AI-enhanced report generation")
            report = self.generate_ai_enhanced_report(validation_errors)
        else:
            logger.info("📄 Using basic report generation")
            report = self.generate_basic_report(validation_errors)

        logger.info("✅ Validation complete!")
        print("✅ Validation complete!")
        
        return {
            'report': report,
            'validation_errors': validation_errors,
            'total_errors': sum(len(errors) for errors in validation_errors.values()),
            'users_with_errors': len(validation_errors),
            'validation_rules': rules
        }

