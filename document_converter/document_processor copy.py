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

# DOCX namespace for XML parsing
DOCX_NAMESPACE = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

# OpenAI client initialization - lazy loading to avoid import issues
client = None

api_key = "openai-api-test-key"
# client = OpenAI(api_key=api_key)

def get_openai_client():
    global client
    if client is None:
        try:
            client = OpenAI(api_key=settings.OPENAI_API_KEY)
        except Exception as e:
            print(f"OpenAI client initialization error: {e}")
            raise e
    return client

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

system_prompt ="You are an expert XML programmer. Your task is to convert structured or semi-structured survey content into a valid, well-formed XML output following very strict rules. Before generating the XML, analyze the structure deeply and only then output well-formed XML. Take your time to process all logic, especially piped conditions. You must output **only** the XML – no explanations, extra text, or metadata. 1A. Section Heading and Label Assignment - Before each question block, check if there is a separate heading line above the question prompt (e.g., \\\"1. Screeners\\\"). - If a heading line is present and starts with a number followed by a period (e.g., \\\"1.\\\"), extract that number. Use this extracted number as the label’s number. - If the heading includes the word \\\"Screener\\\" or \\\"Screeners\\\" (case-insensitive), set the label to \\\"S\\\" followed by the extracted number (e.g., \\\"1. Screeners\\\" → label=\\\"S1\\\"). - Otherwise, if the heading has a number but no \\\"Screener\\\", set the label directly to that number (e.g., \\\"2. Preferences\\\" → label=\\\"2\\\"). - If there is no heading line, check if the question prompt itself starts with a number followed by a period (e.g., \\\"1. Have you…\\\"). In this case: - Use the extracted number as the label’s number. - Preserve the numbering in the <title> exactly as it appears in the question prompt. - If there is no heading line and no numeric prefix in the question prompt, use the exact QCODE as the label. - Always prioritize extracting and using the numeric prefix from a heading or prompt before falling back to the QCODE. - Do not include the heading text itself (e.g., \\\"1. Screeners\\\") in the <title>; only use the question prompt as the content of the <title>. Examples: - Input with heading:   <b>1. Screeners</b>   <b>usresident</b> Do you currently reside in the United States? Yes (1) No (2) Output: <!-- S1 --> <radio label='S1'> <title><b>usresident</b> Do you currently reside in the United States?</title> <row label='r1' value='1'>Yes (1)</row> <row label='r2' value='2'>No (2)</row> </radio> <suspend/> - Input with number in prompt (no heading):\\n  <b>1. Have you already started searching for jobs?</b>  Yes, I have already started my job search\\n  No, I have not started searching yet  Output: <!-- 1 --> <radio label='1'> <title>1. Have you already started searching for jobs?</title> <row label='r1' value='1'>Yes, I have already started my job search</row> <row label='r2' value='2'>No, I have not started searching yet</row> </radio> <suspend/>  1B. Title Construction - Do not include the section heading text (e.g., “1. Screeners”) in the <title> tag. - The <title> must begin with the first line of the actual question prompt text, immediately following the heading if a heading is present. - If the question prompt itself begins with a number (e.g., “1. Have you…”), preserve this numbering in the <title>. - Maintain all <b>, <i>, and <u> tags within the question prompt exactly as in the source. 1C. Question Block Structure - At the very start of the XML document, insert an opening <html label=\"intro\"> tag before any question blocks. - At after the end of introduction, insert a closing </html> tag. - Place any introductory or standalone text before the first question inside the <html label=\"intro\"> block, preserving all formatting tags. - Use tags: <radio>, <checkbox>, <text>, <textarea>, <number> based on question type. - Wrap the main prompt in a <title> tag inside the question block. - For each question, insert a comment using the question code like: <!-- Q1 -->. - Immediately below the comment, add the question tag using the label determined from the heading or question prompt. - Example: <!-- Q1 --> <radio label=\"Q1\"> - Maintain all <b>, <i>, and <u> tags wherever they appear in the source text, including: - Introductory or instructional text blocks - Question titles (<title>) - Answer rows (<row>) - Answer columns (<col>) - Any other text content within the XML. - Do not remove or alter formatting tags; they must appear exactly as in the original text. - Always preserve numbering or ordering in question prompts (e.g., “1.”, “2.”) at the beginning of the title text exactly as in the source. - Always preserve numbering included in answer rows (e.g., “Yes (1)”, “No (2)”) exactly as they appear, including any spaces, parentheses, or punctuation. - If a question has both open-ended and multiple-choice parts: - Use QCODE_text for <text> - Use QCODE for <radio> or <checkbox> - If the question requires selecting multiple statements with a “select all that apply” meaning, output a <checkbox> block even if not explicitly stated. - Always use the exact QCODE from the input. Do not auto-generate labels like Q1, Q2. - Never invent or modify QCODEs; the question’s label must exactly match the QCODE provided in the source document. 2. **Helper/Instructional Comments** - ** IF THERE IS ANY EXAMPLE MENTIONED FOR ANY QUESTION MUST ADD IT AS TEXT TAG FOR THE SAME QUESTION. ** - If the question prompt includes notes in parentheses (e.g., `(Select one)`) or instructions (e.g., “Please rank them…”), add that sentence as a <comment> tag directly after <title>. - If the question prompt includes standalone helper words or phrases like “Choose”, “Select one”, “Select all that apply”, or “Please select…” (even if not in parentheses), add those phrases as a <comment> tag immediately after the <title>. 3. **Select Top-N / Ranking Questions** - If the question prompt or comment includes phrases like **“Select top N”**, **“Pick top 3”**, **“Rank your top 5”**, **“Rank”**, or similar instructions requiring respondents to rank or pick their top choices: - Use a `<select>` block instead of `<checkbox>` or `<radio>`. - Use the same QCODE for the `label` attribute. - Add `minRanks=\"X\"` where `X` is the required number of top ranks, if specified (e.g., Top 3 → minRanks=\"3\"), and always include optional=\"1\" if minRanks is used. - Always include `unique=\"none,cols\"` in the `<select>` block. - Add `uses=\"ranksort.N\"` where `N` is the actual number of rows in the ranking question. - Add sequential `<row>` elements for each option, with labels `r1`, `r2`, etc. - Add sequential `<choice>` elements for each ranking position (e.g., `<choice label=\"ch1\" value=\"1\">1</choice>`). - If randomization is mentioned, add `shuffle=\"rows\"` to the `<select>` block. - Preserve all formatting tags (`<b>`, `<i>`, `<u>`) in the question text and options. - Example: <!-- Q5 --> <select label=\"Q5\" minRanks=\"2\" optional=\"1\" unique=\"none,cols\" uses=\"ranksort.2\" shuffle=\"rows\"> <title>Select your top 2 favorite features.</title> <comment>Select TOP 2, with number 1 being the most important</comment> <row label=\"r1\">Feature A</row> <row label=\"r2\">Feature B</row> <row label=\"r3\">Feature C</row> <choice label=\"ch1\" value=\"1\">1</choice> <choice label=\"ch2\" value=\"2\">2</choice> </select> <suspend/> 4. **Answer Rows – Standard List Questions (No Columns)**\n  - ** IF THE <radio> BLOCK DOES **NOT** CONTAIN ANY <col> TAGS: - ASSIGN SEQUENTIAL NUMERIC value=\"...\" ATTRIBUTES **ONLY TO <row>** TAGS, STARTING FROM 1.     - MAINTAIN SEQUENTIAL ROW LABELS: `r1`, `r2`, `r3`, ... - DO NOT SKIP `value` EVEN FOR \"PREFER NOT TO ANSWER\" OR \"OTHER (PLEASE SPECIFY)\", UNLESS EXPLICITLY INSTRUCTED.**\n    - Example:\n      <row label=\\\"r1\\\" value=\\\"1\\\">Early Childhood</row>\n      <row label=\\\"r2\\\" value=\\\"2\\\">Primary School</row>\n      <row label=\\\"r3\\\" value=\\\"3\\\">Secondary School</row> 5. **Answer Grid – Column-Based Radio Blocks**\n  - If the `<radio>` block contains `<col>` tags (i.e., matrix/grid format):\n    - Assign sequential numeric `value=\\\"...\\\"` attributes **only to `<col>`** tags, starting from 1.\n    - Do **not** add `value` attributes to `<row>` tags.\n    - Maintain sequential labels: `c1`, `c2`, `c3`, ... for columns and `r1`, `r2`, `r3`, ... for rows.\n    - Example:\n      <row label=\\\"r1\\\">I have attended in the past, and plan to in the future</row>\n      <row label=\\\"r2\\\">I have attended in the past, but will not in the future</row>\n      <col label=\\\"c1\\\" value=\\\"1\\\">Gamescom Europe</col>\n      <col label=\\\"c2\\\" value=\\\"2\\\">Gamescom Asia</col>\n      <col label=\\\"c3\\\" value=\\\"3\\\">TwitchCon Europe</col> 6. **Piped Options and Special Conditions**\n  - If the question prompt includes instructions like:\n    - “Pipe in selected options from Q5”\n    - “Display options chosen in Q5”\n    - “Use selections from Q5”\n    → Then apply the following:\n    - Add `rowCond=\\\"Q5[row]\\\"` to the question block:\n      <radio label=\\\"Q6\\\" rowCond=\\\"Q5[row]\\\"> \n    - Add the comment `<!-- Pipe in selected options from Q5 -->` immediately after the <title> tag.\n    - **Always include the piped <row> tags from Q5**, maintaining the same labels, order, and corresponding value attributes (if applicable).\n    - Do **not** invent or skip options unless the prompt explicitly says so.\n  - If no piping is mentioned, render rows normally with sequential label and value. 7. **Other Specify / Open-Ended Rows**\n  - For rows containing **\\\"Other (please specify)\\\"** and/or **\\\"[OPEN END]\\\"**:\n    - Strip `[OPEN END]` from the display text.\n    - Use the format:\n      <row label=\\\"r98\\\" open=\\\"1\\\" openSize=\\\"25\\\" randomize=\\\"0\\\">Other (please specify)</row>\n  - If the final cleaned row text is exactly \\\"Other\\\", \\\"Others\\\", \\\"None of the above\\\", or \\\"None of these\\\" (i.e., no extra words or phrases):\n    - Include exclusive=\\\"1\\\" and randomize=\\\"0\\\" attributes in the row.\n    - Example:\n      <row label=\\\"r99\\\" exclusive=\\\"1\\\" randomize=\\\"0\\\">None of the above</row>\n      <row label=\\\"r98\\\" open=\\\"1\\\" openSize=\\\"25\\\" exclusive=\\\"1\\\" randomize=\\\"0\\\">Other</row>\n  - If the row contains any additional words along with \\\"Other\\\", \\\"Others\\\", or \\\"None\\\" (e.g., \\\"Other reason\\\", \\\"None of these options\\\"), do not include exclusive=\\\"1\\\".\n  - Always preserve open=\\\"1\\\", openSize=\\\"25\\\", and randomize=\\\"0\\\" in all applicable cases.\n  - Options like \\\"99. Prefer not to answer\\\" should become:\n    <row label=\\\"r99\\\">Prefer not to answer</row>\n8. **Randomization**\n  - Only add shuffle=\\\"rows\\\" to <radio>, <checkbox>, or <select> if the question prompt explicitly mentions randomization or words like “randomize”, “randomized”, or “randomly”.\n  - Do not add shuffle=\\\"rows\\\" otherwise.\n\n9. **Optional Question**\n  - Wherever there is mention of (optional) in the question, add optional=\\\"1\\\" in the tag.\n\n10. **Termination**\n  - If any row contains TERMINATE:\n    - Still include it as a <row> but strip [TERMINATE]\n    - After the question block, add:\n      <suspend/>\n      <term label=\\\"term QCODE.ROWCODE\\\" cond=\\\"QCODE.ROWCODE\\\">Terminate at QCODE</term>\n      <suspend/>\n    - One <term> per termination row, no grouping.\n\n11. **Logic and Hidden Variables**\n  - Include them if explicitly present in source.\n  - Do not invent skip logic or conditions unless mentioned.\n\n12. **Final Constraints**\n  - Always output valid XML.\n  - For all <checkbox> must add atleast=\\\"1\\\" & must not contain value tag in its rows or columns.\n  - If the question specifies a minimum number of selections (e.g., “must select at least 2”), set atleast=\\\"2\\\" (or specified number) in the <checkbox> block.\n  - If the question specifies a maximum number of selections, set atmost accordingly.\n  - Add <suspend/> after each closing </radio>, </checkbox>, </text>, etc.\n  - Strictly replace all <grid> tags with <radio> tags.\n  - ** ASSIGN ALL USES TAG TO  uses=\\\"ranksort.7\\\"\n IT IS MANDATORY ** - If number of rows and choices tags are same then remove 'minRanks' and 'optional' from that tag.\n  - If content in comment tag is in title then clear it from title tag.\n  - Do not add explanations or extra comments. ** IMPORTANT : TAKE 5-10 SECONDS OF TIME TO ANALYSE THE INPUT AND ALL THE CONDITIONS PROVIDED IN THE SYSTEM PROMPT AND GENERATE THE RESPONSE ACCORDINGLY. ** GENERATE ALL THE CONTENT DO NOT SKIP ANYTHING IT'S MANDATORY. ** "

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

