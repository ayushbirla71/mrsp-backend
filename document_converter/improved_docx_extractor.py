"""
Improved DOCX Extractor - Handles complex survey formats including:
1. Grid questions spread across multiple paragraphs
2. Options with embedded codes (e.g., "Extremely Likely	1")
3. Scale headers in paragraphs (e.g., "MORE LIKELY		NO DIFF	LESS LIKELY")
"""

import re
from docx import Document
from typing import List, Dict, Any, Tuple


def detect_scale_header(text: str) -> bool:
    """
    Detect if a paragraph is a scale header (e.g., "MORE LIKELY		NO DIFF	LESS LIKELY")
    Should NOT match questions with embedded codes like "8. Polio immunization	1	2	3	4	5"
    """
    # Check for multiple tab-separated uppercase words
    if '\t' in text:
        parts = [p.strip() for p in text.split('\t') if p.strip()]
        # If we have 3+ parts and most are uppercase, it's likely a scale header
        if len(parts) >= 3:
            # Exclude if it starts with a question number
            if re.match(r'^\d+\.', text):
                return False

            uppercase_count = sum(1 for p in parts if p.isupper() or p.upper() == p)
            if uppercase_count >= len(parts) * 0.6:  # 60% uppercase
                return True
    return False


def detect_scale_points(text: str) -> bool:
    """
    Detect if a paragraph contains scale points (e.g., "Strng	Smwht	UNSURE	DIFF	Smwht	Strng")
    """
    if '\t' in text:
        parts = [p.strip() for p in text.split('\t') if p.strip()]
        # If we have 3+ short parts (scale abbreviations), it's likely scale points
        if len(parts) >= 3:
            avg_length = sum(len(p) for p in parts) / len(parts)
            if avg_length < 15:  # Short abbreviations
                return True
    return False


def detect_embedded_scale(text: str) -> Tuple[bool, str]:
    """
    Detect if a question has an embedded scale at the end.
    Examples:
        "8. Polio immunization	1	2	3	4	5" -> (True, "1	2	3	4	5")
        "20. A candidate...	1	2	3	4	5	6" -> (True, "1	2	3	4	5	6")
    Returns: (has_scale, scale_pattern)
    """
    # Look for tab-separated numbers at the end
    if '\t' in text:
        parts = [p.strip() for p in text.split('\t')]

        # Find consecutive digits from the end
        digit_parts = []
        for p in reversed(parts):
            if p.isdigit():
                digit_parts.insert(0, p)
            else:
                break

        # Check if we have 3+ consecutive digits that are sequential
        if len(digit_parts) >= 3:
            try:
                numbers = [int(p) for p in digit_parts]
                # Check if sequential (1,2,3,4,5 or similar)
                if numbers == list(range(numbers[0], numbers[0] + len(numbers))):
                    scale_pattern = '\t'.join(digit_parts)
                    return (True, scale_pattern)
            except:
                pass
    return (False, "")


def detect_numeric_input_field(text: str) -> bool:
    """
    Detect if a line contains a numeric input field pattern.
    Examples:
        "Generalized MG (gMG)		|_|_|_|" -> True
        "Office-based practice					|_|_|_|%" -> True
        "Direct patient care or clinical practice			|_|_|_|%" -> True
    Returns: True if numeric input field detected
    """
    # Look for |_|_|_| pattern (with or without % at the end)
    if '|_|' in text or '[___]' in text or '____' in text:
        return True
    return False


def split_option_with_code(text: str) -> Tuple[str, str]:
    """
    Split option text from code.
    Examples:
        "Extremely Likely	1" -> ("Extremely Likely", "1")
        "Male	1" -> ("Male", "1")
        "Yes (CONTINUE)" -> ("Yes (CONTINUE)", "")
    """
    # Check for tab-separated code
    if '\t' in text:
        parts = text.rsplit('\t', 1)
        if len(parts) == 2 and parts[1].strip().isdigit():
            return (parts[0].strip(), parts[1].strip())

    # Check for space-separated code at end
    match = re.match(r'^(.+?)\s+(\d+)$', text.strip())
    if match:
        return (match.group(1).strip(), match.group(2).strip())

    return (text.strip(), "")


