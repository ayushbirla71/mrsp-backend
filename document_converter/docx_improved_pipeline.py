"""
DOCX Improved Pipeline - OpenAI-based document processing
Based on docx_questions_improved.py with Django integration
"""

import re
import json
import time
import os
from typing import List, Dict, Any
from docx import Document
from docx.oxml.ns import qn
from string import Template
from openai import OpenAI
from django.conf import settings


# ==================== CONFIGURATION ====================

# Regex & helpers
BULLET_RE = re.compile(r'^\s*([•\-\u2022\u25CF]|\d+[\)\.])\s*(.*)$')
TERMINATE_RE = re.compile(r'\[terminate\]|\[terminate if only selected\]', re.IGNORECASE)
SPLIT_OPTION_RE = re.compile(r'[\r\n]+|[;/]\s*')  # split on newlines or semicolons/slashes

QUESTION_HINTS = ("what","which","when","why","how","where","please","state","select","do you","are you","rate","on a scale")


# ==================== OPENAI CLIENT ====================

client = None

def get_openai_client():
    """Get or initialize OpenAI client"""
    global client
    if client is None:
        try:
            client = OpenAI(api_key=settings.OPENAI_API_KEY)
        except Exception as e:
            print(f"OpenAI client initialization error: {e}")
            raise e
    return client


# ==================== HELPER FUNCTIONS ====================

def clean_text(s: str) -> str:
    """Clean and strip text"""
    return (s or "").strip()


def is_bullet_line(s: str) -> bool:
    """Check if line starts with a bullet point"""
    return bool(BULLET_RE.match(s.strip()))