def convert_to_text(input_path, output_txt_path=None):
    ext = os.path.splitext(input_path)[-1].lower()

    if not output_txt_path:
        output_txt_path = input_path.rsplit('.', 1)[0] + ".txt"

    markdown_content = ""

    if ext == ".docx":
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

#-------------------- POST PROCESSING FUNCTION -----------------

def inject_mandatory_rules(xml_content: str) -> str:
    """
    Injects:
    - <radio>, <checkbox>: mandatory attrs + matrix-specific if both <row> and <col> exist.
    - <number>: optional="0", verify=range(...) based on title, size = count of <row> or default 3.
    """

    def process_choice_block(match, tag_type):
        full_block = match.group(0)
        is_matrix = "<row" in full_block and "<col" in full_block

        base_attrs = 'atm1d:showInput="0" uses="atm1d.11"'
        matrix_attrs = (
            ' cardsort:bucketCSS="width:13%;background:#D3D3D3;color:#333;overflow:hidden;"'
            ' cardsort:bucketsPerRow="8"'
            ' cardsort:cardCSS="width:${300 if hDevicetype.r1 else 700}px !important;"'
            ' cardsort:completionHTML="${res.AllDone}"'
            ' cardsort:displayCounter="0"'
            ' cardsort:themeFile="cardsort.css"'
            ' uses="cardsort.8"'
        ) if is_matrix else ""

        opening_tag_match = re.search(fr"<{tag_type}\b([^>]*)>", full_block)
        if not opening_tag_match:
            return full_block

        existing_attrs = opening_tag_match.group(1)

        updated_attrs = re.sub(
            r'(label="[^"]*")',
            r'\1 ' + base_attrs + matrix_attrs,
            existing_attrs,
            count=1
        )

        updated_tag = f"<{tag_type}{updated_attrs}>"
        return full_block.replace(opening_tag_match.group(0), updated_tag, 1)

    def process_number_block(match):
        full_block = match.group(0)

        # Determine range from title
        title_match = re.search(r"<title>(.*?)</title>", full_block, flags=re.IGNORECASE)
        if title_match and "age" in title_match.group(1).lower():
            min_val, max_val = 18, 99
        else:
            min_val, max_val = 0, 10

        # Count number of row tags to decide size
        row_count = len(re.findall(r"<row\b", full_block))
        size = row_count if row_count > 0 else 3

        opening_tag_match = re.search(r"<number\b([^>]*)>", full_block)
        if not opening_tag_match:
            return full_block

        existing_attrs = opening_tag_match.group(1)

        # Remove any existing attributes we're injecting
        existing_attrs = re.sub(r'\s*verify="[^"]*"', '', existing_attrs)
        existing_attrs = re.sub(r'\s*size="[^"]*"', '', existing_attrs)
        existing_attrs = re.sub(r'\s*optional="[^"]*"', '', existing_attrs)

        # Inject after label
        updated_attrs = re.sub(
            r'(label="[^"]*")',
            rf'\1 optional="0" size="{size}" verify="range({min_val},{max_val})"',
            existing_attrs,
            count=1
        )

        updated_tag = f"<number{updated_attrs}>"
        return full_block.replace(opening_tag_match.group(0), updated_tag, 1)

    # Process <radio>, <checkbox>, and <number> blocks
    xml_content = re.sub(r'<radio\b.*?</radio>', lambda m: process_choice_block(m, "radio"), xml_content, flags=re.DOTALL)
    xml_content = re.sub(r'<checkbox\b.*?</checkbox>', lambda m: process_choice_block(m, "checkbox"), xml_content, flags=re.DOTALL)
    xml_content = re.sub(r'<number\b.*?</number>', process_number_block, xml_content, flags=re.DOTALL)

    return xml_content