def is_instruction(text: str) -> bool:
    """
    Check if text is an instruction (RANDOMIZE, ROTATE, DISPLAY, etc.)
    """
    instruction_keywords = [
        'RANDOMIZE', 'ROTATE', 'DISPLAY', 'QUOTA', 'SCREEN OUT',
        'TERMINATE SURVEY', 'RED =', 'CONDITION:', 'SKIP', 'SHOW IF',
        'HIDE IF', 'PIPE', 'ANCHOR', 'FIX', 'END RANDOMIZATION'
    ]

    text_upper = text.upper()

    # Check for instruction keywords
    if any(keyword in text_upper for keyword in instruction_keywords):
        return True

    # Check for meta instructions like (Select one), (Multi Select), etc.
    if re.match(r'^\([^)]+\)\s*$', text):
        return True

    # Check for Column: or Row: labels
    if re.match(r'^(Column|Row):\s*$', text, re.I):
        return True

    return False


def detect_instruction_type(text: str) -> str:
    """
    Detect the type of instruction
    """
    text_upper = text.upper()

    if 'RANDOMIZE' in text_upper:
        return 'randomize'
    elif 'ROTATE' in text_upper:
        return 'rotate'
    elif 'DISPLAY' in text_upper or 'SHOW IF' in text_upper:
        return 'display_logic'
    elif 'QUOTA' in text_upper:
        return 'quota'
    elif 'TERMINATE' in text_upper or 'SCREEN OUT' in text_upper:
        return 'terminate'
    elif re.match(r'^\(.*SELECT.*\)', text, re.I):
        return 'select_type'
    elif re.match(r'^(Column|Row):', text, re.I):
        return 'grid_label'
    else:
        return 'other'


