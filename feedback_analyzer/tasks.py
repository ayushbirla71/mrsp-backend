import time
import logging
from .models import FeedbackAnalysis
from .analyzer import FullyAutomatedFeedbackAnalyzer

# Set up logging
logger = logging.getLogger(__name__)


def analyze_feedback_sync(analysis_id):
    """
    Synchronous feedback analysis using the exact same logic as test.py
    """
    start_time = time.time()

    try:
        logger.info(f"🚀 STARTING ANALYSIS for ID: {analysis_id}")
        print(f"🚀 STARTING ANALYSIS for ID: {analysis_id}")

        analysis = FeedbackAnalysis.objects.get(id=analysis_id)

        logger.info(f"📁 PROCESSING FILE: {analysis.original_filename}")
        print(f"📁 PROCESSING FILE: {analysis.original_filename}")
        print(f"🔍 Text Column: {analysis.text_column}")
        print(f"📊 Current Status: {analysis.status}")

        # Ensure status is set to processing
        if analysis.status != 'processing':
            analysis.status = 'processing'
            analysis.save()
            logger.info(f"✅ Status updated to 'processing'")
            print(f"✅ Status updated to 'processing'")
        
        # Get file path
        file_path = analysis.uploaded_file.path
        logger.info(f"File path: {file_path}")
        print(f"📂 File path: {file_path}")
        
        # Check if file exists
        import os
        if not os.path.exists(file_path):
            raise Exception(f"File not found: {file_path}")
        
        # Initialize analyzer with the exact same approach as test.py
        logger.info(f"Initializing analyzer with text column: {analysis.text_column}")
        print(f"🔍 Analyzing text column: {analysis.text_column}")

        analyzer = FullyAutomatedFeedbackAnalyzer(
            file_path=file_path,
            text_column=analysis.text_column
        )

        # Run the analysis using the exact same method as test.py
        logger.info("Starting fully automated analysis...")
        print("🤖 Starting fully automated analysis...")

        try:
            success = analyzer.run_fully_automated_analysis(save_to_original=True)
            logger.info(f"Analysis run completed with success: {success}")
            print(f"📊 Analysis run completed with success: {success}")

            if not success:
                raise Exception("Analysis failed during processing")

            # The results are already generated and saved by run_fully_automated_analysis
            # We need to get the basic stats from the analyzer object
            logger.info("Getting analysis results from analyzer object...")
            print("📊 Getting analysis results from analyzer object...")

            # Get total responses and valid responses from the analyzer
            total_responses = len(analyzer.df) if analyzer.df is not None else 0
            valid_responses = len(analyzer.df_valid) if analyzer.df_valid is not None else 0
            discovered_subnets = len(analyzer.subnet_names) if analyzer.subnet_names else 0

            logger.info(f"Analysis stats: {total_responses} total, {valid_responses} valid, {discovered_subnets} subnets")
            print(f"✅ Analysis stats: {total_responses} total, {valid_responses} valid, {discovered_subnets} subnets")

        except Exception as analysis_error:
            logger.error(f"Error during analysis: {str(analysis_error)}")
            print(f"❌ Error during analysis: {str(analysis_error)}")
            raise
        
        # Calculate processing time
        processing_time = time.time() - start_time

        # Update analysis record with results
        analysis.total_responses = total_responses
        analysis.valid_responses = valid_responses
        analysis.discovered_subnets = discovered_subnets
        analysis.processing_time = processing_time

        # Generate structured output for storing in database
        # We need to call this separately to get the data for JSON storage
        try:
            logger.info("Generating structured output for database storage...")
            print("📊 Generating structured output for database storage...")
            grouped_data, _ = analyzer.generate_structured_output()

            # Store structured data as JSON
            analysis.structured_output = grouped_data.to_dict('records')
            logger.info(f"Stored {len(grouped_data)} structured output records")
            print(f"✅ Stored {len(grouped_data)} structured output records")
        except Exception as output_error:
            logger.warning(f"Could not generate structured output for storage: {str(output_error)}")
            print(f"⚠️ Could not generate structured output for storage: {str(output_error)}")
            analysis.structured_output = []

        analysis.subnet_summary = {
            'subnet_names': analyzer.subnet_names if analyzer.subnet_names else {},
            'total_subnets': discovered_subnets
        }
        analysis.analysis_metadata = {
            'analysis_method': 'Fully Automated',
            'manual_keywords_used': 0,
            'manual_mappings_used': 0,
            'processing_time': processing_time,
            'success_rate': (valid_responses / total_responses) * 100 if total_responses > 0 else 0
        }
        
        # Generate analysis report
        report = f"""
Feedback Analysis Report
========================
File: {analysis.original_filename}
Text Column: {analysis.text_column}
Processing Time: {processing_time:.2f} seconds

Statistics:
-----------
Total Responses: {analysis.total_responses}
Valid Responses: {analysis.valid_responses}
Discovered Subnets: {analysis.discovered_subnets}
Success Rate: {analysis.analysis_metadata['success_rate']:.2f}%

Discovered Subnets:
-------------------
"""
        for subnet_id, subnet_name in analyzer.subnet_names.items():
            report += f"- {subnet_name}\n"

        report += f"""
Analysis Method: Fully Automated
Manual Keywords Used: 0
Manual Mappings Used: 0

Results saved as new sheets in the original Excel file:
- Structured_Output: Categorized feedback analysis
- Detailed_Data: Original data with analysis columns
- Subnet_Summary: Summary by discovered subnets
- Analysis_Info: Analysis metadata
"""
        
        analysis.analysis_report = report

        logger.info("Updating analysis status to completed...")
        print("📝 Updating analysis status to completed...")
        analysis.status = 'completed'
        analysis.save()

        logger.info(f"✅ Analysis completed successfully for {analysis.original_filename}")
        print(f"✅ Analysis completed successfully for {analysis.original_filename}")
        print(f"📊 Final status: {analysis.status}")
        print("=" * 80)
        return f"Successfully analyzed {analysis.original_filename}"
        
    except FeedbackAnalysis.DoesNotExist:
        error_msg = f"Analysis instance with ID {analysis_id} not found"
        logger.error(error_msg)
        print(f"❌ {error_msg}")
        return error_msg
    except Exception as e:
        processing_time = time.time() - start_time
        error_msg = f"Analysis failed: {str(e)}"
        logger.error(error_msg)
        print(f"❌ {error_msg}")
        
        try:
            analysis = FeedbackAnalysis.objects.get(id=analysis_id)
            analysis.status = 'failed'
            analysis.error_log = error_msg
            analysis.processing_time = processing_time
            analysis.save()
            logger.info(f"Updated analysis status to failed for ID: {analysis_id}")
        except Exception as save_error:
            logger.error(f"Failed to update analysis status: {str(save_error)}")
        
        return f"Error analyzing feedback: {str(e)}"


# No Celery - only synchronous processing
# This matches the exact approach used in test.py