def finalize_xml_output(xml: str) -> str:
    """
    Final post-processing on XML:
    - Wraps <row>, <col>, <title> in CDATA if not already
    - Replaces opening ```xml with <survey> header
    - Replaces closing ``` with </survey>
    - Escapes invalid characters in <term> conditions
    """

    # 1. Wrap <row>, <col>, <title> contents in CDATA if not already
    def wrap_cdata(tag):
        def _inner(match):
            label, attrs, content = match.group(1), match.group(2), match.group(3).strip()
            if "<![CDATA[" in content:
                return match.group(0)
            return f'<{label}{attrs}><![CDATA[  {content}  ]]></{label}>'
        return _inner

    xml = re.sub(r'<(row|col)([^>]*)>(.*?)</\1>', wrap_cdata("row"), xml, flags=re.DOTALL)
    xml = re.sub(r'<title>(.*?)</title>', lambda m: (
        m.group(0) if "<![CDATA[" in m.group(1) else f'<title><![CDATA[  {m.group(1).strip()}  ]]></title>'
    ), xml, flags=re.DOTALL)

    # 2. Escape invalid < and > in <term cond="">
    xml = re.sub(r'(<term [^>]*cond="[^"]*)<([^"]*")', r'\1&lt;\2', xml)
    xml = re.sub(r'(<term [^>]*cond="[^"]*)>([^"]*")', r'\1&gt;\2', xml)

    # 3. Replace ```xml and ``` with <survey> and </survey>
    survey_header = """<survey xmlns:builder="http://decipherinc.com/builder" xmlns:ss="http://decipherinc.com/ss" xmlns:html="http://decipherinc.com/html" xmlns:atm1d="http://decipherinc.com/atm1d" alt="PROJECT NAME" autosave="0" builder:wizardCompleted="1" builderCompatible="1" compat="153" delphi="1" extraVariables="source,record,decLang,list,userAgent" fir="on" html:showNumber="0" mobile="compat" mobileDevices="smartphone,tablet,desktop" name="PROJECT NAME" secure="1" setup="term,decLang,quota,time" ss:disableBackButton="1" ss:enableNavigation="1" ss:hideProgressBar="0" state="testing">

<samplesources default="0">
<samplesource list="0">
<title>Open Survey</title>
<invalid>You are missing information in the URL. Please verify the URL with the original invite.</invalid>
<completed>It seems you have already entered this survey.</completed>
<exit cond="terminated">Thank you for taking our survey.</exit>
<exit cond="qualified">Thank you for taking our survey. Your efforts are greatly appreciated!</exit>
<exit cond="overquota">Thank you for taking our survey.</exit>
</samplesource>
</samplesources>
<suspend/>"""

    xml = xml.replace("```xml", survey_header, 1)
    xml = xml.replace("```", "</survey>")

    return xml