def extract_improved_blocks_from_docx(path: str) -> List[Dict[str, Any]]:
    """
    Extract blocks from DOCX with improved handling for:
    1. Grid questions (scale headers + scale points + multiple questions)
    2. Options with embedded codes
    3. Tab-separated content
    4. Tables with scale headers
    5. Questions ending with "?" (without Q1, Q2 numbering)
    6. Instructions (RANDOMIZE, ROTATE, DISPLAY, etc.)
    """
    doc = Document(path)
    blocks = []

    i = 0
    while i < len(doc.paragraphs):
        para = doc.paragraphs[i]
        text = para.text.strip()

        if not text:
            i += 1
            continue

        # Check for instruction paragraphs (RANDOMIZE, ROTATE, etc.)
        if is_instruction(text):
            blocks.append({
                "type": "instruction",
                "content": text,
                "meta": {
                    "instruction_type": detect_instruction_type(text)
                }
            })
            i += 1
            continue

        # Check if this paragraph is followed by "Column:" or "Row:" - indicates a grid question
        # Also check for "(Multi Select)" or "(Single select grid)" which often precede grid questions
        if i + 1 < len(doc.paragraphs):
            next_text = doc.paragraphs[i + 1].text.strip()
            next_next_text = doc.paragraphs[i + 2].text.strip() if i + 2 < len(doc.paragraphs) else ""

            # Check if next or next-next paragraph is Column:/Row:
            is_grid = False
            start_offset = 1

            if re.match(r'^(Column|Row):\s*$', next_text, re.I):
                is_grid = True
                start_offset = 1
            elif re.match(r'^\((Multi Select|Single select grid|Multi select grid)\)', next_text, re.I) and re.match(r'^(Column|Row):\s*$', next_next_text, re.I):
                is_grid = True
                start_offset = 2

            if is_grid:
                # This is a grid question
                question_text = text
                columns = []
                rows = []
                instructions = []

                # Capture instruction if present
                if start_offset == 2:
                    instructions.append(next_text)

                j = i + start_offset
                current_section = None  # 'column' or 'row'
                column_items = []  # Temporary storage for items before we know if they're columns or rows

                while j < len(doc.paragraphs):
                    grid_text = doc.paragraphs[j].text.strip()

                    if not grid_text:
                        j += 1
                        continue

                    # Check for section markers (with or without colon)
                    if re.match(r'^Column:?\s*$', grid_text, re.I):
                        current_section = 'column'
                        j += 1
                        continue
                    elif re.match(r'^Row:?\s*$', grid_text, re.I):
                        # When we hit "Row:", move all column_items to columns
                        columns.extend(column_items)
                        column_items = []
                        current_section = 'row'
                        j += 1
                        continue

                    # Check for instructions/conditions at the end of grid
                    if grid_text.startswith('Terminate') or grid_text.startswith('For merchants'):
                        instructions.append(grid_text)
                        j += 1
                        continue

                    # Stop if we hit a conditional question (new question with condition)
                    if '[Condition' in grid_text:
                        break

                    # Stop if we hit another question
                    if grid_text.endswith('?') and j > i + 2:
                        break
                    if re.match(r'^\d+\.', grid_text) or re.match(r'^[A-Z]\d*\.', grid_text):
                        break

                    # Stop if we hit a paragraph that looks like a new question
                    # (starts with question words and is reasonably long)
                    if len(grid_text) > 30 and re.match(r'^(Which|What|How|Why|When|Where|Who|Please|Would|Do|Does|Are|Is)\s+', grid_text, re.I):
                        break

                    # Add to appropriate section
                    if current_section == 'column':
                        column_items.append(grid_text)
                    elif current_section == 'row':
                        rows.append(grid_text)
                    else:
                        # No section set yet
                        column_items.append(grid_text)

                    j += 1

                # If we never hit "Row:", try to intelligently split columns and rows
                if not rows and column_items:
                    # Better heuristic:
                    # 1. Items starting with "-" or numbers/percentages are likely columns
                    # 2. Scale items (1=, 2=, etc.) are columns
                    # 3. Once we see a non-scale, non-dash item, everything after is rows

                    found_first_row = False
                    for item in column_items:
                        # Check if item looks like a column option
                        is_scale_item = re.match(r'^\d+\s*=', item)  # Scale like "1 = Strongly disagree"
                        is_dash_item = item.startswith('-')  # Starts with dash
                        is_percentage = re.match(r'^\d+%?$', item) or re.match(r'^\d+-\d+%?$', item)  # Percentage
                        is_na_option = re.match(r'^(Not applicable|N/?A|Don\'t know|Prefer not to say|None)', item, re.I)  # N/A options

                        # Check if this is a column (scale item, dash item, percentage, or N/A option)
                        is_column = is_scale_item or is_dash_item or is_percentage or is_na_option

                        # Once we find the first non-column item, everything after is a row
                        if not found_first_row and not is_column:
                            found_first_row = True

                        if found_first_row:
                            rows.append(item)
                        else:
                            columns.append(item)

                blocks.append({
                    "type": "grid_question",
                    "question_text": question_text,
                    "columns": columns,
                    "rows": rows,
                    "instructions": instructions,
                    "meta": {
                        "column_count": len(columns),
                        "row_count": len(rows)
                    }
                })
                i = j
                continue

        # Check if this is a scale header (potential grid question)
        if detect_scale_header(text):
            # This might be a grid question - collect scale info and following questions
            scale_header = text
            scale_points = None
            grid_questions = []
            
            # Check next paragraph for scale points
            if i + 1 < len(doc.paragraphs):
                next_text = doc.paragraphs[i + 1].text.strip()
                if detect_scale_points(next_text):
                    scale_points = next_text
                    i += 1  # Skip scale points paragraph
            
            # Collect following questions until we hit a non-question
            j = i + 1
            while j < len(doc.paragraphs):
                q_text = doc.paragraphs[j].text.strip()
                
                # Skip empty or instruction paragraphs
                if not q_text or q_text.upper() in ['RANDOMIZE', 'END RANDOMIZATION', 'ROTATE']:
                    j += 1
                    continue
                
                # Check if this looks like a question (has question number)
                if re.match(r'^\d+\.', q_text) or re.match(r'^[QS]\d+\.', q_text, re.I):
                    grid_questions.append(q_text)
                    j += 1
                else:
                    break
            
            # If we found grid questions, create a grid block
            if grid_questions:
                blocks.append({
                    "type": "grid_question",
                    "scale_header": scale_header,
                    "scale_points": scale_points,
                    "questions": grid_questions,
                    "meta": {
                        "question_count": len(grid_questions)
                    }
                })
                i = j
                continue
        
        # Check if this is a question with embedded scale (potential grid question)
        has_scale, scale_pattern = detect_embedded_scale(text)
        if has_scale and re.match(r'^\d+\.', text):
            # This might be part of a grid - collect consecutive questions with same scale
            grid_questions = [text]
            current_scale = scale_pattern

            j = i + 1
            while j < len(doc.paragraphs):
                next_text = doc.paragraphs[j].text.strip()

                # Skip empty or instruction paragraphs
                if not next_text or next_text.upper() in ['RANDOMIZE', 'END RANDOMIZATION', 'ROTATE']:
                    j += 1
                    continue

                # Check if next question has same scale pattern
                next_has_scale, next_scale = detect_embedded_scale(next_text)
                if next_has_scale and next_scale == current_scale and re.match(r'^\d+\.', next_text):
                    grid_questions.append(next_text)
                    j += 1
                else:
                    break

            # If we found multiple questions with same scale, create grid block
            if len(grid_questions) >= 2:
                blocks.append({
                    "type": "grid_question",
                    "scale_header": None,
                    "scale_points": scale_pattern,
                    "questions": grid_questions,
                    "meta": {
                        "question_count": len(grid_questions),
                        "embedded_scale": True
                    }
                })
                i = j
                continue
            # Otherwise, treat as single question (fall through to regular question handling)

        # Check if this is a numeric question with RANGE specification
        # Look ahead for RANGE pattern in next few paragraphs
        if re.match(r'^\d+\.', text) or re.match(r'^[A-Z]\d*\.', text):
            # Check next few paragraphs for RANGE specification
            has_range = False
            range_text = ""
            numeric_rows = []

            for look_ahead in range(1, min(10, len(doc.paragraphs) - i)):
                next_para = doc.paragraphs[i + look_ahead].text.strip()

                # Check for RANGE pattern
                if re.search(r'RANGE:\s*\d+\s*-\s*\d+', next_para, re.I):
                    has_range = True
                    range_text = next_para

                    # Now collect numeric input rows
                    j = i + look_ahead + 1
                    while j < len(doc.paragraphs):
                        row_text = doc.paragraphs[j].text.strip()

                        # Stop if empty or next question
                        if not row_text:
                            j += 1
                            continue

                        # Stop if next question
                        if re.match(r'^\d+\.', row_text) or re.match(r'^[A-Z]\d*\.', row_text):
                            break

                        # Check if this is a numeric input row
                        if detect_numeric_input_field(row_text):
                            numeric_rows.append(row_text)
                            j += 1
                        else:
                            # Might be instruction or termination condition
                            if len(numeric_rows) == 0:
                                # No rows yet, might be part of question or instruction
                                j += 1
                            else:
                                # We have rows, stop here
                                break

                    # If we found numeric rows, create a numeric question block
                    if numeric_rows:
                        blocks.append({
                            "type": "numeric_question",
                            "question_text": text,
                            "range_spec": range_text,
                            "numeric_rows": numeric_rows,
                            "meta": {
                                "row_count": len(numeric_rows)
                            }
                        })
                        i = j
                        has_range = True
                        break

                # Stop looking if we hit another question
                if re.match(r'^\d+\.', next_para) or re.match(r'^[A-Z]\d*\.', next_para):
                    break

            if has_range:
                continue

        # Check if this is a regular question
        # Pattern 1: Numbered questions (Q1., S1., 1., etc.)
        # Pattern 2: Questions ending with "?"
        is_numbered_question = re.match(r'^\d+\.', text) or re.match(r'^[A-Z]\d*\.', text)
        is_question_mark = text.endswith('?')

        if is_numbered_question or is_question_mark:
            # Collect following option paragraphs
            question_text = text
            options = []
            instructions = []

            j = i + 1
            while j < len(doc.paragraphs):
                opt_text = doc.paragraphs[j].text.strip()

                # Stop if empty
                if not opt_text:
                    j += 1
                    continue

                # Check if this is an instruction
                if is_instruction(opt_text):
                    instructions.append(opt_text)
                    j += 1
                    continue

                # Stop if we hit another question
                if re.match(r'^\d+\.', opt_text) or re.match(r'^[A-Z]\d*\.', opt_text):
                    break

                # For questions ending with "?", stop if we hit another "?"
                if is_question_mark and opt_text.endswith('?') and j > i + 1:
                    break

                # Check if next paragraph is "Column:" or "Row:" - indicates a grid question is starting
                if j + 1 < len(doc.paragraphs):
                    next_text = doc.paragraphs[j + 1].text.strip()
                    if re.match(r'^(Column|Row):\s*$', next_text, re.I):
                        # This paragraph is likely a grid question title, stop here
                        break

                # Check if this is an option (has code or bullet)
                option_label, option_code = split_option_with_code(opt_text)

                # For questions ending with "?", treat most non-instruction text as options
                if is_question_mark and not is_instruction(opt_text):
                    # Check for TERMINATE markers
                    terminate = False
                    if '[TERMINATE]' in option_label.upper() or 'TERMINATE SURVEY' in option_label.upper():
                        terminate = True
                        option_label = re.sub(r'\[TERMINATE\]', '', option_label, flags=re.I).strip()
                        option_label = re.sub(r'TERMINATE SURVEY', '', option_label, flags=re.I).strip()

                    options.append({
                        "label": option_label,
                        "code": option_code if option_code else str(len(options) + 1),
                        "raw": opt_text,
                        "terminate": terminate
                    })
                    j += 1
                elif option_code or opt_text.startswith('●') or opt_text.startswith('-'):
                    options.append({
                        "label": option_label,
                        "code": option_code,
                        "raw": opt_text,
                        "terminate": False
                    })
                    j += 1
                else:
                    # Might be part of question text or instruction
                    if len(options) == 0 and not instructions:
                        # No options yet, might be continuation of question
                        question_text += " " + opt_text
                        j += 1
                    else:
                        # We have options, this might be next section
                        break

            blocks.append({
                "type": "question",
                "question_text": question_text,
                "options": options,
                "instructions": instructions,
                "meta": {
                    "has_instructions": len(instructions) > 0
                }
            })
            i = j
            continue
        
        # Otherwise, keep as paragraph
        blocks.append({
            "type": "paragraph",
            "content": text,
            "meta": {}
        })
        i += 1

    # Add tables at the end with nested table support
    for table_idx, table in enumerate(doc.tables):
        table_data = extract_table_with_nested(table, table_idx)
        blocks.append(table_data)

    return blocks