def extract_question_id(s: str) -> str:
    """
    Extract question ID from text like 'Q0.', 'Q1a.', 'Q2b.', 'S1.', 'S2a.', etc.
    Returns the question ID (e.g., 'Q0', 'Q1a', 'Q2b', 'S1', 'S2a') or None if not found.
    """
    s = (s or "").strip()
    # Match patterns like Q0, Q1a, Q2b, Q10c, S1, S2a, etc. at the start of the text
    match = re.match(r'^([QS]\d+[a-z]?)[\.\s]', s, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    return None


def detect_question_like(s: str) -> bool:
    """
    Detect if text looks like a question.
    Returns True if it has a question ID (Q0, Q1a, etc.) or ends with '?'
    """
    s = (s or "").strip()
    if not s:
        return False

    # Check if it has a question ID first
    if extract_question_id(s):
        return True

    # Exclude common non-question patterns
    upper = s.upper()
    if any(keyword in upper for keyword in ['TERMINATE', 'RECRUITER:', 'RECORD WHOLE NUMBER', 'AIM FOR', 'NOTE DISCREPANCIES']):
        return False

    # Only treat as question if it ends with '?'
    if s.endswith("?"):
        return True

    return False


def detect_numeric_question(text: str) -> Dict[str, Any]:
    """
    Detect if text contains numeric question indicators and extract range/format info.

    Returns dict with:
        - is_numeric: bool
        - min_value: int or None
        - max_value: int or None
        - is_percent: bool
        - post_text: str (like "year(s)", "%", "patients", etc.)
        - size: int (number of digits for input field)
    """
    result = {
        "is_numeric": False,
        "min_value": None,
        "max_value": None,
        "is_percent": False,
        "post_text": None,
        "size": 3
    }

    if not text:
        return result

    text_upper = text.upper()

    # Pattern 1: "NUMERIC 0-99", "NUMERIC % 0-100", "NUMERIC 0-999"
    numeric_match = re.search(r'NUMERIC\s*(%\s*)?(\d+)\s*-\s*(\d+)', text_upper)
    if numeric_match:
        result["is_numeric"] = True
        result["min_value"] = int(numeric_match.group(2))
        result["max_value"] = int(numeric_match.group(3))
        if numeric_match.group(1):  # Has % symbol
            result["is_percent"] = True
            result["post_text"] = "%"

    # Pattern 2: "[RANGE: 0-99]"
    range_match = re.search(r'\[RANGE:\s*(\d+)\s*-\s*(\d+)\]', text_upper)
    if range_match:
        result["is_numeric"] = True
        result["min_value"] = int(range_match.group(1))
        result["max_value"] = int(range_match.group(2))

    # Pattern 3: Look for post-text indicators like "year(s)", "patients", etc.
    if result["is_numeric"]:
        # Check for year(s)
        if re.search(r'\|_\|_\|\s*year\(s\)', text, re.IGNORECASE):
            result["post_text"] = "year(s)"
        # Check for patients
        elif re.search(r'#\s*patients|patients:', text, re.IGNORECASE):
            result["post_text"] = None  # No post text for patient counts
        # Check for percent symbol in the text
        elif '%' in text or 'percent' in text.lower():
            result["is_percent"] = True
            if not result["post_text"]:
                result["post_text"] = "%"

    # Determine size based on max value
    if result["is_numeric"] and result["max_value"] is not None:
        if result["max_value"] < 100:
            result["size"] = 2
        elif result["max_value"] < 1000:
            result["size"] = 3
        else:
            result["size"] = 4

    return result


# ==================== TABLE EXTRACTION ====================

def clean_text(s: str) -> str:
    return (s or "").strip()

def is_bullet_line(s: str) -> bool:
    return bool(BULLET_RE.match(s.strip()))

def extract_question_id(s: str) -> str:
    """
    Extract question ID from text like 'Q0.', 'Q1a.', 'Q2b.', 'S1.', 'S2a.', etc.
    Returns the question ID (e.g., 'Q0', 'Q1a', 'Q2b', 'S1', 'S2a') or None if not found.
    """
    s = (s or "").strip()
    # Match patterns like Q0, Q1a, Q2b, Q10c, S1, S2a, etc. at the start of the text
    match = re.match(r'^([QS]\d+[a-z]?)[\.\s]', s, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    return None

def detect_question_like(s: str) -> bool:
    """
    Detect if text looks like a question.
    Only returns True if it has a question ID (Q0, Q1a, etc.) or ends with '?'
    Excludes instructions like TERMINATE, RECRUITER, etc.
    """
    s = (s or "").strip()
    if not s:
        return False

    # Check if it has a question ID first (always treat as question if it has an ID)
    if extract_question_id(s):
        return True

    # Exclude common non-question patterns (only if no question ID)
    upper = s.upper()
    if any(keyword in upper for keyword in ['TERMINATE', 'RECRUITER:', 'RECORD WHOLE NUMBER', 'AIM FOR', 'NOTE DISCREPANCIES']):
        return False

    # Only treat as question if it ends with '?' (for questions without IDs)
    if s.endswith("?"):
        return True

    return False

# ---------- Table extraction utilities (robust) ----------
from docx.oxml.ns import qn

def _is_vmerged(cell) -> bool:
    """
    Return True if this cell is a vertical-merge continuation (should be treated as empty).
    """
    try:
        tc = cell._tc
        tcPr = tc.tcPr
        if tcPr is None:
            return False
        vmerge = tcPr.find(qn('w:vMerge'))
        if vmerge is None:
            return False
        # vMerge may have no 'val' (continuation) or val='continue'
        val = vmerge.get(qn('w:val')) or vmerge.get('val')
        if val is None:
            return True
        return str(val).lower() == 'continue'
    except Exception:
        return False

def _get_cell_text(cell):
    # If this is a vMerge continuation, treat as empty (avoid duplicated content)
    if _is_vmerged(cell):
        return ""
    # Preserve paragraph breaks inside cell
    paras = [p.text for p in cell.paragraphs if p.text is not None]
    return "\n".join([p for p in paras]).strip()

def _extract_nested_tables(cell):
    """
    Extract nested tables from a cell.
    Returns a list of table matrices (each matrix is a list of rows, each row is a list of cell texts).
    """
    nested_tables = []
    for table in cell.tables:
        matrix = []
        for row in table.rows:
            row_texts = []
            for c in row.cells:
                # For nested tables, just get simple text (no recursion)
                txt = "\n".join([p.text for p in c.paragraphs if p.text is not None]).strip()
                row_texts.append(txt)
            matrix.append(row_texts)
        nested_tables.append(matrix)
    return nested_tables

def _get_gridspan(cell):
    """
    Attempt to read gridSpan (col span) from the cell xml if present.
    Returns integer span >=1.
    """
    try:
        tc = cell._tc
        tcPr = tc.tcPr
        if tcPr is None:
            return 1
        gridSpan = tcPr.find(qn('w:gridSpan'))
        if gridSpan is not None:
            val = gridSpan.get(qn('w:val')) or gridSpan.get('val')
            return int(val)
    except Exception:
        pass
    return 1

def extract_tables_verbose(doc: Document) -> List[Dict[str, Any]]:
    out_tables = []
    print(f"DEBUG: doc has {len(doc.tables)} tables")
    for t_idx, table in enumerate(doc.tables):
        raw_matrix = []
        nested_tables_map = {}  # Map of (row_idx, col_idx) -> list of nested table matrices
        col_counts = [len(r.cells) for r in table.rows]
        for r_idx, row in enumerate(table.rows):
            row_texts = []
            for c_idx, cell in enumerate(row.cells):
                txt = _get_cell_text(cell)
                # Extract nested tables from this cell
                nested = _extract_nested_tables(cell)
                if nested:
                    nested_tables_map[(r_idx, c_idx)] = nested
                span = _get_gridspan(cell)
                if span > 1:
                    # expand horizontally as heuristic
                    row_texts.extend([txt] + [""]*(span-1))
                else:
                    row_texts.append(txt)
            raw_matrix.append(row_texts)

        # normalize rows to equal length
        maxc = max((len(r) for r in raw_matrix), default=0)
        for r in raw_matrix:
            if len(r) < maxc:
                r += [""] * (maxc - len(r))

        # debug sample
        nested_info = f", {len(nested_tables_map)} nested table(s)" if nested_tables_map else ""
        print(f"DEBUG: table#{t_idx} shape=({len(raw_matrix)},{maxc}){nested_info}")

        # Convert nested_tables_map keys from tuples to strings for JSON serialization
        nested_tables_serializable = {f"{r},{c}": v for (r, c), v in nested_tables_map.items()}

        out_tables.append({
            "matrix": raw_matrix,
            "nested_tables": nested_tables_serializable,
            "meta": {"table_index": t_idx, "rows": len(raw_matrix), "cols": maxc, "row_col_counts": col_counts}
        })
    return out_tables


# ==================== BLOCK EXTRACTION ====================

def extract_blocks_from_docx(path: str) -> List[Dict[str, Any]]:
    """
    Extract blocks from DOCX - paragraphs AND tables in document order.
    NO SPLITTING, NO FILTERING - extract EVERYTHING.
    """
    doc = Document(path)
    blocks = []

    # Use doc.element.body to preserve document order
    from docx.oxml import CT_P, CT_Tbl
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for element in doc.element.body:
        if isinstance(element, CT_P):
            # Paragraph
            para = Paragraph(element, doc)
            text = para.text.strip()
            if text:  # Only add non-empty paragraphs
                blocks.append({
                    "type": "paragraph",
                    "content": text,
                    "full_text": text,
                    "meta": {}
                })

        elif isinstance(element, CT_Tbl):
            # Table
            table = Table(element, doc)

            # Extract ALL text from ALL cells
            all_text = ""
            table_data = []
            nested_tables = {}

            for row_idx, row in enumerate(table.rows):
                row_data = []
                for col_idx, cell in enumerate(row.cells):
                    cell_text = cell.text.strip()
                    row_data.append(cell_text)
                    all_text += cell_text + "\n"

                    # Check for nested tables in this cell
                    if cell.tables:
                        nested_key = f"{row_idx},{col_idx}"
                        nested_list = []
                        for nested_table in cell.tables:
                            nested_matrix = []
                            for nested_row in nested_table.rows:
                                nested_row_data = [c.text.strip() for c in nested_row.cells]
                                nested_matrix.append(nested_row_data)
                            nested_list.append(nested_matrix)
                        nested_tables[nested_key] = nested_list

                table_data.append(row_data)

            # Store EVERYTHING - no filtering
            blocks.append({
                "type": "table",
                "content": table_data,
                "full_text": all_text,
                "nested_tables": nested_tables,
                "meta": {
                    "rows": len(table_data),
                    "cols": len(table_data[0]) if table_data else 0
                }
            })

    return blocks


def merge_paragraph_blocks(blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Merge consecutive paragraph blocks into question blocks.
    A question block = question paragraph + following option paragraphs until next question or table.
    """
    merged = []
    i = 0

    while i < len(blocks):
        block = blocks[i]

        if block["type"] == "table":
            # Tables are kept as-is
            merged.append(block)
            i += 1

        elif block["type"] == "paragraph":
            text = block["content"]

            # Check if this paragraph looks like a question
            if detect_question_like(text):
                # This is a question - collect following paragraphs as options
                question_text = text
                options_text = []
                j = i + 1

                # Collect following paragraphs until we hit another question or table
                while j < len(blocks):
                    next_block = blocks[j]
                    if next_block["type"] == "table":
                        break
                    if next_block["type"] == "paragraph":
                        next_text = next_block["content"]
                        # Stop if we hit another question
                        if detect_question_like(next_text):
                            break
                        # Otherwise, this is an option
                        options_text.append(next_text)
                        j += 1
                    else:
                        break

                # Create merged block
                full_text = question_text + "\n" + "\n".join(options_text)
                merged.append({
                    "type": "question_with_options",
                    "content": {
                        "question": question_text,
                        "options": options_text
                    },
                    "full_text": full_text,
                    "meta": {}
                })
                i = j  # Skip the paragraphs we just merged
            else:
                # Not a question - skip it (or keep as-is if you want)
                i += 1
        else:
            # Unknown type - keep as-is
            merged.append(block)
            i += 1

    return merged


def merge_question_paragraphs_with_tables(blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Merge question paragraphs with their following option tables OR option paragraphs.
    Pattern 1: paragraph with question text + table with options (3 cols: ID, Label, Action)
    Pattern 2: paragraph with question text + multiple option paragraphs
    """
    merged = []
    i = 0

    while i < len(blocks):
        block = blocks[i]

        # Check if this is a paragraph with a question
        if block.get("type") == "paragraph":
            content = block.get("content", "")

            # Skip programming notes that start with "PN."
            if content.strip().startswith("PN."):
                i += 1
                continue

            # Check if this looks like a question
            if detect_question_like(content):
                # Pattern 1: Check if next block is a table with options (3 columns)
                if i + 1 < len(blocks):
                    next_block = blocks[i + 1]
                    if next_block.get("type") == "table":
                        matrix = next_block.get("content", [])
                        # Check if table looks like options (3 columns: ID, Label, Action)
                        if matrix and len(matrix[0]) == 3:
                            # This looks like a question + options table pattern
                            merged.append({
                                "type": "question_with_table",
                                "question_text": content,
                                "options_table": matrix,
                                "nested_tables": next_block.get("nested_tables", {}),
                                "meta": {
                                    "para_meta": block.get("meta", {}),
                                    "table_meta": next_block.get("meta", {})
                                }
                            })
                            i += 2  # Skip both paragraph and table
                            continue

                # Pattern 2: Collect following option paragraphs
                options_text = []
                j = i + 1
                while j < len(blocks):
                    next_block = blocks[j]
                    if next_block.get("type") == "table":
                        break
                    if next_block.get("type") == "paragraph":
                        next_text = next_block.get("content", "")
                        # Stop if we hit another question
                        if detect_question_like(next_text):
                            break
                        # Otherwise, this is an option
                        options_text.append(next_text)
                        j += 1
                    else:
                        break

                # If we found options, create merged block
                if options_text:
                    full_text = content + "\n" + "\n".join(options_text)
                    merged.append({
                        "type": "question_with_options",
                        "content": {
                            "question": content,
                            "options": options_text
                        },
                        "full_text": full_text,
                        "meta": {}
                    })
                    i = j  # Skip the paragraphs we just merged
                else:
                    # No options found, keep question as-is
                    merged.append(block)
                    i += 1
            else:
                # Not a question, keep as is
                merged.append(block)
                i += 1
        else:
            # Not a paragraph, keep as is
            merged.append(block)
            i += 1

    return merged


# ==================== OPENAI PROMPT ====================

PROMPT_TMPL = Template("""
You are a JSON generator that converts noisy survey content into CLEAN, VALID JSON records.
Input: a single extracted block from a DOCX (either a paragraph or a table).
Output: a JSON object describing one or more survey questions found in that block.

STRICT REQUIREMENTS:
- Return ONLY valid JSON (no surrounding text). The top-level result must be either a JSON object or an array of JSON objects.
- Use this schema exactly for each question object:

{
  "question_id": "<unique string, e.g. Q1, S2>",
  "source": "table" | "paragraph",
  "question_text": "<clean question text>",
  "question_type": "single" | "multi" | "open" | "numeric" | "matrix" | "unknown",
  "options": [
     {
        "id": "A",
        "label": "Option label",
        "raw": "original cell/line text",
        "terminate": true
     }
  ],
  "matrix": null | {
     "row_items": [{"id": "R1", "label": "..."}, ...],
     "col_items": [{"id": "C1", "label": "..."}, ...]
  },
  "numeric_range": null | {"min": 0, "max": 99},
  "numeric_format": null | "percent" | "percent_autosum" | "year" | "count",
  "post_text": null | "year(s)" | "%" | "patients",
  "autosum_comment": null | "(total of all rows combined must sum to 100%)",
  "display_logic": "<visibility logic or empty string>",
  "raw_meta": {
     "block_type": "<table|paragraph>",
     "meta": {}
  }
}

Parsing guidance:
- CRITICAL: SKIP programming notes that start with "PN." - these are instructions for programmers, NOT questions!
- CRITICAL: Extract ALL questions from the table, including text in ALL rows. If a table has multiple rows with different text, extract each row as a separate question.
- CRITICAL: Extract instructions like "Terminate after completing this question" as separate questions with question_type="unknown".
- CRITICAL: If the block has "nested_tables" field, check it for options or matrix data. Nested tables contain the actual options/matrix rows.
- IMPORTANT: For matrix questions, look in nested_tables for the matrix data. The nested table will have multiple rows (matrix items) and columns (scale points).
  - Nested table structure: Col 0 = row number, Col 1 = row label/text, Col 2+ = scale point columns
  - First row of nested table = column headers (scale labels like "Unimportant to me\n1", "2", "Neutral\n3", "4", "Important to me\n5")
  - Subsequent rows = matrix row items (statements to rate)
  - Extract row_items from Col 1 of rows 1+ (skip row 0 which is headers). Use Col 0 as the row number/ID.
  - Extract col_items from row 0, starting from Col 2 onwards (skip Col 0 and Col 1). Extract ALL columns from Col 2 to the end.
  - CRITICAL: Extract ALL scale columns (typically 5 columns: C1, C2, C3, C4, C5), not just 3!
- IMPORTANT: Extract question_id from the question text if it starts with a pattern like "Q0.", "Q1a.", "Q2b.", "S1.", "S2a.", etc. For example, if the text is "Q1a. Are you...", set question_id to "Q1a". If "S2. How long...", set question_id to "S2". If no such pattern exists, set question_id to null.
- IMPORTANT: If the text has a question ID (Q0, Q1a, Q1b, S1, S2, etc.), ALWAYS extract it as a question, even if it ends with "RECORD" or other instructions.
- CRITICAL: NUMERIC QUESTIONS - Detect numeric questions by looking for patterns like "NUMERIC 0-99", "NUMERIC % 0-100", "NUMERIC 0-999", "[RANGE: 0-99]", etc.
  - If you find "NUMERIC" or "[RANGE:" in the text, set question_type to "numeric"
  - Extract the range from patterns like "NUMERIC 0-99" or "[RANGE: 0-99]" and store in numeric_range field as {"min": 0, "max": 99}
  - If you see "%" or "percent" in the numeric instruction, set numeric_format to "percent"
  - For numeric questions with multiple rows (like "None", "Mild", "Moderate", "Severe"), extract each row text as an option with label field
  - If the question text contains "sum to 100" or "total must sum" or "100%", set numeric_format to "percent_autosum" AND set numeric_range to {"min": 0, "max": 100}
  - For percentage questions (with % symbol or "sum to 100"), ALWAYS set numeric_range to {"min": 0, "max": 100}
  - Common patterns: "NUMERIC 0-99", "NUMERIC % 0-100", "NUMERIC 0-999", "[RANGE: 0-99]", "year(s)", "patients"
- Preserve piping like "[a/an pipe in response from Q5]" inside question_text.
- For single-column tables: if the second row or the same cell contains multiple newline/bullet lines, treat them as options.
- For two-column tables: left column = question, right = options (split by newlines/bullets).
- Mark terminate: true if option contains [Terminate].
- If the block contains multiple questions, return multiple objects in an array.
- ONLY skip metadata like "Soft Quota", "Monitor", "RECRUITER:", "RECORD WHOLE NUMBER", "PN." (but NOT "Terminate after completing this question")

Return only strict JSON. The following input block is provided. Keep the 'meta' value verbatim in raw_meta.meta.

Block JSON:
$block_json
""")

# ---------- Helpers to parse options from a block locally ----------
def split_options_from_text(cell_text: str) -> List[Dict[str, Any]]:
    """
    Given a single string that may contain multiple option lines, attempt to extract option objects.
    """
    parts = [p.strip() for p in SPLIT_OPTION_RE.split(cell_text) if p.strip()]
    options = []
    for idx, p in enumerate(parts, start=1):
        m = BULLET_RE.match(p)
        if m:
            oid = m.group(1)
            label = m.group(2).strip()
        else:
            # numeric prefix 1) 1. etc
            m2 = re.match(r'^\s*(\d+[\)\.])\s*(.*)$', p)
            if m2:
                oid = m2.group(1)
                label = m2.group(2).strip()
            else:
                oid = f"opt{idx}"
                label = p
        terminate = bool(TERMINATE_RE.search(p))
        options.append({"id": oid, "label": label, "raw": p, "terminate": terminate})
    return options


# ==================== OPENAI CALL ====================

def call_openai_for_block(block: Dict[str, Any], model: str = "gpt-4o-mini", max_attempts: int = 2) -> List[Dict[str, Any]]:
    """
    Call OpenAI to parse a block into question objects.
    Returns list of question dictionaries or empty list on failure.
    """
    # Ensure meta exists
    block.setdefault("meta", {})

    try:
        client = get_openai_client()
        if not client:
            print(f"[OpenAI] Client not available - skipping OpenAI call")
            return []
    except Exception as e:
        print(f"[OpenAI] Failed to get client: {e}")
        return []

    prompt = PROMPT_TMPL.substitute(block_json=json.dumps(block, ensure_ascii=False))
    attempts = 0

    while attempts < max_attempts:
        attempts += 1
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that outputs ONLY JSON as specified."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0
            )
            text = resp.choices[0].message.content.strip()

            # Try to parse JSON
            try:
                parsed = json.loads(text)
            except Exception:
                # find substring from first { or [
                first = min((text.find('[') if '[' in text else 10**9), (text.find('{') if '{' in text else 10**9))
                if first == 10**9:
                    raise ValueError("No JSON found in model response")
                candidate = text[first:]
                parsed = None
                for end_cut in range(0, 8):
                    try_candidate = candidate[:-end_cut] if end_cut else candidate
                    try:
                        parsed = json.loads(try_candidate)
                        break
                    except Exception:
                        parsed = None
                        continue
                if parsed is None:
                    raise ValueError("Model returned non-parseable JSON")
            if isinstance(parsed, dict):
                parsed = [parsed]
            if not isinstance(parsed, list):
                raise ValueError("Parsed JSON is not a list or object")
            # Basic normalization
            normalized = []
            for obj in parsed:
                if not isinstance(obj, dict):
                    continue
                q = {}
                q["question_id"] = obj.get("question_id") or obj.get("id") or None
                q["source"] = obj.get("source", block.get("type", "paragraph"))
                q["question_text"] = obj.get("question_text", "").strip()
                q["question_type"] = obj.get("question_type", "unknown")
                q["options"] = obj.get("options", []) or []
                # normalize options
                norm_opts = []
                for idx, opt in enumerate(q["options"], start=1):
                    if isinstance(opt, dict):
                        oid = opt.get("id") or f"opt{idx}"
                        # Normalize option IDs: convert single letters (A, B, C) to A1, A2, A3 format
                        if len(oid) == 1 and oid.isalpha():
                            oid = f"A{idx}"
                        label = opt.get("label") or opt.get("text") or ""
                        raw = opt.get("raw") or opt.get("text") or ""
                        term = bool(opt.get("terminate", False)) or bool(TERMINATE_RE.search(raw))
                        norm_opts.append({"id": oid, "label": label, "raw": raw, "terminate": term})
                    else:
                        s = str(opt)
                        term = bool(TERMINATE_RE.search(s))
                        norm_opts.append({"id": f"A{idx}", "label": s, "raw": s, "terminate": term})
                q["options"] = norm_opts
                q["matrix"] = obj.get("matrix", None)

                # Preserve numeric metadata
                q["numeric_range"] = obj.get("numeric_range", None)
                q["numeric_format"] = obj.get("numeric_format", None)
                q["post_text"] = obj.get("post_text", None)
                q["autosum_comment"] = obj.get("autosum_comment", None)

                # Post-process numeric questions to fix range if needed
                if q.get("question_type") == "numeric":
                    qtext = q.get("question_text", "")
                    # Get full_text from multiple possible sources
                    full_text = q.get("full_text", "") or q.get("raw_meta", {}).get("full_text", "") or qtext

                    # CRITICAL: Force range to 0-100 for percentage/autosum questions
                    # Check multiple indicators
                    is_percent_question = (
                        q.get("numeric_format") in ["percent", "percent_autosum"] or
                        "sum to 100" in full_text.lower() or
                        "100%" in full_text or
                        "percent" in full_text.lower() or
                        q.get("post_text") == "%" or
                        "%" in qtext
                    )

                    if is_percent_question:
                        # Force range to 0-100 for all percentage questions
                        q["numeric_range"] = {"min": 0, "max": 100}
                        if not q.get("numeric_format"):
                            q["numeric_format"] = "percent"
                    else:
                        # Try to extract range from text if not already set correctly
                        current_max = q.get("numeric_range", {}).get("max", 0) if q.get("numeric_range") else 0
                        if not q.get("numeric_range") or current_max <= 10:
                            # Look for explicit range patterns in the question text
                            range_match = re.search(r'NUMERIC\s+(%\s*)?(\d+)\s*-\s*(\d+)', full_text, re.IGNORECASE)
                            if range_match:
                                q["numeric_range"] = {
                                    "min": int(range_match.group(2)),
                                    "max": int(range_match.group(3))
                                }
                            else:
                                range_match = re.search(r'\[RANGE:\s*(\d+)\s*-\s*(\d+)\]', full_text, re.IGNORECASE)
                                if range_match:
                                    q["numeric_range"] = {
                                        "min": int(range_match.group(1)),
                                        "max": int(range_match.group(2))
                                    }

                # Normalize display logic: extract just the condition (e.g., "Q6=6" from "DISPLAY ONLY IF Q6=6")
                display_logic = obj.get("display_logic", "") or ""
                if display_logic:
                    # Try to extract condition pattern like "Q6=6" from text like "DISPLAY ONLY IF Q6=6"
                    match = re.search(r'(Q\d+[a-z]?\s*[=<>!]+\s*\d+)', display_logic, re.IGNORECASE)
                    if match:
                        display_logic = match.group(1)
                q["display_logic"] = display_logic
                q["raw_meta"] = obj.get("raw_meta", {"block_type": block.get("type"), "meta": block.get("meta")})
                normalized.append(q)
            return normalized
        except Exception as e:
            print(f"[OpenAI] attempt {attempts} failed: {e}")
            time.sleep(1 + attempts)
    return []


# ==================== LOCAL HEURISTIC PARSER ====================

def local_heuristic_parse(block: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    bt = block.get("type")
    block_meta = block.get("meta", {})

    if bt == "question_with_options":
        # Pattern: question paragraph + option paragraphs
        content = block.get("content", {})
        question_text = content.get("question", "").strip()
        options_text = content.get("options", [])
        full_text = block.get("full_text", "")

        # Extract question ID from the question text
        question_id = extract_question_id(question_text)

        # Parse options from paragraphs
        options = []
        for opt_text in options_text:
            # Try to extract option ID and label
            # Pattern: "A1. Label" or "1. Label" or "[TERM] Label"
            terminate = "[TERM]" in opt_text.upper() or "TERMINATE" in opt_text.upper()

            # Remove [TERM] marker
            opt_text_clean = re.sub(r'\[TERM\]', '', opt_text, flags=re.IGNORECASE).strip()

            # Try to extract ID
            match = re.match(r'^([A-Z]?\d+)[\.\)]\s*(.+)', opt_text_clean)
            if match:
                opt_id = match.group(1)
                opt_label = match.group(2).strip()
            else:
                opt_id = f"A{len(options)+1}"
                opt_label = opt_text_clean

            options.append({
                "id": opt_id,
                "label": opt_label,
                "raw": opt_text,
                "terminate": terminate
            })

        # Determine question type
        qtype = "unknown"
        if "(select one)" in question_text.lower() or "(single" in question_text.lower():
            qtype = "single"
        elif "(select all" in question_text.lower() or "(multi" in question_text.lower():
            qtype = "multi"
        elif not options:
            qtype = "open"

        out.append({
            "question_id": question_id,
            "source": "question_with_options",
            "question_text": question_text,
            "question_type": qtype,
            "options": options,
            "matrix": None,
            "display_logic": "",
            "full_text": full_text,
            "raw_meta": {"block_type": "question_with_options", "meta": block_meta, "full_text": full_text}
        })

    elif bt == "question_with_table":
        # New pattern: question paragraph + options table (3 cols: ID, Label, Action)
        question_text = block.get("question_text", "").strip()
        options_table = block.get("options_table", [])

        # Extract question ID from the question text
        question_id = extract_question_id(question_text)

        # Parse options from table
        options = []
        for row in options_table:
            if len(row) >= 2:
                opt_id = row[0].strip()
                opt_label = row[1].strip()
                opt_action = row[2].strip() if len(row) >= 3 else ""

                if opt_label:  # Skip empty rows
                    terminate = "TERMINATE" in opt_action.upper() or "THANK" in opt_action.upper()
                    options.append({
                        "id": opt_id or f"opt{len(options)+1}",
                        "label": opt_label,
                        "raw": f"{opt_id} {opt_label}",
                        "terminate": terminate
                    })

        # Determine question type
        qtype = "unknown"
        if "(select one)" in question_text.lower() or "(single" in question_text.lower():
            qtype = "single"
        elif "(select all" in question_text.lower() or "(multi" in question_text.lower():
            qtype = "multi"
        elif not options:
            qtype = "open"

        out.append({
            "question_id": question_id,
            "source": "question_with_table",
            "question_text": question_text,
            "question_type": qtype,
            "options": options,
            "matrix": None,
            "display_logic": "",
            "raw_meta": {"block_type": "question_with_table", "meta": block_meta}
        })

    elif bt == "paragraph":
        txt = block.get("content", "").strip()

        # Skip programming notes that start with "PN."
        if txt.startswith("PN."):
            return out

        if detect_question_like(txt):
            # Extract question ID from the paragraph text
            question_id = extract_question_id(txt)

            out.append({
                "question_id": question_id,
                "source": "paragraph",
                "question_text": txt,
                "question_type": "open",
                "options": [],
                "matrix": None,
                "display_logic": "",
                "raw_meta": {"block_type": "paragraph", "meta": block_meta}
            })
    elif bt == "table":
        # Simple approach: extract ALL text from table INCLUDING nested tables
        table_data = block.get("content", [])
        full_text = block.get("full_text", "")
        nested_tables = block.get("nested_tables", {})

        # Extract question ID and text from full_text
        question_id = extract_question_id(full_text)

        # Try to find question text (first non-empty cell or line with question mark)
        question_text = full_text.strip()
        for row in table_data:
            for cell in row:
                if cell and '?' in cell:
                    question_text = cell.strip()
                    break

        # Determine question type from text
        qtype = "unknown"
        text_lower = full_text.lower()
        if 'single select' in text_lower:
            qtype = "single"
        elif 'multi select' in text_lower:
            qtype = "multi"
        elif 'open-end' in text_lower or 'open end' in text_lower:
            qtype = "open"

        # Extract display logic
        display_logic = ""
        display_match = re.search(r'DISPLAY ONLY IF (.+?)(?:\n|$)', full_text, re.IGNORECASE)
        if display_match:
            display_logic = display_match.group(1).strip()

        # Extract additional notes (like "Soft Quota", "Terminate after", etc.)
        additional_notes = []
        for line in full_text.split('\n'):
            if 'Soft Quota' in line or 'Monitor' in line:
                additional_notes.append(line.strip())
            elif 'Terminate after' in line:
                additional_notes.append(line.strip())

        # Try to extract options from nested tables (fallback when OpenAI is not available)
        options_from_nested = []
        matrix_data = None
        matrix = block.get("content", [])
        nested_tables_map = block.get("nested_tables", {})
        nrows = len(matrix)
        ncols = max((len(r) for r in matrix), default=0)

        # Case A: single column with 2 rows - often question in row0 and options in row1 (possibly in nested table)
        if ncols == 1 and nrows >= 2:
            # Check if row1 has a nested table with options
            nested_key = "1,0"  # row1, col0
            if nested_key in nested_tables_map:
                # Extract options from nested table in row1, col0
                for nested_table in nested_tables_map[nested_key]:
                    # Check if this is a matrix (multi-column table with header row)
                    if len(nested_table) > 0:
                        first_row_cols = len(nested_table[0])

                        # If nested table has more than 2 columns, it's likely a matrix/grid
                        if first_row_cols > 2:
                            # Extract header row as columns (skip first 2 columns which are usually empty or row numbers)
                            col_items = []
                            header_row = nested_table[0]
                            col_counter = 1
                            for col_idx in range(2, len(header_row)):
                                col_text = header_row[col_idx].strip()
                                if col_text:
                                    # Extract scale value (e.g., "1" from "Unimportant to me\n1")
                                    lines = col_text.split('\n')
                                    if len(lines) > 1 and lines[-1].strip().isdigit():
                                        # Multi-line: label on first line, value on last line
                                        col_label = lines[0].strip()
                                        col_value = lines[-1].strip()
                                    elif col_text.isdigit():
                                        # Just a number - use it as both label and value
                                        col_label = col_text
                                        col_value = col_text
                                    else:
                                        # Text label - use counter as value
                                        col_label = col_text
                                        col_value = str(col_counter)

                                    col_items.append({
                                        "id": f"c{col_counter}",
                                        "label": col_label,
                                        "value": col_value
                                    })
                                    col_counter += 1

                            # Extract data rows as row items (skip header row)
                            row_items = []
                            for row_idx in range(1, len(nested_table)):
                                nrow = nested_table[row_idx]
                                if len(nrow) >= 2:
                                    row_num = nrow[0].strip()
                                    row_text = nrow[1].strip()
                                    if row_text:  # Skip empty rows
                                        row_items.append({
                                            "id": f"r{row_num}" if row_num.isdigit() else f"r{row_idx}",
                                            "label": row_text
                                        })

                            # Create matrix data
                            if col_items and row_items:
                                matrix_data = {
                                    "col_items": col_items,
                                    "row_items": row_items
                                }
                                qtype = "matrix"
                        else:
                            # Simple 2-column table: option number and option text
                            for nrow in nested_table:
                                if len(nrow) >= 2:
                                    opt_id = nrow[0].strip()
                                    opt_text = nrow[1].strip()
                                    if opt_text:  # Skip empty rows
                                        terminate = bool(TERMINATE_RE.search(opt_text))
                                        options_from_nested.append({
                                            "id": opt_id or f"opt{len(options_from_nested)+1}",
                                            "label": opt_text,
                                            "raw": opt_text,
                                            "terminate": terminate
                                        })

        # Create question object with ALL data INCLUDING nested tables
        out.append({
            "question_id": question_id,
            "source": "table",
            "question_text": question_text,
            "question_type": qtype,
            "options": options_from_nested,  # Use extracted options from nested table
            "matrix": matrix_data,  # Matrix data if this is a grid question
            "display_logic": display_logic,
            "additional_notes": additional_notes,
            "full_text": full_text,
            "table_data": table_data,
            "nested_tables": nested_tables,  # INCLUDE nested tables for OpenAI
            "raw_meta": {"block_type": "table", "meta": block_meta, "has_nested_table": len(options_from_nested) > 0 or matrix_data is not None}
        })

        return out

    return out


# ==================== JSON TO XML CONVERSION ====================

def json_to_decipher_xml(questions: List[Dict[str, Any]], use_vector_logic: bool = True) -> str:
    """
    Convert JSON questions to Decipher XML format.

    Args:
        questions: List of question dictionaries from JSON output
        use_vector_logic: Whether to use vector logic for terminate conditions (default: True)

    Returns:
        XML string in Decipher format
    """
    xml_parts = []

    # Add XML header with survey attributes
    xml_parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    xml_parts.append('<survey xmlns:builder="http://decipherinc.com/builder" xmlns:ss="http://decipherinc.com/ss" xmlns:html="http://decipherinc.com/html" xmlns:atm1d="http://decipherinc.com/atm1d" alt="PROJECT NAME" autosave="0" builder:wizardCompleted="1" builderCompatible="1" compat="153" delphi="1" extraVariables="source,record,decLang,list,userAgent" fir="on" html:showNumber="0" mobile="compat" mobileDevices="smartphone,tablet,desktop" name="PROJECT NAME" secure="1" setup="term,decLang,quota,time" ss:disableBackButton="1" ss:enableNavigation="1" ss:hideProgressBar="0" state="testing">')
    xml_parts.append('')

    # Add sample sources
    xml_parts.append('<samplesources default="0">')
    xml_parts.append('  <samplesource list="0">')
    xml_parts.append('    <title>Open Survey</title>')
    xml_parts.append('    <invalid>You are missing information in the URL. Please verify the URL with the original invite.</invalid>')
    xml_parts.append('    <completed>It seems you have already entered this survey.</completed>')
    xml_parts.append('    <exit cond="terminated">Thank you for taking our survey.</exit>')
    xml_parts.append('    <exit cond="qualified">Thank you for taking our survey. Your efforts are greatly appreciated!</exit>')
    xml_parts.append('    <exit cond="overquota">Thank you for taking our survey.</exit>')
    xml_parts.append('  </samplesource>')
    xml_parts.append('</samplesources>')
    xml_parts.append('<suspend/>')
    xml_parts.append('')

    # Add resource labels
    xml_parts.append('<res label="AllDone"><b><i>Click the Continue&amp;nbsp;&gt;&gt; button to proceed.</i></b></res>')
    xml_parts.append('<res label="hInst_HL" translateable="0">Hidden In Live.</res>')
    xml_parts.append('<res label="hInst_S">Please select one.</res>')
    xml_parts.append('<res label="hInst_M">Please select all that apply.</res>')
    xml_parts.append('<res label="hInst_G">Please select one in each row.</res>')
    xml_parts.append('<res label="hInst_O">Please be as specific as possible.</res>')
    xml_parts.append('<res label="hInst_N">Please enter a whole number.</res>')
    xml_parts.append('<res label="hInst_R">You may <b>click-to-rank</b> or <b>drag-and-drop</b> to assign ranking.</res>')
    xml_parts.append('<suspend/>')
    xml_parts.append('')

    # Add device type question
    xml_parts.append('<radio label="hDevicetype" where="survey,report">')
    xml_parts.append('  <title>Device type</title>')
    xml_parts.append('  <comment>${res.hInst_S}</comment>')
    xml_parts.append('  <row label="r1" value="1">mobile</row>')
    xml_parts.append('  <row label="r2" value="2">pc or laptop</row>')
    xml_parts.append('</radio>')
    xml_parts.append('<suspend/>')
    xml_parts.append('')

    # Process each question
    for q in questions:
        xml_parts.append(convert_question_to_xml(q, use_vector_logic=use_vector_logic))
        xml_parts.append('<suspend/>')
        xml_parts.append('')

    # Close survey tag
    xml_parts.append('</survey>')

    return '\n'.join(xml_parts)


def convert_question_to_xml(q: Dict[str, Any], use_vector_logic: bool = True) -> str:
    """
    Convert a single question dictionary to XML format.

    Args:
        q: Question dictionary
        use_vector_logic: Whether to use vector logic for terminate conditions (default: True)

    Returns:
        XML string for the question
    """
    qid = q.get('question_id', 'Q1')
    qtext = q.get('question_text', '')
    qtype = q.get('question_type', 'unknown')
    options = q.get('options', [])
    matrix = q.get('matrix')
    numeric_range = q.get('numeric_range')
    numeric_format = q.get('numeric_format')
    post_text = q.get('post_text')
    autosum_comment = q.get('autosum_comment')

    # Add comment with question ID
    xml_parts = [f'<!-- {qid} -->']

    # Determine question tag type
    if qtype == 'numeric':
        tag_type = 'number'
    elif qtype == 'multi':
        tag_type = 'checkbox'
    elif qtype == 'single':
        tag_type = 'radio'
    elif qtype == 'open':
        if 'number' in qtext.lower() or 'how many' in qtext.lower():
            tag_type = 'number'
        else:
            tag_type = 'text'
    else:
        tag_type = 'radio'  # default

    # Check if it's a matrix question
    is_matrix = matrix is not None and matrix.get('col_items')

    # Build opening tag with attributes
    attrs = f'label="{qid}"'

    if tag_type in ['radio', 'checkbox']:
        if is_matrix:
            # Matrix attributes
            attrs += ' atm1d:showInput="0" uses="atm1d.11"'
            attrs += ' xmlns:cardsort="cardsort"'
            attrs += ' cardsort:bucketCSS="width:13%;background:#D3D3D3;color:#333;overflow:hidden;"'
            attrs += ' cardsort:bucketsPerRow="8"'
            attrs += ' cardsort:cardCSS="width:${300 if hDevicetype.r1 else 700}px !important;"'
            attrs += ' cardsort:completionHTML="${res.AllDone}"'
            attrs += ' cardsort:displayCounter="0"'
            attrs += ' cardsort:themeFile="cardsort.css"'
            attrs += ' uses="cardsort.8"'
        else:
            # Standard radio/checkbox attributes
            attrs += ' atm1d:showInput="0" uses="atm1d.11"'

    if tag_type == 'number':
        # Determine size and range from numeric_range if available
        if numeric_range:
            min_val = numeric_range.get('min', 0)
            max_val = numeric_range.get('max', 10)
            # Determine size based on max value
            # Based on analysis of 49 examples: size=3 is the most common default
            # size=2 for very small ranges (< 100), size=4 for large ranges (>= 1000)
            if max_val < 100 and max_val < 60:
                # Small ranges like 1-24, 1-53 use size=2
                size = 2
            elif max_val >= 1000:
                # Large ranges like 0-1440, 0-9999 use size=4
                size = 4
            else:
                # Default to size=3 for most cases (0-99, 0-100, 0-999)
                size = 3
            attrs += f' optional="0" size="{size}" verify="range({min_val},{max_val})"'
        else:
            attrs += ' optional="0" size="3" verify="range(0,10)"'

        # Add percent-specific attributes
        if numeric_format == 'percent_autosum' or (numeric_format == 'percent' and options and len(options) > 1):
            # Autosum percentage question - ALWAYS use "autosum.5" (Decipher convention)
            attrs += f' amount="100" uses="autosum.5" ss:postText="%"'
        elif numeric_format == 'percent' or post_text == '%':
            attrs += ' ss:postText="%"'
        elif post_text:
            attrs += f' ss:postText="{post_text}"'

    xml_parts.append(f'<{tag_type} {attrs}>')

    # Add title
    xml_parts.append(f'  <title><![CDATA[{qtext}]]></title>')

    # Add comment based on question type
    if tag_type == 'radio':
        if is_matrix:
            xml_parts.append('  <comment>${res.hInst_G}</comment>')
        else:
            xml_parts.append('  <comment>${res.hInst_S}</comment>')
    elif tag_type == 'checkbox':
        xml_parts.append('  <comment>${res.hInst_M}</comment>')
    elif tag_type == 'number':
        # Use autosum comment if available, otherwise default comment
        if autosum_comment:
            xml_parts.append(f'  <comment>{autosum_comment}</comment>')
        elif numeric_format == 'percent_autosum':
            xml_parts.append('  <comment>(total of all rows combined must sum to 100%)</comment>')
        elif options and len(options) > 1:
            xml_parts.append('  <comment>Please enter a whole number for each row.</comment>')
        else:
            xml_parts.append('  <comment>Please enter a whole number.</comment>')
    elif tag_type == 'text':
        xml_parts.append('  <comment>${res.hInst_O}</comment>')

    # Collect terminate rows for vector logic
    terminate_rows = []

    # Add rows - for matrix questions use row_items, for regular questions use options
    if is_matrix and matrix.get('row_items'):
        # Matrix question - add rows from matrix.row_items
        for i, row_item in enumerate(matrix['row_items'], 1):
            row_id = row_item.get('id', f'r{i}')
            row_label_text = row_item.get('label', '')

            # Create row label (ensure it starts with 'r')
            if not row_id.lower().startswith('r'):
                row_label = f'r{i}'
            else:
                row_label = row_id.lower()

            xml_parts.append(f'  <row label="{row_label}"><![CDATA[{row_label_text}]]></row>')

    elif options:
        # Regular question - add rows from options
        for i, opt in enumerate(options, 1):
            opt_id = opt.get('id', f'r{i}')
            opt_label = opt.get('label', '')
            opt_terminate = opt.get('terminate', False)

            # Create row label (ensure it starts with 'r')
            if not opt_id.startswith('r'):
                row_label = f'r{i}'
            else:
                row_label = opt_id

            # Add value attribute for non-matrix and non-numeric questions
            if tag_type == 'number':
                # Numeric questions don't need value attribute
                row_attrs = f'label="{row_label}"'
            elif not is_matrix:
                row_attrs = f'label="{row_label}" value="{i}"'
            else:
                row_attrs = f'label="{row_label}"'

            xml_parts.append(f'  <row {row_attrs}><![CDATA[{opt_label}]]></row>')

            # Collect terminate rows
            if opt_terminate:
                terminate_rows.append(row_label)
    elif tag_type == 'number' and not options:
        # Numeric question with no options - add a single row
        xml_parts.append(f'  <row label="r1"></row>')

    # Add matrix columns if present
    if is_matrix and matrix.get('col_items'):
        for i, col in enumerate(matrix['col_items'], 1):
            col_label = col.get('label', '')
            xml_parts.append(f'  <col label="c{i}" value="{i}"><![CDATA[{col_label}]]></col>')

    # Close tag
    xml_parts.append(f'</{tag_type}>')

    # Add terminate conditions
    # For numeric questions, check for [CLOSE IF < X] or [TERM] patterns in question text or options
    if tag_type == 'number':
        # Check question text and all option labels for terminate conditions
        all_text = qtext
        if options:
            all_text += " " + " ".join([opt.get('label', '') for opt in options])

        # Look for patterns like "[CLOSE IF < 3]", "[TERM]", "term at S2"
        close_if_match = re.search(r'\[CLOSE IF\s*([<>]=?)\s*(\d+)\]', all_text, re.IGNORECASE)
        if close_if_match:
            operator_symbol = close_if_match.group(1)
            value = close_if_match.group(2)
            # Convert operator symbols to Decipher syntax
            operator_map = {
                '<': 'lt',
                '>': 'gt',
                '<=': 'le',
                '>=': 'ge',
                '=': 'eq'
            }
            operator = operator_map.get(operator_symbol, operator_symbol)
            xml_parts.append(f'<term label="Term{qid}" cond="{qid}.r1.val {operator} {value}">term at {qid}</term>')
        elif '[TERM]' in all_text.upper() or 'TERMINATE' in all_text.upper():
            # Generic terminate condition
            xml_parts.append(f'<term label="Term{qid}">term at {qid}</term>')

    # Add terminate conditions using vector logic for radio/checkbox questions
    if terminate_rows:
        if use_vector_logic and len(terminate_rows) > 1:
            # Use vector logic for multiple terminate conditions
            # Format: cond="Q1A[r1,r2,r3,r4,r5]"
            rows_str = ','.join(terminate_rows)
            xml_parts.append(f'<term label="term{qid}" cond="{qid}[{rows_str}]"/>')
        else:
            # Use individual conditions for single terminate or when vector logic is disabled
            for row_label in terminate_rows:
                xml_parts.append(f'<term label="term{qid}{row_label}" cond="{qid}.{row_label}"/>')

    return '\n'.join(xml_parts)


def apply_xml_post_processing(xml_content: str) -> str:
    """
    Apply ALL XML post-processing transformations from v2_xml_post_processor.py

    Args:
        xml_content: Raw XML content

    Returns:
        Post-processed XML content
    """
    # Try to import ALL post-processor functions
    try:
        from document_converter.v2_xml_post_processor import (
            v2_inject_mandatory_rules,
            v2_inject_missing_row_values,
            v2_inject_missing_scale_rows,
            v2_inject_piped_rows_and_replace_cdata,
            v2_inject_additional_comments,
            v2_fix_non_alphanumeric_labels,
            v2_remove_label_from_titles,
            v2_fix_question_labels,
            v2_normalize_term_labels,
            v2_uniquify_intro_labels,
            v2_add_standard_comments_after_title,
            v2_add_standard_comments_if_upper,
            v2_replace_comments_with_standard,
            v2_remove_shuffle_if_no_randomize,
            v2_clean_randomise_comments_and_fix_buckets,
            v2_replace_select_with_conditional,
            v2_fix_select_attrs,
            v2_convert_radio_to_select,
            v2_convert_checkbox_to_radio,
            v2_convert_checkbox_to_select,
            v2_remove_duplicate_attributes,
            v2_add_shuffle_rows,
            v2_add_number_rows,
            v2_fix_shuffle_rows_rotate,
            v2_expand_all_cond_ranges,
            v2_expand_generic_cond_ranges,
            v2_final_touch,
            v2_finalize_xml_output,
            v2_format_conditional_logic,
            v2_validate_loop_logic,
        )

        # Apply transformations in logical order
        # Phase 1: Inject mandatory attributes and missing elements
        xml_content = v2_inject_mandatory_rules(xml_content)
        xml_content = v2_inject_missing_row_values(xml_content)
        xml_content = v2_inject_missing_scale_rows(xml_content)
        xml_content = v2_inject_piped_rows_and_replace_cdata(xml_content)
        xml_content = v2_add_number_rows(xml_content)

        # Phase 2: Fix labels and normalize
        xml_content = v2_fix_non_alphanumeric_labels(xml_content)
        xml_content = v2_remove_label_from_titles(xml_content)
        xml_content = v2_fix_question_labels(xml_content)
        xml_content = v2_normalize_term_labels(xml_content)
        xml_content = v2_uniquify_intro_labels(xml_content)

        # Phase 3: Handle comments
        xml_content = v2_inject_additional_comments(xml_content)
        xml_content = v2_add_standard_comments_after_title(xml_content)
        xml_content = v2_add_standard_comments_if_upper(xml_content)
        xml_content = v2_replace_comments_with_standard(xml_content)
        xml_content = v2_clean_randomise_comments_and_fix_buckets(xml_content)

        # Phase 4: Handle shuffle and randomization
        xml_content = v2_remove_shuffle_if_no_randomize(xml_content)
        xml_content = v2_add_shuffle_rows(xml_content)
        xml_content = v2_fix_shuffle_rows_rotate(xml_content)

        # Phase 5: Convert and fix tag types
        xml_content = v2_replace_select_with_conditional(xml_content)
        xml_content = v2_convert_checkbox_to_radio(xml_content)  # Convert single-select checkboxes to radio
        xml_content = v2_convert_checkbox_to_select(xml_content)  # Convert ranking checkboxes to select
        xml_content = v2_convert_radio_to_select(xml_content)
        xml_content = v2_fix_select_attrs(xml_content)

        # Phase 6: Expand conditions
        xml_content = v2_expand_all_cond_ranges(xml_content)
        xml_content = v2_expand_generic_cond_ranges(xml_content)

        # Phase 7: Final cleanup and formatting
        xml_content = v2_remove_duplicate_attributes(xml_content)
        xml_content = v2_format_conditional_logic(xml_content)
        xml_content = v2_validate_loop_logic(xml_content)
        xml_content = v2_final_touch(xml_content)
        xml_content = v2_finalize_xml_output(xml_content)

        print("✅ Applied ALL 29 XML post-processing transformations (v2)")
    except ImportError as e:
        print(f"⚠️  v2_xml_post_processor not found - skipping post-processing: {e}")
    except Exception as e:
        print(f"⚠️  Error during post-processing: {e}")
        import traceback
        traceback.print_exc()

    return xml_content


# ==================== MAIN PIPELINE FUNCTION ====================

def docx_improved_run_pipeline_through_openai(
    file_path: str,
    model: str = "gpt-4o-mini",
    use_vector_logic: bool = True,
    apply_post_processing: bool = True,  # ✅ true by default
) -> str:
    """
    Main pipeline function that processes a DOCX file and returns XML output.
    This function is designed to be called from document_processor.py

    Args:
        file_path: Path to the DOCX file
        model: OpenAI model to use (default: gpt-4o-mini)
        use_vector_logic: Whether to use vector logic for terminate conditions
        apply_post_processing: Whether to apply XML post-processing (default: True)

    Returns:
        XML string output (Decipher format)
    """
    try:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Input DOCX not found: {file_path}")

        print(f"📄 Processing DOCX file: {file_path}")

        # ---------- DOCX → BLOCKS (aligned with main()) ----------
        blocks = extract_blocks_from_docx(file_path)
        print(f"Extracted {len(blocks)} blocks from DOCX (paras+tables).")

        # Merge question paragraphs with their following option tables
        blocks = merge_question_paragraphs_with_tables(blocks)
        print(f"After merging: {len(blocks)} blocks.")

        # Debug: show merged block types
        block_types: Dict[str, int] = {}
        for b in blocks:
            bt = b.get("type", "unknown")
            block_types[bt] = block_types.get(bt, 0) + 1
        print(f"   Merged block types: {block_types}")

        # ---------- BLOCKS → QUESTION JSON (aligned with main()) ----------
        interim_results: List[Dict[str, Any]] = []

        for idx, block in enumerate(blocks):
            print(f"\nProcessing block {idx+1}/{len(blocks)} (type={block.get('type')})")
            block.setdefault("meta", {})

            # Try OpenAI first (this is the OpenAI-based pipeline)
            parsed = call_openai_for_block(block, model=model)

            # For paragraphs with question IDs, verify OpenAI extracted the ID correctly
            if block.get("type") == "paragraph" and parsed:
                txt = block.get("content", "").strip()
                expected_id = extract_question_id(txt)
                if expected_id:
                    openai_extracted_correctly = any(
                        p.get("question_id") == expected_id for p in parsed
                    )
                    if not openai_extracted_correctly:
                        print(
                            f" OpenAI didn't extract question ID {expected_id} correctly — using local parser."
                        )
                        parsed = local_heuristic_parse(block)

            if parsed:
                print(f" OpenAI returned {len(parsed)} object(s)")
                for p in parsed:
                    qid = p.get("question_id", "NO_ID")
                    qtext = (p.get("question_text") or "")
                    if len(qtext) > 60:
                        qtext = qtext[:60] + "..."
                    print(f"   - {qid}: {qtext}")
            else:
                print(" OpenAI not used/failed — using local heuristic parse.")
                parsed = local_heuristic_parse(block)
                print(f" Local parser returned {len(parsed)} object(s)")
                for p in parsed:
                    qid = p.get("question_id", "NO_ID")
                    qtext = (p.get("question_text") or "")
                    if len(qtext) > 60:
                        qtext = qtext[:60] + "..."
                    print(f"   - {qid}: {qtext}")

            # Tag block index and preserve raw_meta
            for p in parsed:
                rm = p.get("raw_meta", {})
                if isinstance(rm, dict):
                    rm.setdefault("block_index", idx)
                    p["raw_meta"] = rm
                interim_results.append(p)

        # ---------- NORMALIZE QUESTIONS (no filtering/deduplication) ----------
        final_questions: List[Dict[str, Any]] = []
        q_counter = 1
        for rec in interim_results:
            # Normalize question ID to uppercase first
            if rec.get("question_id"):
                rec["question_id"] = rec["question_id"].upper()

            # Only assign question_id if not already set
            if not rec.get("question_id"):
                rec["question_id"] = f"Q{q_counter}"
            q_counter += 1

            # Normalize fields (same as in main())
            rec.setdefault("source", "table")
            rec.setdefault("question_type", rec.get("question_type", "unknown"))
            rec.setdefault("options", rec.get("options", []) or [])
            rec.setdefault("matrix", rec.get("matrix", None))
            rec.setdefault("display_logic", rec.get("display_logic", "") or "")

            final_questions.append(rec)

        print(f"\n✅ Extracted {len(final_questions)} questions from DOCX")

        # ---------- QUESTION JSON → XML (json_to_decipher_xml + post-processing) ----------
        xml_content = json_to_decipher_xml(
            final_questions,
            use_vector_logic=use_vector_logic,
        )

        if apply_post_processing:
            xml_content = apply_xml_post_processing(xml_content)

        return xml_content

    except Exception as e:
        raise Exception(f"Error in docx_improved pipeline: {str(e)}")