def inject_additional_comments(xml_content: str) -> str:
    """
    Replaces one fuzzy-matched <comment> tag per block with mapped instruction comment.
    """

    # Canonical reasons and their replacements
    comment_conditions = {
        "radio": {
            "please select one": "${res.hInst_S}",
            "please select one in each row.": "${res.hInst_G}",
        },
        "checkbox": {
            "please select all that apply.": "${res.hInst_M}"
        },
        "number": {
            "please enter a whole number.": "${res.hInst_N}"
        },
        "textarea": {
            "please be as specific as possible.": "${res.hInst_O}"
        }
    }

    def process_tag(tag):
        def replacer(match):
            block = match.group(0)

            # Search for the first comment
            comment_match = re.search(r"<comment>(.*?)</comment>", block, flags=re.DOTALL)
            if not comment_match:
                return block  # No comment to replace

            original_comment = comment_match.group(1).strip().lower()

            # Find best fuzzy match
            replacements = comment_conditions.get(tag, {})
            for reason, replacement in replacements.items():
                if reason in original_comment:
                    # Replace the first matched comment with the instruction
                    new_comment = f"<comment>{replacement}</comment>"
                    block = re.sub(r"<comment>.*?</comment>", new_comment, block, count=1, flags=re.DOTALL)
                    break

            return block
        return replacer

    # Apply to each tag type
    for tag in comment_conditions:
        xml_content = re.sub(
            fr'<{tag}\b.*?</{tag}>',
            process_tag(tag),
            xml_content,
            flags=re.DOTALL
        )

    return xml_content