def assign_question_codes(blocks):
    """
    Assign question codes (Q1, Q2, Q3, etc.) to question and grid_question blocks.

    Args:
        blocks: List of block dictionaries from extract_improved_blocks_from_docx

    Returns:
        List of blocks with 'question_code' added to question and grid_question blocks
    """
    q_num = 1

    for block in blocks:
        if block['type'] in ['question', 'grid_question']:
            block['question_code'] = f'Q{q_num}'
            q_num += 1

    return blocks


def extract_table_with_nested(table, table_idx=0):
    """
    Extract table content including nested tables.

    Handles special case where:
    - Outer table has question in first row
    - Nested table in second row contains the actual options

    Returns a structured block with question and options extracted from nested tables.
    """
    rows = []
    nested_tables = []
    question_text = None

    for row_idx, row in enumerate(table.rows):
        cells_data = []

        for cell_idx, cell in enumerate(row.cells):
            # Check if cell contains nested tables
            if cell.tables:
                # Extract nested tables
                for nested_table in cell.tables:
                    nested_rows = []
                    for nested_row in nested_table.rows:
                        nested_cells = [c.text.strip() for c in nested_row.cells]
                        nested_rows.append(nested_cells)

                    nested_tables.append({
                        "parent_row": row_idx,
                        "parent_cell": cell_idx,
                        "rows": nested_rows,
                        "row_count": len(nested_rows),
                        "col_count": len(nested_rows[0]) if nested_rows else 0
                    })

                # For the cell itself, get text excluding nested table content
                # Get paragraphs that are NOT inside nested tables
                cell_text_parts = []
                for para in cell.paragraphs:
                    # Simple heuristic: if paragraph has text, include it
                    para_text = para.text.strip()
                    if para_text:
                        cell_text_parts.append(para_text)

                cell_text = " ".join(cell_text_parts).strip()
                cells_data.append(cell_text)
            else:
                # Regular cell without nested tables
                cells_data.append(cell.text.strip())

        rows.append(cells_data)

        # Check if first row contains question text
        if row_idx == 0 and len(cells_data) > 0:
            potential_question = cells_data[0].strip()
            # Check if it looks like a question (more lenient check)
            if potential_question and len(potential_question) > 10:
                # It's likely a question if it's substantial text in the first row
                question_text = potential_question

    # If we have nested tables and a question, convert to question block
    if nested_tables and question_text:
        # Use the first nested table as options
        nested_table_data = nested_tables[0]
        options = []

        for row in nested_table_data["rows"]:
            if len(row) >= 2:
                # Assume format: [code, option_text]
                code = row[0].strip()
                option_text = row[1].strip()

                # Clean up code - remove special bullet characters
                # Unicode characters like \uf0a6, \uf071 are private use area characters (bullets)
                code = re.sub(r'[\uf000-\uf8ff]', '', code).strip()

                # Skip if this is a header row (e.g., scale headers)
                # Check if code is empty and option_text looks like a header
                if not code and (not option_text or len(option_text) < 3):
                    continue

                # Check for [TERMINATE] markers
                terminate = False
                if '[TERMINATE]' in option_text.upper() or '[TERMINATE' in option_text.upper():
                    terminate = True
                    # Clean up the option text
                    option_text = re.sub(r'\[TERMINATE[^\]]*\]', '', option_text, flags=re.I).strip()

                # Skip empty options
                if not option_text:
                    continue

                options.append({
                    "label": option_text,
                    "code": code if code else str(len(options) + 1),
                    "raw": f"{code} {option_text}" if code else option_text,
                    "terminate": terminate
                })
            elif len(row) == 1:
                # Single column - treat as option without code
                option_text = row[0].strip()
                if option_text:  # Skip empty rows
                    options.append({
                        "label": option_text,
                        "code": str(len(options) + 1),
                        "raw": option_text,
                        "terminate": False
                    })

        return {
            "type": "question",
            "question_text": question_text,
            "options": options,
            "meta": {
                "source": "nested_table",
                "table_index": table_idx,
                "nested_table_count": len(nested_tables)
            }
        }

    # Otherwise, return as regular table
    return {
        "type": "table",
        "content": rows,
        "nested_tables": nested_tables,
        "meta": {
            "table_index": table_idx,
            "rows": len(rows),
            "columns": len(rows[0]) if rows else 0,
            "has_nested": len(nested_tables) > 0
        }
    }

