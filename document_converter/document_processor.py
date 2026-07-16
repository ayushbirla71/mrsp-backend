import os
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import List, Tuple
from docx import Document
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph as DocxParagraph
from docx.table import Table as DocxTable
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import PyPDF2
from openai import OpenAI
from django.conf import settings
import pdfplumber
from markdownify import markdownify as md
from bs4 import BeautifulSoup
import re
import time
from document_converter.v1_xml_post_processor import * #----- POST PROCESSING FUNCTION -----
from document_converter.dimensions_post_processing import dimension_run_pipeline_through_openai
from document_converter.docx_improved_pipeline import docx_improved_run_pipeline_through_openai
from document_converter.improved_docx_extractor import extract_improved_blocks_from_docx, assign_question_codes

# DOCX namespace for XML parsing
DOCX_NAMESPACE = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}


def extract_pdf_text(pdf_path):
    """
    Extract text from PDF file
    """
    try:
        with open(pdf_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            text = ""
            for page in pdf_reader.pages:
                text += page.extract_text() + "\n"
            return text.strip()
    except Exception as e:
        raise Exception(f"Error extracting PDF text: {str(e)}")


#------------------------------- PRE PROCESSING SCRIPT --------------------------

def format_run(run):
    """
    Apply formatting tags <b>, <i>, <u> preserving nesting.
    """
    text = run.text
    if not text.strip():
        return ""

    tags = []
    if run.bold:
        tags.append("b")
    if run.italic:
        tags.append("i")
    if run.underline:
        tags.append("u")

    for tag in reversed(tags):
        text = f"<{tag}>{text}</{tag}>"

    return text


def convert_blocks_to_html(blocks):
    """
    Convert extracted blocks to HTML format.

    Handles:
    - Grid questions (with scale headers and embedded scales)
    - Regular questions with options
    - Tables
    - Paragraphs

    Args:
        blocks: List of block dictionaries from extract_improved_blocks_from_docx

    Returns:
        HTML string
    """
    html = ""

    for block in blocks:
        block_type = block.get("type", "unknown")

        if block_type == "grid_question":
            # Grid question with columns and rows OR multiple questions sharing same scale
            question_code = block.get("question_code", "")
            html += f"<div class='grid-question' data-qcode='{question_code}'>\n"

            # Check if this is a column/row grid
            if block.get("columns") or block.get("rows"):
                # Column/Row grid question
                if block.get("question_text"):
                    qcode_label = f"[{question_code}] " if question_code else ""
                    html += f"<p class='question-text'><b>{qcode_label}{block['question_text']}</b></p>\n"

                # Add columns
                columns = block.get("columns", [])
                if columns:
                    html += "<div class='grid-columns'>\n"
                    html += "<p><b>Columns:</b></p>\n"
                    html += "<ul>\n"
                    for col in columns:
                        html += f"<li>{col}</li>\n"
                    html += "</ul>\n"
                    html += "</div>\n"

                # Add rows
                rows = block.get("rows", [])
                if rows:
                    html += "<div class='grid-rows'>\n"
                    html += "<p><b>Rows:</b></p>\n"
                    html += "<ul>\n"
                    for row in rows:
                        html += f"<li>{row}</li>\n"
                    html += "</ul>\n"
                    html += "</div>\n"
            else:
                # Scale-based grid question
                # Add scale header if present
                if block.get("scale_header"):
                    html += f"<p class='scale-header'><b>{block['scale_header']}</b></p>\n"

                # Add scale points if present
                if block.get("scale_points"):
                    html += f"<p class='scale-points'><i>{block['scale_points']}</i></p>\n"

                # Add questions
                html += "<div class='grid-questions'>\n"
                for question in block.get("questions", []):
                    html += f"<p class='grid-question-item'>{question}</p>\n"
                html += "</div>\n"

            html += "</div>\n"

        elif block_type == "numeric_question":
            # Numeric question with RANGE specification and multiple input rows
            html += "<div class='numeric-question'>\n"
            html += f"<p class='question-text'>{block.get('question_text', '')}</p>\n"

            # Add range specification
            if block.get("range_spec"):
                html += f"<p class='range-spec'>{block['range_spec']}</p>\n"

            # Add numeric input rows
            numeric_rows = block.get("numeric_rows", [])
            if numeric_rows:
                html += "<ul class='numeric-rows'>\n"
                for row in numeric_rows:
                    html += f"<li class='numeric-row'>{row}</li>\n"
                html += "</ul>\n"

            html += "</div>\n"

        elif block_type == "question":
            # Regular question with options
            question_code = block.get("question_code", "")
            html += f"<div class='question' data-qcode='{question_code}'>\n"
            qcode_label = f"[{question_code}] " if question_code else ""
            html += f"<p class='question-text'>{qcode_label}{block.get('question_text', '')}</p>\n"

            # Add instructions if present
            instructions = block.get("instructions", [])
            if instructions:
                html += "<div class='instructions'>\n"
                for inst in instructions:
                    html += f"<p class='instruction'><em>{inst}</em></p>\n"
                html += "</div>\n"

            # Add options if present
            options = block.get("options", [])
            if options:
                html += "<ul class='options'>\n"
                for opt in options:
                    label = opt.get("label", "")
                    code = opt.get("code", "")
                    terminate = opt.get("terminate", False)

                    # Add TERMINATE marker if needed
                    terminate_marker = " [TERMINATE]" if terminate else ""

                    if code:
                        html += f"<li>{label}{terminate_marker} <span class='code'>[{code}]</span></li>\n"
                    else:
                        html += f"<li>{label}{terminate_marker}</li>\n"
                html += "</ul>\n"

            html += "</div>\n"

        elif block_type == "table":
            # Table
            html += "<table>\n"
            for row in block.get("content", []):
                html += "  <tr>\n"
                for cell in row:
                    html += f"    <td>{cell}</td>\n"
                html += "  </tr>\n"
            html += "</table>\n"

        elif block_type == "instruction":
            # Standalone instruction
            content = block.get("content", "")
            inst_type = block.get("meta", {}).get("instruction_type", "other")
            html += f"<div class='instruction instruction-{inst_type}'>\n"
            html += f"<p><strong>{content}</strong></p>\n"
            html += "</div>\n"

        elif block_type == "paragraph":
            # Regular paragraph
            content = block.get("content", "")
            if content.strip():
                html += f"<p>{content}</p>\n"

    return html

def convert_to_text(input_path, output_txt_path=None, use_improved_extraction=True):
    """
    Convert document to text/HTML format.

    Args:
        input_path: Path to the document file
        output_txt_path: Optional output path for text file
        use_improved_extraction: If True, use improved extraction for DOCX files
                                 that handles grid questions and embedded scales

    Returns:
        HTML/text content
    """
    ext = os.path.splitext(input_path)[-1].lower()

    if not output_txt_path:
        output_txt_path = input_path.rsplit('.', 1)[0] + ".txt"

    markdown_content = ""

    if ext == ".docx":
        if use_improved_extraction:
            # Use improved extraction that handles grid questions
            blocks = extract_improved_blocks_from_docx(input_path)
            blocks = assign_question_codes(blocks)  # Assign Q1, Q2, Q3, etc.
            html = convert_blocks_to_html(blocks)
        else:
            # Legacy extraction (all paragraphs, then all tables)
            doc = Document(input_path)
            html = ""

            for para in doc.paragraphs:
                para_html = "".join([format_run(run) for run in para.runs])
                if para_html.strip():
                    html += f"<p>{para_html}</p>\n"

            for table in doc.tables:
                html += "<table>\n"
                for row in table.rows:
                    html += "  <tr>\n"
                    for cell in row.cells:
                        html += f"    <td>{cell.text.strip()}</td>\n"
                    html += "  </tr>\n"
                html += "</table>\n"

        markdown_content = html  # No need to markdownify to retain tags

    elif ext == ".pdf":
        text_parts = []
        with pdfplumber.open(input_path) as pdf:
            for page in pdf.pages:
                text_parts.append(page.extract_text() or "")
        combined_text = "\n".join(text_parts)
        html = "<p>" + combined_text.replace("\n", "</p><p>") + "</p>"
        markdown_content = html

    else:
        raise ValueError("Unsupported file type. Only .docx and .pdf are supported.")

    # Optional: Clean tags using BeautifulSoup and keep inline HTML
    soup = BeautifulSoup(markdown_content, "html.parser")
    clean_html = soup.prettify()  # Use soup.get_text() for raw text without formatting

    return clean_html

#------------------ DEV FUNCTION FOR DJANGO----------------
def process_document(file_path: str, file_type: str, script_type: str) -> str:
    """
    Main function to process document and convert to XML

    Args:
        file_path: Path to the document file
        file_type: Type of file (docx, pdf)
        script_type: Type of script to use:
            - "decipher": Batched v1 processing (multiple OpenAI calls, better for large documents)
            - "decipher_v2": v2 processing (docx_improved_pipeline)
            - "dimensions": Dimensions processing

    Returns:
        XML output string
    """
    try:
        # For decipher (v1) processing, use batched approach for DOCX
        if script_type == "decipher":
            if file_type.lower() == 'docx':
                # Use batched processing for DOCX files
                xml_output = decipher_run_pipeline_through_openai_batched(file_path)
                return xml_output
            else:
                # For PDF, extract text and use single call
                extracted_text = extract_pdf_text(file_path)
                if not extracted_text.strip():
                    raise ValueError("No text could be extracted from the document")
                xml_output = decipher_run_pipeline_through_openai(extracted_text)
                return xml_output

        # For other processing types, extract text first
        if file_type.lower() == 'docx':
            # extracted_text = extract_docx_with_numbering_and_tables(file_path)
            extracted_text = convert_to_text(file_path)
        elif file_type.lower() == 'pdf':
            extracted_text = extract_pdf_text(file_path)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

        if not extracted_text.strip():
            raise ValueError("No text could be extracted from the document")

        if script_type == "decipher_v2":
            xml_output = docx_improved_run_pipeline_through_openai(file_path)
        else:
            xml_output = dimension_run_pipeline_through_openai(extracted_text)

        # Convert to XML using OpenAI
        # xml_output = decipher_run_pipeline_through_openai(extracted_text)

        return xml_output

    except Exception as e:
        raise Exception(f"Error processing document: {str(e)}")