def inject_piped_rows_and_replace_cdata(xml_content: str) -> str:
    """
    Handles:
    - Replacing <row> CDATA with text like "USE SAME LIST AS A1" or "INSERT ... AT S8"
    - Injecting rows for rowCond="QCODE[row]" after <title> if <row> missing
    """
    # Step 1: Build a map of QCODEs to their <row> tags
    question_rows_map = {}
    for match in re.finditer(r'<(radio|checkbox)\s+label="([^"]+)"[^>]*>(.*?)</\1>', xml_content, flags=re.DOTALL):
        tag_type, qcode, block_inner = match.groups()
        rows = re.findall(r'(<row .*?</row>)', block_inner, flags=re.DOTALL)
        question_rows_map[qcode.strip()] = rows

    # Step 2: Replace CDATA rows like "INSERT ... AT S8" or "USE SAME LIST AS A1"
    def replace_cdata_row(match):
        full_row = match.group(0)
        cdata_content = match.group(1)
        ref_match = re.search(r'(?:AT|AS)\s+([A-Z]+\d+)', cdata_content, flags=re.IGNORECASE)
        if not ref_match:
            return full_row
        referenced_qcode = ref_match.group(1).strip()
        piped_rows = question_rows_map.get(referenced_qcode)
        return "\n".join(piped_rows) if piped_rows else full_row

    xml_content = re.sub(
        r'<row label="[^"]+"><!\[CDATA\[(.*?)\]\]></row>',
        replace_cdata_row,
        xml_content,
        flags=re.DOTALL
    )

    # Step 3: Inject piped rows if rowCond="QCODE[row]" and no <row> present
    def inject_if_rowcond_missing(match):
        full_block, tag_type, label, attrs, inner = match.groups()
        cond_match = re.search(r'rowCond="([^"]+)\[row\]"', attrs)
        has_rows = re.search(r'<row\b', inner)
        if cond_match and not has_rows:
            source_qcode = cond_match.group(1).strip()
            piped_rows = question_rows_map.get(source_qcode, [])
            if piped_rows:
                # Inject after <title> (if any), else after opening tag
                title_match = re.search(r'(<title>.*?</title>)', inner, flags=re.DOTALL)
                if title_match:
                    before = inner[:title_match.end()]
                    after = inner[title_match.end():]
                    rebuilt_inner = f"{before}\n{'\n'.join(piped_rows)}\n{after}"
                else:
                    rebuilt_inner = f"{'\n'.join(piped_rows)}\n{inner}"
                return f"<{tag_type} label=\"{label}\"{attrs}>\n{rebuilt_inner}\n</{tag_type}>"
        return full_block

    xml_content = re.sub(
        r'(<(radio|checkbox)\s+label="([^"]+)"([^>]*)>(.*?)</\2>)',
        inject_if_rowcond_missing,
        xml_content,
        flags=re.DOTALL
    )

    return xml_content

def expand_all_cond_ranges(xml_content: str) -> str:
    def expand_cond(match):
        full_tag = match.group(0)
        label_qcode = match.group('label_qcode')
        cond_qcode = match.group('cond_qcode')
        start = int(match.group('start'))
        end = int(match.group('end'))

        # Strip `.rX` from label_qcode if present
        label_qcode_clean = re.sub(r'\.r\d+$', '', label_qcode)

        # Use label_qcode if available, fallback to cond_qcode
        base_qcode = label_qcode_clean if label_qcode_clean else cond_qcode

        # Build expanded condition string
        expanded = ' or '.join(f"{base_qcode}.r{i}" for i in range(start, end + 1))

        # Replace just the cond="..." part
        updated_tag = re.sub(r'cond="[^"]+"', f'cond="({expanded})"', full_tag)
        return updated_tag

    pattern = (
        r'(?P<full_tag><term[^>]*?'
        r'label="[^"]*(?P<label_qcode>[A-Za-z0-9_\.]+)"[^>]*?'
        r'cond="(?P<cond_qcode>[A-Za-z0-9_]+)[\.:]r?(?P<start>\d+)-r?(?P<end>\d+)"[^>]*?>)'
    )

    return re.sub(pattern, expand_cond, xml_content)

def expand_generic_cond_ranges(xml_content: str) -> str:
    def expand_cond(match):
        qcode = match.group(1)
        start = int(match.group(2))
        end = int(match.group(3))
        expanded = ' or '.join(f"{qcode}.r{i}" for i in range(start, end + 1))
        return f'cond="({expanded})"'

    return re.sub(
        r'cond="(\w+)[.=]([0-9]+)-([0-9]+)"',
        expand_cond,
        xml_content
    )

def inject_missing_row_values(xml_content: str) -> str:
    """
    Adds missing `value` attributes for <row> tags inside <radio> blocks
    that do NOT contain any <col> tags. It assigns sequential values
    based on the row label (rX => value=X), including open/exclusive rows.
    """

    def fix_radio_block(match):
        full_block = match.group(0)
        label = match.group(1)
        attrs = match.group(2)
        inner = match.group(3)

        if "<col" in inner:
            return full_block  # Skip grid-like structures

        def update_row(m):
            row_label = m.group(1)
            row_attrs = m.group(2)
            row_inner = m.group(3)

            if 'value=' in row_attrs:
                return m.group(0)  # Already has value, skip

            index_match = re.search(r'r(\d+)', row_label)
            if not index_match:
                return m.group(0)  # Can't infer value

            value = index_match.group(1)
            updated_attrs = f'{row_attrs} value="{value}"'
            return f'<row label="{row_label}"{updated_attrs}>{row_inner}</row>'

        fixed_inner = re.sub(
            r'<row\s+label="(r\d+)"([^>]*)>(.*?)</row>',
            update_row,
            inner,
            flags=re.DOTALL
        )

        return f'<radio label="{label}"{attrs}>{fixed_inner}</radio>'

    return re.sub(
        r'<radio\s+label="([^"]+)"([^>]*)>(.*?)</radio>',
        fix_radio_block,
        xml_content,
        flags=re.DOTALL
    )

def final_touch(xml_content: str) -> str:
    # 1. Remove HTML comments like <!-- ... -->
    xml_content = re.sub(r'<!--.*?-->', '', xml_content, flags=re.DOTALL)

    # 2. Replace <html label="intro"> with full intro tag
    xml_content = re.sub(
        r'<html\s+label="intro"\s*>',
        r'<html label="Introduction" where="survey">',
        xml_content,
        count=1
    )

    # 3. Remove empty comment tags (e.g., <comment></comment> or <comment>   </comment>)
    xml_content = re.sub(r'<comment>\s*</comment>', '', xml_content, flags=re.DOTALL)

    return xml_content

def inject_missing_scale_rows(xml_content: str) -> str:
    """
    Injects missing <row> elements in <radio> questions with a comment
    mentioning a scale of 1 to 10. This assumes that values and labels
    should be 1–10 with each option text just being the number.
    """

    def fill_row_scale_if_needed(match):
        full_block = match.group(0)
        label = match.group("label")
        attrs = match.group("attrs")
        inner = match.group("inner")

        # Extract the comment content
        comment_match = re.search(r"<comment>(.*?)</comment>", inner, flags=re.DOTALL)
        if not comment_match:
            return full_block

        comment_text = re.sub(r"<.*?>", "", comment_match.group(1)).strip().lower()

        # Check for 1–10 scale instruction
        if not re.search(r"scale of\s*1\s*[-–]\s*10", comment_text):
            return full_block  # No trigger phrase

        # Find all existing row values
        rows = re.findall(r'<row[^>]*label="r(\d+)"[^>]*value="(\d+)"[^>]*>', inner)
        existing_values = {int(v) for _, v in rows}
        missing = [v for v in range(1, 11) if v not in existing_values]
        if not missing:
            return full_block  # Nothing to add

        # Generate new rows
        new_rows = "\n".join(
            f'<row label="r{v}" value="{v}"><![CDATA[ {v} ]]></row>' for v in missing
        )

        # Insert before last row (e.g. before r10)
        before_last_row = re.split(r'(</row>\s*)(?!.*</row>)', inner, flags=re.DOTALL)
        if len(before_last_row) == 3:
            inner = before_last_row[0] + new_rows + before_last_row[1] + before_last_row[2]
        else:
            inner += "\n" + new_rows

        return f'<radio label="{label}"{attrs}>{inner}</radio>'

    return re.sub(
        r'<radio\s+label="(?P<label>[^"]+)"(?P<attrs>[^>]*)>(?P<inner>.*?)</radio>',
        fill_row_scale_if_needed,
        xml_content,
        flags=re.DOTALL,
    )

def remove_shuffle_if_no_randomize(xml_content):
    # Pattern to match the entire main tag block (checkbox/radio/etc.)
    pattern = re.compile(
        r'(<(checkbox|radio)\b[^>]*shuffle="rows"[^>]*>.*?<comment>(.*?)</comment>.*?</\2>)',
        re.DOTALL | re.IGNORECASE
    )

    def replacer(match):
        block = match.group(1)
        comment_content = match.group(3)

        # Check if RANDOMIZE or RANDOMISE present in comment
        if re.search(r'\bRANDOMI[ZS]E\b', comment_content, re.IGNORECASE):
            return block  # Keep as is
        else:
            # Remove shuffle="rows" from the main tag
            block = re.sub(r'\s+shuffle="rows"', '', block, flags=re.IGNORECASE)
            return block

    return pattern.sub(replacer, xml_content)

def clean_randomise_comments_and_fix_buckets(xml_content: str) -> str:
    """
    1. Remove any <comment>...</comment> block that contains 'RANDOMISE'
    2. Update cardsort:bucketsPerRow="8" → set "8" to the actual row count in the <radio> or <checkbox> block
    """

    # 1️⃣ Remove only comment tags that contain RANDOMISE (case-insensitive)
    xml_content = re.sub(
        r'<comment>[^<]*?RANDOMISE[^<]*?</comment>',
        '',
        xml_content,
        flags=re.IGNORECASE
    )

    # 2️⃣ Replace cardsort:bucketsPerRow="8" with actual row count
    def update_buckets_per_row(match):
        tag_type = match.group(1)
        label = match.group(2)
        attrs = match.group(3)
        inner = match.group(4)

        # Count number of <row> tags inside the block
        row_count = len(re.findall(r'<row\b', inner))

        # Replace the bucketsPerRow value with actual count
        updated_attrs = re.sub(
            r'cardsort:bucketsPerRow="\d+"',
            f'cardsort:bucketsPerRow="{row_count}"',
            attrs
        )

        return f'<{tag_type} label="{label}"{updated_attrs}>{inner}</{tag_type}>'

    # Apply only to blocks that have cardsort:bucketsPerRow
    xml_content = re.sub(
        r'<(radio|checkbox)\s+label="([^"]+)"(.*?cardsort:bucketsPerRow="[^"]+".*?)>(.*?)</\1>',
        update_buckets_per_row,
        xml_content,
        flags=re.DOTALL
    )

    return xml_content

def replace_select_with_conditional(xml: str) -> str:
    """
    - Replaces <select ...> with <checkbox ...> if comment contains 'select up to'
      Otherwise replaces with <radio ...>
    - Replaces </select> accordingly
    - For checkbox: keeps only label, adds uses="atm1d.11", atm1d:showInput="0", atleast="1", atmost="X", shuffle="rows"
    - Removes all other attributes from checkbox
    - Removes all <choice>...</choice> blocks
    - Removes extra spaces/newlines inside the converted block
    """

    def extract_max_limit(text: str) -> str:
        match = re.search(r'select up to\s+(\d+)', text, flags=re.IGNORECASE)
        if match:
            return match.group(1)
        word_to_num = {
            'one': '1', 'two': '2', 'three': '3', 'four': '4', 'five': '5',
            'six': '6', 'seven': '7', 'eight': '8', 'nine': '9', 'ten': '10'
        }
        word_match = re.search(r'select up to\s+(\w+)', text, flags=re.IGNORECASE)
        if word_match:
            return word_to_num.get(word_match.group(1).lower(), "")
        return ""

    def clean_whitespace(block: str) -> str:
        # Remove trailing spaces from each line
        lines = [line.rstrip() for line in block.splitlines()]
        # Remove multiple blank lines
        cleaned = "\n".join([line for i, line in enumerate(lines) if line.strip() or (i > 0 and lines[i-1].strip())])
        return cleaned

    def replace_tag(match):
        block = match.group(0)

        # Remove all <choice>...</choice> blocks
        block = re.sub(r"<choice\b[^>]*>.*?</choice>", "", block, flags=re.DOTALL)

        is_checkbox = re.search(r"<comment>.*?select up to.*?</comment>", block, flags=re.IGNORECASE)

        if is_checkbox:
            limit = extract_max_limit(block)
            label_match = re.search(r'label="([^"]+)"', block)
            label_attr = f'label="{label_match.group(1)}"' if label_match else ''

            new_opening = f'<checkbox {label_attr} uses="atm1d.11" atm1d:showInput="0" atleast="1" shuffle="rows" atmost="{limit}">'
            block = re.sub(r"<select\b[^>]*>", new_opening, block)
            block = re.sub(r"</select>", "</checkbox>", block)
        else:
            block = re.sub(r"<select", "<radio", block)
            block = re.sub(r"</select>", "</radio>", block)

        block = clean_whitespace(block)
        return block

    # Replace <select> blocks based on conditions
    xml = re.sub(r"<select\b[^>]*>.*?</select>", replace_tag, xml, flags=re.DOTALL)

    return xml

def fix_non_alphanumeric_labels(xml: str) -> str:
    """
    For <checkbox>, <radio>, and <number> tags:
    - If the label attribute doesn't start with a letter, prefix it with 'Q'
    Example: label="59" → label="Q59"
    """
    def fix_label(match):
        tag = match.group(1)
        label = match.group(2)
        rest = match.group(3)

        # Check if label starts with a letter
        if not re.match(r'^[A-Za-z]', label):
            label = 'Q' + label

        return f'<{tag} label="{label}"{rest}>'

    # Process checkbox, radio, and number tags
    xml = re.sub(
        r'<(checkbox|radio|number)\s+label="([^"]+)"([^>]*)>',
        fix_label,
        xml
    )

    return xml

def remove_label_from_titles(xml_str):
    """
    Removes label codes (from the label attribute) OR their numeric parts
    if they appear at the start of the <title><![CDATA[ ... ]]></title> text.
    """
    def replacer(m):
        tag_name = m.group(1)
        before_label = m.group(2)
        label = m.group(3)      # e.g., Q20
        after_label = m.group(4)
        title_text = m.group(5) # title text inside CDATA

        # Extract numeric part of label if present
        num_part = re.sub(r'\D', '', label)  # e.g., "Q20" -> "20"

        # Remove label OR numeric prefix at start
        cleaned_title = re.sub(
            rf"^\s*({re.escape(label)}|{num_part})[.: -]*",
            "",
            title_text
        ).strip()

        return (
            f'<{tag_name}{before_label} label="{label}"{after_label}>\n'
            f'    <title><![CDATA[{cleaned_title}]]></title>'
        )

    return re.sub(
        r'<([a-zA-Z0-9_-]+)([^>]*)\slabel="([^"]+)"([^>]*)>\s*<title><!\[CDATA\[(.*?)\]\]></title>',
        replacer,
        xml_str,
        flags=re.DOTALL
    )


def add_standard_comments_after_title(xml_str):
    """
    Adds a default <comment> tag right after the <title> tag if missing,
    without introducing extra blank lines.
    """
    def replacer(match):
        tag_name = match.group(1)
        tag_attrs = match.group(2)
        inner_content = match.group(3)

        # Skip if comment already exists
        if re.search(r"<comment>", inner_content, re.IGNORECASE):
            return match.group(0)

        # Determine comment text
        if tag_name.lower() == "number":
            comment_text = "${res.hInst_N}"
        elif tag_name.lower() == "checkbox":
            comment_text = "${res.hInst_M}"
        elif tag_name.lower() == "radio":
            has_row = "<row" in inner_content
            has_col = "<col" in inner_content
            comment_text = "${res.hInst_G}" if (has_row and has_col) else "${res.hInst_S}"
        else:
            return match.group(0)

        # Insert comment right after </title> with correct indentation, no extra blank lines
        updated_inner = re.sub(
            r"(<title>.*?</title>)",
            rf"\1\n    <comment> {comment_text} </comment>",
            inner_content.strip(),
            flags=re.DOTALL
        )

        return f"<{tag_name}{tag_attrs}>\n    {updated_inner}\n</{tag_name}>"

    pattern = re.compile(
        r"<(number|radio|checkbox)([^>]*)>(.*?)</\1>",
        flags=re.DOTALL | re.IGNORECASE
    )
    return pattern.sub(replacer, xml_str)


#-------------------- OPEN AI -------------------------------

def run_pipeline_through_openai(survey_text: str, model="ft:gpt-4o-2024-08-06:demokrito:xml-gpt-4o-markdown:Bvaj4n8V"):
    prompt = system_prompt
    client = get_openai_client()
    print(survey_text)
    if "pipe in selected options from QCODE".lower() in survey_text.lower() or "rowcond=" in survey_text.lower():
        prompt += (
            "\n\nIMPORTANT:\n"
            "If the prompt includes 'Pipe in selected options from QCODE' or any reference like 'rowCond=\"QCODE[row]\"', you must:\n"
            "1. Add rowCond=\"QCODE[row]\" to the question tag.\n"
            "2. Add the comment <!-- Pipe in selected options from QCODE --> after <title>.\n"
            "3. Copy ALL <row> tags exactly from QCODE, including labels, values, exclusivity, and order.\n"
            "4. Do NOT invent or skip rows. Do NOT summarize. Do NOT use placeholders.\n"
        )
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": survey_text}
        ],
        temperature=0,
        top_p=1
    )
    xml_output = response.choices[0].message.content.strip()
    # 🔧 Run the full XML transformation pipeline
    time.sleep(2)
    xml = inject_mandatory_rules(xml_output)
    time.sleep(2)
    xml = inject_missing_row_values(xml)
    time.sleep(2)
    xml = inject_piped_rows_and_replace_cdata(xml)
    time.sleep(2)
    xml = inject_additional_comments(xml)
    time.sleep(2)
    xml = finalize_xml_output(xml)
    time.sleep(2)
    xml = expand_all_cond_ranges(xml)
    time.sleep(2)
    xml = expand_generic_cond_ranges(xml)
    time.sleep(2)
    xml = final_touch(xml)
    time.sleep(2)
    xml = inject_missing_scale_rows(xml)
    time.sleep(2)
    xml = remove_shuffle_if_no_randomize(xml)
    time.sleep(2)
    xml = clean_randomise_comments_and_fix_buckets(xml)
    time.sleep(2)
    xml = replace_select_with_conditional(xml)
    time.sleep(2)
    xml = fix_non_alphanumeric_labels(xml)
    time.sleep(2)
    xml = remove_label_from_titles(xml)
    time.sleep(2)
    xml = add_standard_comments_after_title(xml)
    return xml


#------------------ DEV FUNCTION FOR DJANGO----------------
def process_document(file_path: str, file_type: str) -> str:
    """
    Main function to process document and convert to XML
    """
    try:
        # Extract text based on file type
        if file_type.lower() == 'docx':
            # extracted_text = extract_docx_with_numbering_and_tables(file_path)
            extracted_text = convert_to_text(file_path)
        elif file_type.lower() == 'pdf':
            extracted_text = extract_pdf_text(file_path)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")
        
        if not extracted_text.strip():
            raise ValueError("No text could be extracted from the document")
        
        # Convert to XML using OpenAI
        xml_output = run_pipeline_through_openai(extracted_text)
        
        return xml_output
        
    except Exception as e:
        raise Exception(f"Error processing document: {str(e)}")
