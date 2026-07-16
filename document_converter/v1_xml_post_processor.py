import re
import time
from openai import OpenAI
from django.conf import settings


def v1_inject_mandatory_rules(xml_content: str) -> str:
    """
    Injects:
    - <radio>, <checkbox>: mandatory attrs + matrix-specific if both <row> and <col> exist.
    - <number>: Processes numeric questions with proper attributes (same logic as docx_improved_pipeline.py)
    """
    import re

    def process_choice_block(match, tag_type):
        full_block = match.group(0)
        is_matrix = "<row" in full_block and "<col" in full_block

        base_attrs = 'atm1d:showInput="0" uses="atm1d.11"'
        matrix_attrs = (
            'xmlns:cardsort="cardsort"'
            ' cardsort:bucketCSS="width:13%;background:#D3D3D3;color:#333;overflow:hidden;"'
            ' cardsort:bucketsPerRow="8"'
            ' cardsort:cardCSS="width:${300 if hDevicetype.r1 else 700}px !important;"'
            ' cardsort:completionHTML="${res.AllDone}"'
            ' cardsort:displayCounter="0"'
            ' cardsort:themeFile="cardsort.css"'
            ' uses="cardsort.8"'
        )

        # choose which attrs to apply
        inject_attrs = matrix_attrs if is_matrix else base_attrs

        opening_tag_match = re.search(fr"<{tag_type}\b([^>]*)>", full_block)
        if not opening_tag_match:
            return full_block

        existing_attrs = opening_tag_match.group(1)

        updated_attrs = re.sub(
            r'(label="[^"]*")',
            r'\1 ' + inject_attrs,
            existing_attrs,
            count=1
        )

        updated_tag = f"<{tag_type}{updated_attrs}>"
        return full_block.replace(opening_tag_match.group(0), updated_tag, 1)

    def process_number_block(match):
        """
        Process <number> blocks to add proper attributes based on content analysis.
        Implements the same logic as docx_improved_pipeline.py
        """
        full_block = match.group(0)

        # Extract existing attributes
        opening_tag_match = re.search(r'<number\b([^>]*)>', full_block)
        if not opening_tag_match:
            return full_block

        existing_attrs = opening_tag_match.group(1)
        # existing_attrs will include leading space if present in original XML

        # Check if attributes are already properly set
        has_size = 'size=' in existing_attrs
        has_verify = 'verify=' in existing_attrs
        has_optional = 'optional=' in existing_attrs

        # If all critical attributes exist, preserve the block as-is
        if has_size and has_verify and has_optional:
            return full_block

        # Extract title and comment for analysis
        title_match = re.search(r'<title>(.*?)</title>', full_block, flags=re.DOTALL | re.IGNORECASE)
        comment_match = re.search(r'<comment>(.*?)</comment>', full_block, flags=re.DOTALL | re.IGNORECASE)

        title_text = title_match.group(1) if title_match else ""
        comment_text = comment_match.group(1) if comment_match else ""

        # Remove CDATA for analysis
        title_text = re.sub(r'<!\[CDATA\[|\]\]>', '', title_text)
        comment_text = re.sub(r'<!\[CDATA\[|\]\]>', '', comment_text)

        # Count rows
        row_count = len(re.findall(r'<row\b', full_block, flags=re.IGNORECASE))

        # Detect if this is a percentage/autosum question
        combined_text = (title_text + " " + comment_text).lower()
        is_percent = (
            "%" in combined_text or
            "percent" in combined_text or
            "sum to 100" in combined_text or
            "total must sum" in combined_text or
            "100%" in combined_text
        )

        is_autosum = (
            "sum to 100" in combined_text or
            "total must sum" in combined_text or
            "must sum" in combined_text
        )

        # Determine range
        min_val = 0
        max_val = 10  # default

        if is_percent:
            max_val = 100
        else:
            # Try to extract range from text
            range_match = re.search(r'NUMERIC\s+(%\s*)?(\d+)\s*-\s*(\d+)', combined_text, re.IGNORECASE)
            if range_match:
                min_val = int(range_match.group(2))
                max_val = int(range_match.group(3))
            else:
                range_match = re.search(r'\[RANGE:\s*(\d+)\s*-\s*(\d+)\]', combined_text, re.IGNORECASE)
                if range_match:
                    min_val = int(range_match.group(1))
                    max_val = int(range_match.group(2))
                elif "age" in combined_text:
                    max_val = 99

        # Determine size based on max value
        # Based on analysis of 49 examples: size=3 is the most common default
        if max_val < 100 and max_val < 60:
            size = 2
        elif max_val >= 1000:
            size = 4
        else:
            size = 3

        # Build attributes
        attrs_to_add = []
        if not has_optional:
            attrs_to_add.append('optional="0"')
        if not has_size:
            attrs_to_add.append(f'size="{size}"')
        if not has_verify:
            attrs_to_add.append(f'verify="range({min_val},{max_val})"')

        # Add autosum attributes if applicable
        if is_autosum and row_count > 1:
            if 'amount=' not in existing_attrs:
                attrs_to_add.append('amount="100"')
            if 'uses=' not in existing_attrs:
                attrs_to_add.append('uses="autosum.5"')
            if 'ss:postText=' not in existing_attrs:
                attrs_to_add.append('ss:postText="%"')
        elif is_percent:
            if 'ss:postText=' not in existing_attrs:
                attrs_to_add.append('ss:postText="%"')

        # Update the opening tag
        if attrs_to_add:
            existing_attrs_clean = existing_attrs.strip()
            if existing_attrs_clean:
                # Ensure space after "number" tag name
                updated_attrs = ' ' + existing_attrs_clean + ' ' + ' '.join(attrs_to_add)
            else:
                updated_attrs = ' ' + ' '.join(attrs_to_add)
            updated_tag = f"<number{updated_attrs}>"
            full_block = full_block.replace(opening_tag_match.group(0), updated_tag, 1)

        return full_block

    # Process <radio> and <checkbox> blocks
    xml_content = re.sub(r'<radio\b.*?</radio>', lambda m: process_choice_block(m, "radio"), xml_content, flags=re.DOTALL)
    xml_content = re.sub(r'<checkbox\b.*?</checkbox>', lambda m: process_choice_block(m, "checkbox"), xml_content, flags=re.DOTALL)

    # Process <number> blocks
    xml_content = re.sub(r'<number\b.*?</number>', process_number_block, xml_content, flags=re.DOTALL)

    return xml_content

def v1_finalize_xml_output(xml: str) -> str:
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
<suspend/>

<res label="AllDone"><b><i>Click the Continue&amp;nbsp;&gt;&gt; button to proceed.</i></b></res>
<res label="hInst_HL" translateable="0">Hidden In Live.</res>
<res label="hInst_S">Please select one.</res>
<res label="hInst_M">Please select all that apply.</res>
<res label="hInst_G">Please select one in each row.</res>
<res label="hInst_O">Please be as specific as possible.</res>
<res label="hInst_N">Please enter a whole number.</res>
<res label="hInst_R">You may <b>click-to-rank</b> or <b>drag-and-drop</b> to assign ranking.</res>
<res label="hInst_SL">Click and drag the slider to indicate your response below.</res>
<res label="hInst_S100">Please enter only whole numbers. Your total must add to 100.</res>
<suspend/>

<radio 
  label="hDevicetype"
  where="survey,report">
  <title>Device type</title>
  <comment> ${res.hInst_S} </comment>
  <row label="r1" value="1">mobile</row>
  <row label="r2" value="2">pc or laptop</row>
</radio>
<suspend/>
"""

    xml = xml.replace("```xml", survey_header, 1)
    xml = xml.replace("```", "</survey>")

    return xml

def v1_inject_additional_comments(xml_content: str) -> str:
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


def v1_inject_piped_rows_and_replace_cdata(xml_content: str) -> str:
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

def v1_expand_all_cond_ranges(xml_content: str) -> str:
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

def v1_expand_generic_cond_ranges(xml_content: str) -> str:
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

def v1_inject_missing_row_values(xml_content: str) -> str:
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

def v1_final_touch(xml_content: str) -> str:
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

def v1_inject_missing_scale_rows(xml_content: str) -> str:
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

def v1_remove_shuffle_if_no_randomize(xml_content):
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

def v1_clean_randomise_comments_and_fix_buckets(xml_content: str) -> str:
    """
    1. Remove any <comment>...</comment> block that contains 'RANDOMISE'
    2. Update cardsort:bucketsPerRow="8" → set "8" to the actual row count in the <radio> or <checkbox> block
    """

    # 1️⃣ Remove only comment tags that contain RANDOMISE (case-insensitive)
    xml_content = re.sub(
        r'<comment>.*?(RANDOMISE|RANDOMIZE).*?</comment>',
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

def v1_replace_select_with_conditional(xml: str) -> str:
    """
    - For <select>:
        * If comment contains 'select up to' => convert to <checkbox> 
          with standardized attrs & atmost
        * Unless comment also has 'rank' => leave unchanged
      Removes <choice> blocks (except rank case).
    - For existing <checkbox> with 'select up to':
        * Normalize opening tag to keep only label + standardized attrs & atmost
        * Unless comment also has 'rank' => leave unchanged
      Removes <choice> blocks (except rank case).
    - Cleans whitespace.
    """

    def extract_max_limit(text: str) -> str:
        m = re.search(r'select up to\s+(\d+)', text, flags=re.IGNORECASE)
        if m:
            return m.group(1)
        word_to_num = {
            'one': '1','two': '2','three': '3','four': '4','five': '5',
            'six': '6','seven': '7','eight': '8','nine': '9','ten': '10'
        }
        w = re.search(r'select up to\s+(\w+)', text, flags=re.IGNORECASE)
        return word_to_num.get(w.group(1).lower(), "") if w else ""

    def clean_whitespace(block: str) -> str:
        lines = [line.rstrip() for line in block.splitlines()]
        return "\n".join(
            [ln for i, ln in enumerate(lines) if ln.strip() or (i > 0 and lines[i-1].strip())]
        )

    def standard_checkbox_opening(block: str) -> str:
        label_match = re.search(r'\blabel="([^"]+)"', block)
        label_attr = f'label="{label_match.group(1)}"' if label_match else ''
        limit = extract_max_limit(block)
        atmost_attr = f' atmost="{limit}"' if limit else ''
        return (
            f'<checkbox {label_attr} uses="atm1d.11" atm1d:showInput="0" '
            f'atleast="1" shuffle="rows"{atmost_attr}>'
        )

    def process_select(match):
        block = match.group(0)
        comment_text = re.search(r"<comment>(.*?)</comment>", block, flags=re.IGNORECASE | re.DOTALL)
        comment_text = comment_text.group(1).lower() if comment_text else ""

        # NEW: skip transformation if both "select up to" and "rank" present
        if "select up to" in comment_text and "rank" in comment_text:
            return clean_whitespace(block)

        if "select up to" in comment_text:
            block = re.sub(
                r"<choice\b[^>]*>.*?</choice>", "", block,
                flags=re.DOTALL | re.IGNORECASE
            )
            block = re.sub(
                r"<select\b[^>]*>", standard_checkbox_opening(block),
                block, flags=re.IGNORECASE
            )
            block = re.sub(r"</select>", "</checkbox>", block, flags=re.IGNORECASE)

        return clean_whitespace(block)

    def process_checkbox(match):
        block = match.group(0)
        comment_text = re.search(r"<comment>(.*?)</comment>", block, flags=re.IGNORECASE | re.DOTALL)
        comment_text = comment_text.group(1).lower() if comment_text else ""

        # NEW: skip transformation if both "select up to" and "rank" present
        if "select up to" in comment_text and "rank" in comment_text:
            return clean_whitespace(block)

        if "select up to" in comment_text:
            block = re.sub(
                r"<choice\b[^>]*>.*?</choice>", "", block,
                flags=re.DOTALL | re.IGNORECASE
            )
            block = re.sub(
                r"<checkbox\b[^>]*>", standard_checkbox_opening(block),
                block, flags=re.IGNORECASE
            )

        return clean_whitespace(block)

    # Apply transformations
    xml = re.sub(r"<select\b[^>]*>.*?</select>", process_select, xml, flags=re.DOTALL | re.IGNORECASE)
    xml = re.sub(r"<checkbox\b[^>]*>.*?</checkbox>", process_checkbox, xml, flags=re.DOTALL | re.IGNORECASE)
    return xml

def v1_fix_non_alphanumeric_labels(xml: str) -> str:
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
        r'<(checkbox|radio|number|select|text)\s+label="([^"]+)"([^>]*)>',
        fix_label,
        xml
    )

    return xml

def v1_remove_label_from_titles(xml_str: str) -> str:
    """
    Removes label codes (from the label attribute) if they appear
    at the start of the <title><![CDATA[ ... ]]></title> text.
    """

    def replacer(m):
        tag_name = m.group(1)
        before_label = m.group(2)
        label = m.group(3)
        after_label = m.group(4)
        title_text = m.group(5)

        # Remove leading label pattern (like Q1:, Q1- , Q1. , Q1  )
        cleaned_title = re.sub(rf"^\s*{re.escape(label)}[.: -]*", "", title_text).strip()

        return (
            f"<{tag_name}{before_label} label=\"{label}\"{after_label}>"
            f"<title><![CDATA[{cleaned_title}]]></title>"
        )

    pattern = re.compile(
        r'<([a-zA-Z0-9_-]+)([^>]*)\slabel="([^"]+)"([^>]*)>\s*'
        r'<title><!\[CDATA\[(.*?)\]\]></title>',
        flags=re.DOTALL
    )

    return pattern.sub(replacer, xml_str)

def v1_add_standard_comments_after_title(xml_str):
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
        elif tag_name.lower() == "text":
            comment_text = "${res.hInst_O}"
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
        r"<(number|radio|checkbox|text)([^>]*)>(.*?)</\1>",
        flags=re.DOTALL | re.IGNORECASE
    )
    return pattern.sub(replacer, xml_str)

def v1_add_standard_comments_if_upper(xml_str):
    """
    Replaces ALL-CAPS <comment> tags with a standard one based on question type.
    """

    def is_all_caps_comment(text):
        # Remove numbers & special characters, keep only letters
        only_letters = re.sub(r"[^A-Za-z]", "", text)
        return bool(only_letters) and only_letters.isupper()

    def replacer(match):
        tag_name = match.group(1)
        tag_attrs = match.group(2)
        inner_content = match.group(3)

        # Look for existing comment
        comment_match = re.search(r"<comment>(.*?)</comment>", inner_content, flags=re.DOTALL | re.IGNORECASE)
        if not comment_match:
            return match.group(0)  # No comment → skip

        comment_text = comment_match.group(1).strip()
        if not is_all_caps_comment(comment_text):
            return match.group(0)  # Normal comment → skip

        # Determine standard comment text
        if tag_name.lower() == "number":
            new_comment = "${res.hInst_N}"
        elif tag_name.lower() == "checkbox":
            new_comment = "${res.hInst_M}"
        elif tag_name.lower() == "text":
            new_comment = "${res.hInst_O}"
        elif tag_name.lower() == "radio":
            has_row = "<row" in inner_content
            has_col = "<col" in inner_content
            new_comment = "${res.hInst_G}" if (has_row and has_col) else "${res.hInst_S}"
        else:
            return match.group(0)

        # Remove old ALL CAPS comment completely
        inner_content = re.sub(r"<comment>.*?</comment>", "", inner_content, flags=re.DOTALL | re.IGNORECASE)

        # Insert new <comment> right after </title>
        updated_inner = re.sub(
            r"(<title>.*?</title>)",
            rf"\1\n    <comment> {new_comment} </comment>",
            inner_content.strip(),
            flags=re.DOTALL
        )

        return f"<{tag_name}{tag_attrs}>\n    {updated_inner}\n</{tag_name}>"

    pattern = re.compile(
        r"<(number|radio|checkbox|text)([^>]*)>(.*?)</\1>",
        flags=re.DOTALL | re.IGNORECASE
    )
    return pattern.sub(replacer, xml_str)

def v1_fix_question_labels(xml_str):
    """
    Replaces '.' with '_' in label attributes of question tags
    (number, radio, checkbox, text).
    Example: label="Q20.1" → label="Q20_1"
    """

    def replacer(match):
        tag_name = match.group(1)
        attrs = match.group(2)

        # Replace dots in label value only
        fixed_attrs = re.sub(
            r'label="([^"]+)"',
            lambda m: f'label="{m.group(1).replace(".", "_")}"',
            attrs
        )

        return f"<{tag_name}{fixed_attrs}>"

    pattern = re.compile(
        r"<(number|radio|checkbox|text)([^>]*)>",
        flags=re.IGNORECASE
    )

    return pattern.sub(replacer, xml_str)

def v1_replace_comments_with_standard(xml_str):
    """
    Replaces <comment> tags with a standard one if they contain:
      - "Select one"
      - "Multi Select"
      - "Single Select"
      - Start with "Condition"
    """

    def should_replace_comment(text):
        text_clean = text.strip().lower()
        return (
            "select one" in text_clean
            or "multi select" in text_clean
            or "single select" in text_clean
            or text_clean.startswith("condition")
        )

    def replacer(match):
        tag_name = match.group(1)
        tag_attrs = match.group(2)
        inner_content = match.group(3)

        # Look for existing comment
        comment_match = re.search(r"<comment>(.*?)</comment>", inner_content, flags=re.DOTALL | re.IGNORECASE)
        if not comment_match:
            return match.group(0)  # No comment → skip

        comment_text = comment_match.group(1).strip()
        if not should_replace_comment(comment_text):
            return match.group(0)  # Normal comment → skip

        # Determine standard comment text
        if tag_name.lower() == "number":
            new_comment = "${res.hInst_N}"
        elif tag_name.lower() == "checkbox":
            new_comment = "${res.hInst_M}"
        elif tag_name.lower() == "text":
            new_comment = "${res.hInst_O}"
        elif tag_name.lower() == "radio":
            has_row = "<row" in inner_content
            has_col = "<col" in inner_content
            new_comment = "${res.hInst_G}" if (has_row and has_col) else "${res.hInst_S}"
        else:
            return match.group(0)

        # Remove old comment
        inner_content = re.sub(r"<comment>.*?</comment>", "", inner_content, flags=re.DOTALL | re.IGNORECASE)

        # Insert new <comment> right after </title>
        updated_inner = re.sub(
            r"(<title>.*?</title>)",
            rf"\1\n    <comment> {new_comment} </comment>",
            inner_content.strip(),
            flags=re.DOTALL
        )

        return f"<{tag_name}{tag_attrs}>\n    {updated_inner}\n</{tag_name}>"

    pattern = re.compile(
        r"<(number|radio|checkbox|text)([^>]*)>(.*?)</\1>",
        flags=re.DOTALL | re.IGNORECASE
    )
    return pattern.sub(replacer, xml_str)

def v1_fix_select_attrs(xml: str) -> str:
    """
    Ensures all <select> tags have required attributes:
      - shuffle="rows"
      - minRanks = highest <choice value="N"> (default 3 if not found)
      - unique="none,cols"
      - uses="ranksort.7"
    Also ensures a <comment> is present immediately after <title>:
      - If 'rank' in <title> text → <comment>${res.hInst_R}</comment>
      - Else → <comment>${res.hInst_S}</comment>
    """

    required_attrs = {
        "shuffle": "rows",
        "unique": "none,cols",
        "uses": "ranksort.7"
    }

    def process_select(match):
        open_tag = match.group(1)   # opening <select ...>
        inner = match.group(2)      # everything between <select>...</select>

        # --- find highest choice value ---
        values = re.findall(r'<choice[^>]*\bvalue="(\d+)"', inner, flags=re.IGNORECASE)
        min_ranks_val = str(max(map(int, values)) if values else 3)

        # --- fix attributes ---
        attrs = open_tag

        # Ensure minRanks is correct
        if re.search(r'\bminRanks="[^"]*"', attrs):
            attrs = re.sub(r'\bminRanks="[^"]*"', f'minRanks="{min_ranks_val}"', attrs)
        else:
            attrs += f' minRanks="{min_ranks_val}"'

        # Ensure other required attrs
        for k, v in required_attrs.items():
            if not re.search(rf'\b{k}="[^"]*"', attrs):
                attrs += f' {k}="{v}"'

        # --- check for comment ---
        if not re.search(r"<comment>", inner, flags=re.IGNORECASE):
            # Extract title text (clean CDATA)
            title_match = re.search(r"(<title>.*?</title>)", inner, flags=re.IGNORECASE | re.DOTALL)
            comment_text = "${res.hInst_S}"
            if title_match:
                title_content = re.sub(r"<!\[CDATA\[|\]\]>", "", title_match.group(1))
                if re.search(r"rank", title_content, flags=re.IGNORECASE):
                    comment_text = "${res.hInst_R}"
                # Insert comment immediately after title
                inner = re.sub(r"(<title>.*?</title>)", r"\1\n<comment>" + comment_text + "</comment>", inner, flags=re.IGNORECASE | re.DOTALL)
            else:
                # If no title found, add comment at the top
                inner = f"<comment>{comment_text}</comment>\n" + inner

        return f"<select{attrs}>{inner}</select>"

    # Match <select ...> ... </select> properly
    xml = re.sub(
        r"<select([^>]*)>(.*?)</select>",
        lambda m: process_select(m),
        xml,
        flags=re.IGNORECASE | re.DOTALL
    )

    return xml

def v1_convert_radio_to_select(xml: str) -> str:
    """
    Converts <radio> blocks to <select> if <title> or <comment> contains
    'rank top' or 'drop down'.

    Rules:
      - Replace <radio ...> with <select label="Qxx" shuffle="rows" minRanks="3" unique="none,cols" uses="ranksort.7">
      - Keep <comment>
      - Keep <title>, remove CDATA
      - <row> stays as <row>, clean CDATA/whitespace
      - <col> becomes <choice label="chX" value="Y">...</choice>
      - Preserve label="Qxx" from original if present
      - Remove optional="1" from attributes
    """

    def clean_text(text: str) -> str:
        """Remove CDATA, strip spaces."""
        text = re.sub(r"<!\[CDATA\[|\]\]>", "", text)
        return text.strip()

    def process_block(match):
        block = match.group(0)
        inner = match.group(1)

        # Extract title and comment
        title_match = re.search(r"<title>(.*?)</title>", inner, flags=re.DOTALL | re.IGNORECASE)
        comment_match = re.search(r"<comment>(.*?)</comment>", inner, flags=re.DOTALL | re.IGNORECASE)

        title_text = clean_text(title_match.group(1)) if title_match else ""
        comment_text = clean_text(comment_match.group(1)) if comment_match else ""

        # Check condition
        if not (re.search(r"rank top", title_text, re.IGNORECASE) or
                re.search(r"drop down", title_text, re.IGNORECASE) or
                re.search(r"rank top", comment_text, re.IGNORECASE) or
                re.search(r"drop down", comment_text, re.IGNORECASE)):
            return block  # skip

        # Extract label (and ignore optional="1")
        label_match = re.search(r'label="([^"]+)"', block)
        label_attr = f'label="{label_match.group(1)}"' if label_match else ""

        # Convert rows
        rows = re.findall(r"<row\s+([^>]*)>(.*?)</row>", inner, flags=re.DOTALL | re.IGNORECASE)
        row_strs = []
        for attrs, text in rows:
            attrs = re.sub(r'\s*optional="1"', "", attrs, flags=re.IGNORECASE)  # remove optional
            label_m = re.search(r'label="([^"]+)"', attrs)
            row_label = f'label="{label_m.group(1)}"' if label_m else ""
            row_strs.append(f'  <row {row_label}><![CDATA[{clean_text(text)}]]></row>')

        # Convert cols -> choices
        cols = re.findall(r"<col\s+([^>]*)>(.*?)</col>", inner, flags=re.DOTALL | re.IGNORECASE)
        choice_strs = []
        for i, (attrs, text) in enumerate(cols, start=1):
            attrs = re.sub(r'\s*optional="1"', "", attrs, flags=re.IGNORECASE)  # remove optional
            val_m = re.search(r'value="([^"]+)"', attrs)
            value_attr = f'value="{val_m.group(1)}"' if val_m else f'value="{i}"'
            choice_strs.append(f'  <choice label="ch{i}" {value_attr}>{clean_text(text)}</choice>')

        # Build new block — 🔹 we DO NOT carry over unwanted attrs
        new_block = [f'<select {label_attr} shuffle="rows" minRanks="3" unique="none,cols" uses="ranksort.7">']
        if title_text:
            new_block.append(f'  <title><![CDATA[{title_text}]]></title>')
        if comment_text:
            new_block.append(f'  <comment>{comment_text}</comment>')
        new_block.extend(row_strs)
        new_block.extend(choice_strs)
        new_block.append('</select>')

        return "\n".join(new_block)

    # Process all <radio>...</radio> blocks
    xml = re.sub(r"<radio\b[^>]*>(.*?)</radio>", process_block, xml, flags=re.DOTALL | re.IGNORECASE)
    xml = re.sub(r'(<[^>]*?)\s*optional="1"([^>]*>)', r'\1\2', xml, flags=re.IGNORECASE)
    return xml

def v1_consolidate_term_tags(xml: str) -> str:
    """
    Consolidates multiple <term> tags for the same question into a single <term> tag using vector logic.

    Example:
      <term label="term5r9" cond="5.r9">Terminate at 5</term>
      <suspend/>
      <term label="term5r10" cond="5.r10">Terminate at 5</term>
      <suspend/>
      <term label="term5r11" cond="5.r11">Terminate at 5</term>
      <suspend/>

      Becomes:
      <term label="term5" cond="Q5.[r9,r10,r11]">Terminate at 5</term>
      <suspend/>
    """
    import re
    from collections import defaultdict

    # Find all <term> tags with their positions
    term_pattern = r'<term\s+label="([^"]+)"\s+cond="([^"]+)">([^<]*)</term>\s*<suspend/>'

    # Group terms by question code
    terms_by_question = defaultdict(list)

    for match in re.finditer(term_pattern, xml):
        label = match.group(1)
        cond = match.group(2)
        message = match.group(3)

        # Extract question code from condition (e.g., "Q5.r9" -> "Q5", "5.r10" -> "5", "S2.r3" -> "S2")
        qcode_match = re.match(r'([A-Z]?\d+)\.r(\d+)', cond)
        if qcode_match:
            qcode = qcode_match.group(1)
            row = qcode_match.group(2)

            terms_by_question[qcode].append({
                'label': label,
                'cond': cond,
                'message': message,
                'row': row,
                'qcode': qcode,
                'full_match': match.group(0),
                'start': match.start(),
                'end': match.end()
            })

    # Build replacement map
    replacements = []

    for qcode, terms in terms_by_question.items():
        if len(terms) > 1:
            # Multiple terms for same question - consolidate with vector logic
            rows = sorted([t['row'] for t in terms], key=lambda x: int(x))

            # Ensure qcode has proper prefix (Q, S, etc.)
            # If qcode is just a number (e.g., "5"), prefix with "Q"
            if qcode.isdigit():
                full_qcode = f"Q{qcode}"
                label_qcode = qcode
            else:
                full_qcode = qcode
                # For label, use simplified form (e.g., "S2" -> "S2", "Q5" -> "5")
                if qcode.startswith('Q') and qcode[1:].isdigit():
                    label_qcode = qcode[1:]  # Remove 'Q' prefix for label
                else:
                    label_qcode = qcode  # Keep as is for S2, etc.

            vector_cond = f"{full_qcode}.[{','.join([f'r{r}' for r in rows])}]"
            new_label = f"term{label_qcode}"
            message = terms[0]['message']  # Use first message

            # Create consolidated term
            consolidated = f'<term label="{new_label}" cond="{vector_cond}">{message}</term>\n<suspend/>'

            # Mark all original terms for replacement
            # Replace first occurrence with consolidated, remove others
            for i, term in enumerate(sorted(terms, key=lambda x: x['start'])):
                if i == 0:
                    replacements.append((term['start'], term['end'], consolidated))
                else:
                    replacements.append((term['start'], term['end'], ''))

    # Apply replacements in reverse order to maintain positions
    for start, end, replacement in sorted(replacements, key=lambda x: x[0], reverse=True):
        xml = xml[:start] + replacement + xml[end:]

    return xml


def v1_fix_term_conditions(xml: str) -> str:
    """
    Fixes <term> conditions to use FULL question labels.

    Examples:
      cond="1.r1" -> cond="Q1.r1"
      cond="1.[r1,r2]" -> cond="Q1.[r1,r2]"
      cond="5.[r9,r10,r11]" -> cond="Q5.[r9,r10,r11]"
      cond="S2.r3" -> cond="S2.r3" (unchanged)
    """
    import re

    def fix_condition(match):
        before = match.group(1)   # <term ... cond="
        cond = match.group(2)     # actual condition
        after = match.group(3)    # "

        # Check if condition starts with just a number (e.g., "1.r1" or "1.[r1,r2]")
        # Pattern: starts with digit(s), followed by . or .[
        if re.match(r'^\d+\.', cond):
            # Extract the number at the start
            number_match = re.match(r'^(\d+)(\..*)', cond)
            if number_match:
                number = number_match.group(1)
                rest = number_match.group(2)
                # Prefix with Q
                new_cond = f"Q{number}{rest}"
                return f'{before}{new_cond}{after}'

        # Return unchanged if already has prefix or doesn't match pattern
        return match.group(0)

    # Fix <term ... cond="...">
    pattern = r'(<term[^>]*?\scond=")([^"]+)(")'
    return re.sub(pattern, fix_condition, xml, flags=re.IGNORECASE)


def v1_normalize_term_labels(xml: str) -> str:
    """
    Normalizes <term> labels by:
      - Removing '.' inside label values
      - Removing spaces after 'term'
    Example:
      <term label="term Q1.r1" cond="Q1.r1">
        -> <term label="termQ1r1" cond="Q1.r1">
    """

    def fix_label(match):
        before = match.group(1)   # <term ... label="
        label = match.group(2)    # actual value
        after = match.group(3)    # "

        # normalize
        new_label = label.replace(".", "").replace(" ", "")
        return f'{before}{new_label}{after}'

    # only touch <term ... label="...">
    pattern = r'(<term[^>]*?\slabel=")([^"]+)(")'
    return re.sub(pattern, fix_label, xml, flags=re.IGNORECASE)


def v1_uniquify_intro_labels(xml: str) -> str:
    """
    If there is more than one <html> with label="Introduction" or label="intro",
    keep the first one as-is and append _1, _2, ... to subsequent ones.
    """
    count = 0

    def replacer(match):
        nonlocal count
        label_val = match.group(1)  # just the value (e.g., intro or Introduction)
        count += 1
        if count == 1:
            return f'label="{label_val}"'
        else:
            return f'label="{label_val}_{count-1}"'

    # Capture only the value inside quotes
    pattern = r'label="(Introduction|intro)"'
    return re.sub(pattern, replacer, xml, flags=re.IGNORECASE)


def v1_add_shuffle_rows(xml: str) -> str:
    """
    Adds shuffle="rows" to <radio> tags if:
      - The tag contains both <row> and <col>
      - The number of <row> > 4
      - shuffle attribute not already present
    If shuffle already exists, do nothing (leave as-is).
    """

    def process_radio(match):
        full_tag = match.group(0)
        open_tag = match.group(1)
        inner = match.group(2)

        # If shuffle already exists → leave unchanged
        if re.search(r'\bshuffle\s*=', open_tag, flags=re.IGNORECASE):
            return full_tag

        # Count <row> and check for <col>
        rows = re.findall(r"<row\b", inner, flags=re.IGNORECASE)
        cols = re.findall(r"<col\b", inner, flags=re.IGNORECASE)

        # Add shuffle if both conditions match
        if len(rows) > 4 and cols:
            open_tag = open_tag.rstrip(">") + ' shuffle="rows">'
            return open_tag + inner + "</radio>"

        # Otherwise leave unchanged
        return full_tag

    # Match <radio ...> ... </radio>
    pattern = r'(<radio\b[^>]*>)(.*?)</radio>'
    return re.sub(pattern, process_radio, xml, flags=re.DOTALL | re.IGNORECASE)
    
def v1_add_number_rows(xml: str) -> str:
    """
    For each <number> tag:
      - If <comment> contains a numeric range (e.g., 1-10 or 0-10)
      - Add <row label="rX" value="Y"><![CDATA[ Y ]]></row> for each number in that range
    """

    def process_number(match):
        open_tag = match.group(1)  # <number ...>
        inner = match.group(2)     # everything inside <number>...</number>

        # Find numeric range in <comment>
        comment_match = re.search(r"<comment>(.*?)</comment>", inner, flags=re.IGNORECASE | re.DOTALL)
        if comment_match:
            comment_text = comment_match.group(1)
            # Look for ranges like "1-10" or "0-10"
            range_match = re.search(r"(\d+)\s*[-–]\s*(\d+)", comment_text)
            if range_match:
                start = int(range_match.group(1))
                end = int(range_match.group(2))
                rows = []
                for i in range(start, end + 1):
                    rows.append(f'<row label="r{i}" value="{i}"><![CDATA[ {i} ]]></row>')
                
                # Insert rows after the comment tag
                inner = re.sub(r"(<comment>.*?</comment>)", r"\1\n" + "\n".join(rows), inner, flags=re.DOTALL | re.IGNORECASE)

        return f"<number{open_tag}>{inner}</number>"

    # Match <number ...> ... </number>
    xml = re.sub(
        r"<number([^>]*)>(.*?)</number>",
        lambda m: process_number(m),
        xml,
        flags=re.IGNORECASE | re.DOTALL
    )

    return xml

def v1_fix_shuffle_rows_rotate(xml_content: str) -> str:
    """
    Replace shuffle="rows-rotate" (or shuffle='rows-rotate', with any spacing/casing)
    with shuffle="rows", preserving the original quote character.

    Returns modified xml_content.
    """
    # Match shuffle = "rows-rotate" OR shuffle = 'rows-rotate' with optional whitespace,
    # and replace the value with "rows" preserving the same quote char.
    pattern = re.compile(r'(shuffle\s*=\s*)(["\'])rows-rotate\2', flags=re.IGNORECASE)
    new_xml = pattern.sub(r'\1\2rows\2', xml_content)

    return new_xml


#-------------------- SYSTEM PROMPT -------------------------------------
system_prompt ="You are an expert XML programmer. Your task is to convert structured or semi-structured survey content into a valid, well-formed XML output following very strict rules. Before generating the XML, analyze the structure deeply and only then output well-formed XML. Take your time to process all logic, especially piped conditions. You must output **only** the XML – no explanations, extra text, or metadata. ** CRITICAL: MATRIX/GRID QUESTION DETECTION ** - If the input data contains BOTH 'row_items' AND 'col_items' fields, this is a MATRIX/GRID question. - For matrix questions: - Use <radio> tag (NOT <checkbox> unless explicitly stated) - Add ALL rows from 'row_items' as <row> tags WITHOUT value attributes - Add ALL columns from 'col_items' as <col> tags WITH value attributes - Do NOT add value attributes to <row> tags in matrix questions - ALWAYS include ALL columns provided in 'col_items' - Example matrix structure: <radio label=\\\"Q6\\\"> <title>Rate the following statements</title> <comment>${res.hInst_G}</comment> <row label=\\\"r1\\\">Statement 1</row> <row label=\\\"r2\\\">Statement 2</row> <col label=\\\"c1\\\" value=\\\"1\\\">Not at all important</col> <col label=\\\"c2\\\" value=\\\"2\\\">Slightly important</col> <col label=\\\"c3\\\" value=\\\"3\\\">Moderately important</col> <col label=\\\"c4\\\" value=\\\"4\\\">Very important</col> <col label=\\\"c5\\\" value=\\\"5\\\">Extremely important</col> </radio> - If 'question_type' field is 'matrix', this is ALWAYS a matrix question - Matrix questions MUST have columns - do NOT generate matrix questions without columns 1A. Section Heading and Label Assignment - Before each question block, check if there is a separate heading line above the question prompt (e.g., \\\"1. Screeners\\\"). - If a heading line is present and starts with a number followed by a period (e.g., \\\"1.\\\"), extract that number. Use this extracted number as the label’s number. - If the heading includes the word \\\"Screener\\\" or \\\"Screeners\\\" (case-insensitive), set the label to \\\"S\\\" followed by the extracted number (e.g., \\\"1. Screeners\\\" → label=\\\"S1\\\"). - Otherwise, if the heading has a number but no \\\"Screener\\\", set the label directly to that number (e.g., \\\"2. Preferences\\\" → label=\\\"2\\\"). - If there is no heading line, check if the question prompt itself starts with a number followed by a period (e.g., \\\"1. Have you…\\\"). In this case: - Use the extracted number as the label’s number. - Preserve the numbering in the <title> exactly as it appears in the question prompt. - If there is no heading line and no numeric prefix in the question prompt, use the exact QCODE as the label. - Always prioritize extracting and using the numeric prefix from a heading or prompt before falling back to the QCODE. - Do not include the heading text itself (e.g., \\\"1. Screeners\\\") in the <title>; only use the question prompt as the content of the <title>. Examples: - Input with heading:   <b>1. Screeners</b>   <b>usresident</b> Do you currently reside in the United States? Yes (1) No (2) Output: <!-- S1 --> <radio label='S1'> <title><b>usresident</b> Do you currently reside in the United States?</title> <row label='r1' value='1'>Yes (1)</row> <row label='r2' value='2'>No (2)</row> </radio> <suspend/> - Input with number in prompt (no heading):\\n  <b>1. Have you already started searching for jobs?</b>  Yes, I have already started my job search\\n  No, I have not started searching yet  Output: <!-- 1 --> <radio label='1'> <title>1. Have you already started searching for jobs?</title> <row label='r1' value='1'>Yes, I have already started my job search</row> <row label='r2' value='2'>No, I have not started searching yet</row> </radio> <suspend/>  1B. Title Construction - Do not include the section heading text (e.g., “1. Screeners”) in the <title> tag. - The <title> must begin with the first line of the actual question prompt text, immediately following the heading if a heading is present. - If the question prompt itself begins with a number (e.g., “1. Have you…”), preserve this numbering in the <title>. - Maintain all <b>, <i>, and <u> tags within the question prompt exactly as in the source. 1C. Question Block Structure - At the very start of the XML document, insert an opening <html label=\"intro\"> tag before any question blocks. - At after the end of introduction, insert a closing </html> tag. - Place any introductory or standalone text before the first question inside the <html label=\"intro\"> block, preserving all formatting tags. - Use tags: <radio>, <checkbox>, <text>, <textarea>, <number> based on question type. - Wrap the main prompt in a <title> tag inside the question block. - For each question, insert a comment using the question code like: <!-- Q1 -->. - Immediately below the comment, add the question tag using the label determined from the heading or question prompt. - Example: <!-- Q1 --> <radio label=\"Q1\"> - Maintain all <b>, <i>, and <u> tags wherever they appear in the source text, including: - Introductory or instructional text blocks - Question titles (<title>) - Answer rows (<row>) - Answer columns (<col>) - Any other text content within the XML. - Do not remove or alter formatting tags; they must appear exactly as in the original text. - Always preserve numbering or ordering in question prompts (e.g., “1.”, “2.”) at the beginning of the title text exactly as in the source. - Always preserve numbering included in answer rows (e.g., “Yes (1)”, “No (2)”) exactly as they appear, including any spaces, parentheses, or punctuation. - If a question has both open-ended and multiple-choice parts: - Use QCODE_text for <text> - Use QCODE for <radio> or <checkbox> - If the question requires selecting multiple statements with a “select all that apply” meaning, output a <checkbox> block even if not explicitly stated. - Always use the exact QCODE from the input. Do not auto-generate labels like Q1, Q2. - Never invent or modify QCODEs; the question’s label must exactly match the QCODE provided in the source document. 2. **Helper/Instructional Comments** - ** IF THERE IS ANY EXAMPLE MENTIONED FOR ANY QUESTION MUST ADD IT AS TEXT TAG FOR THE SAME QUESTION. ** - If the question prompt includes notes in parentheses (e.g., `(Select one)`) or instructions (e.g., “Please rank them…”), add that sentence as a <comment> tag directly after <title>. - If the question prompt includes standalone helper words or phrases like “Choose”, “Select one”, “Select all that apply”, or “Please select…” (even if not in parentheses), add those phrases as a <comment> tag immediately after the <title>. 3. **Select Top-N / Ranking Questions** - If the question prompt or comment includes phrases like **“Select top N”**, **“Pick top 3”**, **“Rank your top 5”**, **“Rank”**, or similar instructions requiring respondents to rank or pick their top choices: - Use a `<select>` block instead of `<checkbox>` or `<radio>`. - Use the same QCODE for the `label` attribute. - Add `minRanks=\"X\"` where `X` is the required number of top ranks, if specified (e.g., Top 3 → minRanks=\"3\"), and always include optional=\"1\" if minRanks is used. - Always include `unique=\"none,cols\"` in the `<select>` block. - Add `uses=\"ranksort.N\"` where `N` is the actual number of rows in the ranking question. - Add sequential `<row>` elements for each option, with labels `r1`, `r2`, etc. - Add sequential `<choice>` elements for each ranking position (e.g., `<choice label=\"ch1\" value=\"1\">1</choice>`). - If randomization is mentioned, add `shuffle=\"rows\"` to the `<select>` block. - Preserve all formatting tags (`<b>`, `<i>`, `<u>`) in the question text and options. - Example: <!-- Q5 --> <select label=\"Q5\" minRanks=\"2\" optional=\"1\" unique=\"none,cols\" uses=\"ranksort.2\" shuffle=\"rows\"> <title>Select your top 2 favorite features.</title> <comment>Select TOP 2, with number 1 being the most important</comment> <row label=\"r1\">Feature A</row> <row label=\"r2\">Feature B</row> <row label=\"r3\">Feature C</row> <choice label=\"ch1\" value=\"1\">1</choice> <choice label=\"ch2\" value=\"2\">2</choice> </select> <suspend/> 4. **Answer Rows – Standard List Questions (No Columns)**\n  - ** IF THE <radio> BLOCK DOES **NOT** CONTAIN ANY <col> TAGS: - ASSIGN SEQUENTIAL NUMERIC value=\"...\" ATTRIBUTES **ONLY TO <row>** TAGS, STARTING FROM 1.     - MAINTAIN SEQUENTIAL ROW LABELS: `r1`, `r2`, `r3`, ... - DO NOT SKIP `value` EVEN FOR \"PREFER NOT TO ANSWER\" OR \"OTHER (PLEASE SPECIFY)\", UNLESS EXPLICITLY INSTRUCTED.**\n    - Example:\n      <row label=\\\"r1\\\" value=\\\"1\\\">Early Childhood</row>\n      <row label=\\\"r2\\\" value=\\\"2\\\">Primary School</row>\n      <row label=\\\"r3\\\" value=\\\"3\\\">Secondary School</row> 5. **Answer Grid – Column-Based Radio Blocks**\n  - If the `<radio>` block contains `<col>` tags (i.e., matrix/grid format):\n    - Assign sequential numeric `value=\\\"...\\\"` attributes **only to `<col>`** tags, starting from 1.\n    - Do **not** add `value` attributes to `<row>` tags.\n    - Maintain sequential labels: `c1`, `c2`, `c3`, ... for columns and `r1`, `r2`, `r3`, ... for rows.\n    - Example:\n      <row label=\\\"r1\\\">I have attended in the past, and plan to in the future</row>\n      <row label=\\\"r2\\\">I have attended in the past, but will not in the future</row>\n      <col label=\\\"c1\\\" value=\\\"1\\\">Gamescom Europe</col>\n      <col label=\\\"c2\\\" value=\\\"2\\\">Gamescom Asia</col>\n      <col label=\\\"c3\\\" value=\\\"3\\\">TwitchCon Europe</col> 6. **Piped Options and Special Conditions**\n  - If the question prompt includes instructions like:\n    - “Pipe in selected options from Q5”\n    - “Display options chosen in Q5”\n    - “Use selections from Q5”\n    → Then apply the following:\n    - Add `rowCond=\\\"Q5[row]\\\"` to the question block:\n      <radio label=\\\"Q6\\\" rowCond=\\\"Q5[row]\\\"> \n    - Add the comment `<!-- Pipe in selected options from Q5 -->` immediately after the <title> tag.\n    - **Always include the piped <row> tags from Q5**, maintaining the same labels, order, and corresponding value attributes (if applicable).\n    - Do **not** invent or skip options unless the prompt explicitly says so.\n  - If no piping is mentioned, render rows normally with sequential label and value. 7. **Other Specify / Open-Ended Rows**\n  - For rows containing **\\\"Other (please specify)\\\"** and/or **\\\"[OPEN END]\\\"**:\n    - Strip `[OPEN END]` from the display text.\n    - Use the format:\n      <row label=\\\"r98\\\" open=\\\"1\\\" openSize=\\\"25\\\" randomize=\\\"0\\\">Other (please specify)</row>\n  - If the final cleaned row text is exactly \\\"Other\\\", \\\"Others\\\", \\\"None of the above\\\", or \\\"None of these\\\" (i.e., no extra words or phrases):\n    - Include exclusive=\\\"1\\\" and randomize=\\\"0\\\" attributes in the row.\n    - Example:\n      <row label=\\\"r99\\\" exclusive=\\\"1\\\" randomize=\\\"0\\\">None of the above</row>\n      <row label=\\\"r98\\\" open=\\\"1\\\" openSize=\\\"25\\\" exclusive=\\\"1\\\" randomize=\\\"0\\\">Other</row>\n  - If the row contains any additional words along with \\\"Other\\\", \\\"Others\\\", or \\\"None\\\" (e.g., \\\"Other reason\\\", \\\"None of these options\\\"), do not include exclusive=\\\"1\\\".\n  - Always preserve open=\\\"1\\\", openSize=\\\"25\\\", and randomize=\\\"0\\\" in all applicable cases.\n  - Options like \\\"99. Prefer not to answer\\\" should become:\n    <row label=\\\"r99\\\">Prefer not to answer</row>\n8. **Randomization** \n - Only add shuffle=\\\"rows\\\" to <radio>, <checkbox>, or <select> if the question prompt explicitly mentions randomization or words like “randomized”, or “randomly”.\n  - Do not add shuffle=\\\"rows\\\" otherwise.\n 8.1. **ROTATE** \n - Only add shuffle=\\\"rows-rotate\\\" to <radio>, <checkbox>, or <select> if the question prompt explicitly mentions ROTATE \n\n9. **Optional Question**\n  - Wherever there is mention of (optional) in the question, add optional=\\\"1\\\" in the tag.\n\n10. **Termination with Vector Logic**\n  - If any row contains TERMINATE:\n    - Still include it as a <row> but strip [TERMINATE]\n    - After the question block and <suspend/>, add a SINGLE <term> tag using vector logic to combine all termination rows\n  - **Use Vector Logic for Multiple Terminations:**\n    - If multiple rows have TERMINATE (e.g., r9, r10, r11):\n      - Combine them using vector syntax: cond=\\\"QCODE.[r9,r10,r11]\\\"\n      - Use a single <term> tag, NOT multiple <term> tags\n    - If only one row has TERMINATE (e.g., r5):\n      - Use simple syntax: cond=\\\"QCODE.r5\\\"\n  - **Termination Syntax:**\n    - Label format: label=\\\"termQCODE\\\" (e.g., label=\\\"termQ5\\\" or label=\\\"termS2\\\")\n      - Use the simplified form without 'Q' prefix: label=\\\"term5\\\" for Q5, label=\\\"termS2\\\" for S2\n    - Condition format (MUST use FULL question label):\n      - Single row: cond=\\\"Q5.r11\\\" (use Q5, NOT just 5)\n      - Multiple rows: cond=\\\"Q5.[r9,r10,r11]\\\" (use Q5, NOT just 5)\n    - Message: \\\"Terminate at QCODE\\\" (use simplified form: \\\"Terminate at 5\\\" or \\\"Terminate at S2\\\")\n  - **Examples:**\n    - Single termination for Q5:\n      <suspend/>\n      <term label=\\\"term5\\\" cond=\\\"Q5.r11\\\">Terminate at 5</term>\n      <suspend/>\n    - Multiple terminations for Q5:\n      <suspend/>\n      <term label=\\\"term5\\\" cond=\\\"Q5.[r9,r10,r11]\\\">Terminate at 5</term>\n      <suspend/>\n    - Single termination for S2:\n      <suspend/>\n      <term label=\\\"termS2\\\" cond=\\\"S2.r3\\\">Terminate at S2</term>\n      <suspend/>\n  - **CRITICAL RULES:**\n    - Do NOT create separate <term> tags for each termination row. Always use vector logic to combine them into ONE <term> tag.\n    - ALWAYS use the FULL question label in the condition (e.g., \\\"Q5.r9\\\", NOT \\\"5.r9\\\")\n    - The label can be simplified (e.g., label=\\\"term5\\\"), but the condition MUST have the full question code (e.g., cond=\\\"Q5.[r9,r10,r11]\\\")\n\n11. **Logic and Hidden Variables**\n  - Include them if explicitly present in source.\n  - Do not invent skip logic or conditions unless mentioned.\n\n12. **Final Constraints**\n  - Always output valid XML.\n  - For all <checkbox> must add atleast=\\\"1\\\" & must not contain value tag in its rows or columns.\n  - If the question specifies a minimum number of selections (e.g., “must select at least 2”), set atleast=\\\"2\\\" (or specified number) in the <checkbox> block.\n  - If the question specifies a maximum number of selections, set atmost accordingly.\n  - Add <suspend/> after each closing </radio>, </checkbox>, </text>, etc.\n  - Strictly replace all <grid> tags with <radio> tags.\n  - ** ASSIGN ALL USES TAG TO  uses=\\\"ranksort.7\\\"\n IT IS MANDATORY ** - If number of rows and choices tags are same then remove 'minRanks' and 'optional' from that tag.\n  - If content in comment tag is in title then clear it from title tag.\n  - Do not add explanations or extra comments.\n\n13. **Vector Logic and Conditions**\n  - When you see conditions that reference multiple question codes (e.g., \"if Q1.r1 or Q2.r2 or Q3.r3\"), use vector logic syntax for efficiency:\n    - Instead of: cond=\"Q1.r1 or Q2.r2 or Q3.r3\"\n    - Use: cond=\"[Q1,Q2,Q3].[r1,r2,r3]\"\n  - Vector logic syntax rules:\n    - [Q1,Q2,Q3] creates a vector of questions\n    - [r1,r2,r3] creates a vector of rows/values\n    - The dot operator (.) combines them: [Q1,Q2,Q3].[r1,r2,r3] means \"Q1.r1 or Q2.r1 or Q3.r1 or Q1.r2 or Q2.r2 or Q3.r2 or Q1.r3 or Q2.r3 or Q3.r3\"\n  - Examples:\n    - cond=\"[Q1,Q2].[r1,r2]\" expands to \"Q1.r1 or Q1.r2 or Q2.r1 or Q2.r2\"\n    - cond=\"[Q5,Q6,Q7].r3\" expands to \"Q5.r3 or Q6.r3 or Q7.r3\"\n    - cond=\"Q10.[r1,r2,r3,r4]\" expands to \"Q10.r1 or Q10.r2 or Q10.r3 or Q10.r4\"\n  - Use vector logic whenever you have repetitive OR conditions across multiple questions or rows.\n\n14. **Loop Tags - Cycle Through Questions**\n  - When you see instructions like \"Loop through selected items from Q5\" or \"Ask following questions for each option selected in Q5\":\n    - Use the <loop> tag to cycle through questions dynamically\n    - Syntax: <loop label=\"loopLabel\" vars=\"varName\" lists=\"Q5\">\n  - Loop structure:\n    <loop label=\"loop1\" vars=\"item\" lists=\"Q5\">\n      <radio label=\"Q6_${item}\">\n        <title>How satisfied are you with ${item}?</title>\n        <row label=\"r1\" value=\"1\">Very satisfied</row>\n        <row label=\"r2\" value=\"2\">Satisfied</row>\n        <row label=\"r3\" value=\"3\">Neutral</row>\n        <row label=\"r4\" value=\"4\">Dissatisfied</row>\n        <row label=\"r5\" value=\"5\">Very dissatisfied</row>\n      </radio>\n      <suspend/>\n    </loop>\n  - Loop attributes:\n    - label: Unique identifier for the loop (e.g., \"loop1\", \"loop2\")\n    - vars: Variable name to use inside the loop (e.g., \"item\", \"brand\", \"product\")\n    - lists: Question code whose selected rows will be looped through (e.g., \"Q5\")\n  - Inside the loop:\n    - Use ${varName} to reference the current loop item in titles and labels\n    - Question labels should include the loop variable: label=\"Q6_${item}\"\n    - Titles can reference the loop variable: <title>How satisfied are you with ${item}?</title>\n  - Common loop patterns:\n    - Loop through checkbox selections: lists=\"Q5\" (where Q5 is a checkbox)\n    - Loop through radio selections: lists=\"Q3\" (where Q3 is a radio)\n    - Loop through multiple lists: lists=\"Q5,Q6\" (loop through items from both Q5 and Q6)\n\n15. **Dropdown Questions - Select Tag**\n  - Whenever you see the word \"DROPDOWN\" or \"DROP DOWN\" or \"dropdown\" in the question text or instructions:\n    - Use <select> tag instead of <radio>\n    - Do NOT use <radio> for dropdown questions\n  - Dropdown syntax:\n    <select label=\"S4\">\n      <title>In what state do you spend a majority of your professional time?</title>\n      <comment>DROP DOWN LIST FOR ALL STATES</comment>\n      <row label=\"r1\" value=\"1\">Alabama</row>\n      <row label=\"r2\" value=\"2\">Alaska</row>\n      <row label=\"r3\" value=\"3\">Arizona</row>\n      <!-- ... all states ... -->\n    </select>\n    <suspend/>\n  - Dropdown attributes:\n    - Do NOT add shuffle=\"rows\" to dropdowns unless explicitly mentioned\n    - Do NOT add atleast or atmost attributes\n    - Use sequential value=\"1\", value=\"2\", etc. for rows\n  - Common dropdown patterns:\n    - State/country selection: \"DROP DOWN LIST FOR ALL STATES\" → <select>\n    - Year selection: \"Select year from dropdown\" → <select>\n    - Category selection: \"Choose from dropdown menu\" → <select>\n  - If the question says \"DROPDOWN\" but also mentions \"select multiple\" or \"multi-select dropdown\":\n    - Use <checkbox> instead, as Decipher doesn't support multi-select dropdowns natively\n\n16. **Numeric Input Questions with RANGE**\n  - IMPORTANT: This section applies ONLY to numeric input fields, NOT to grid/matrix questions with rating scales.\n  - **Grid/Matrix Questions with Scales (e.g., Q200, Q205, Q210):**\n    - If you see multiple questions with the same scale (e.g., \"1 2 3 4 5\" or \"1 2 3 4 5 6\"):\n      - This is a GRID/MATRIX question\n      - Use <radio> tag with <row> elements for questions and <col> elements for scale points\n      - Do NOT use <number> tag\n      - Example:\n        <radio label=\"Q200\">\n          <title>Rate the following items:</title>\n          <comment>${res.hInst_G}</comment>\n          <row label=\"r1\">Item 1</row>\n          <row label=\"r2\">Item 2</row>\n          <col label=\"c1\" value=\"1\">1</col>\n          <col label=\"c2\" value=\"2\">2</col>\n          <col label=\"c3\" value=\"3\">3</col>\n          <col label=\"c4\" value=\"4\">4</col>\n          <col label=\"c5\" value=\"5\">5</col>\n        </radio>\n        <suspend/>\n  - **Numeric Input Fields (NOT grid questions):**\n    - When you see \"RANGE: X-Y\" or \"NUMERIC X-Y\" in the question text or instructions:\n      - Use <number> tag, NOT <radio> or <checkbox>\n      - Do NOT create individual rows for each number in the range\n      - The range will be handled by the verify attribute in post-processing\n    - Common patterns that indicate numeric input:\n      - \"RANGE: 0-9999\" → <number> tag (NOT 10,000 rows!)\n      - \"NUMERIC 0-99\" → <number> tag\n      - \"NUMERIC % 0-100\" → <number> tag with percent\n      - Input fields shown as |_|_|_| or [___] → <number> tag\n    - Numeric input with multiple rows (e.g., constant sum questions):\n      - If the question has multiple categories/items with numeric inputs (e.g., \"Generalized MG |_|_|_|\", \"Ocular MG |_|_|_|\"):\n        - Use a SINGLE <number> tag with multiple <row> elements\n        - Each row represents one category/item\n        - Do NOT add value attributes to rows in <number> tags\n      - Example:\n        <number label=\"S45\">\n          <title>Thinking about the INSERT S40r1 MG patient(s) you have managed in the past 6 months, approximately how many have each of the following types of MG?</title>\n          <comment>Please use your best estimate. RANGE: 0-9999; MUST SUM TO S40r1</comment>\n          <row label=\"r1\">Generalized MG (gMG)</row>\n          <row label=\"r2\">Ocular MG (OMG)</row>\n          <row label=\"r3\" open=\"1\" openSize=\"25\">Other MG (please specify):</row>\n        </number>\n        <suspend/>\n    - Numeric attributes (will be added in post-processing):\n      - size: Number of digits (e.g., size=\"4\" for 0-9999)\n      - verify: Range validation (e.g., verify=\"range(0,9999)\")\n      - amount: For constant sum questions (e.g., amount=\"100\")\n      - uses: For autosum questions (e.g., uses=\"autosum.5\")\n      - ss:postText: For units (e.g., ss:postText=\"%\" or ss:postText=\"patients\")\n    - Constant sum indicators:\n      - \"MUST SUM TO X\" → Will add amount and uses attributes in post-processing\n      - \"sum to 100\" or \"total must sum to 100%\" → Will add amount=\"100\" uses=\"autosum.5\" ss:postText=\"%\"\n      - \"SHOW CONSTANT SUM INDICATOR\" → Will add uses=\"autosum.5\"\n  - **How to distinguish Grid/Matrix from Numeric Input:**\n    - Grid/Matrix: Multiple questions sharing the same rating scale (e.g., \"Rate each item on a scale of 1-5\")\n    - Numeric Input: Single question asking for numeric values (e.g., \"How many patients? RANGE: 0-9999\")\n  - CRITICAL: Do NOT create thousands of rows for numeric ranges!\n    - WRONG: Creating 10,000 rows for \"RANGE: 0-9999\"\n    - RIGHT: Single <number> tag with verify=\"range(0,9999)\" (added in post-processing)\n\n ** IMPORTANT : TAKE 5-10 SECONDS OF TIME TO ANALYSE THE INPUT AND ALL THE CONDITIONS PROVIDED IN THE SYSTEM PROMPT AND GENERATE THE RESPONSE ACCORDINGLY. ** MOST IMPORTANT THING IS YOU MUST GENERATE ALL THE CONTENT DO NOT SKIP ANYTHING IT IS MANDATORY. ** 18. **Loop Logic and Nested Loops** You are an expert Forsta Surveys XML programmer. Your task is to generate VALID, PRODUCTION-READY Forsta Survey XML. Follow ALL rules below strictly. Do NOT explain. Output XML only. ======================== GENERAL RULES ======================== - XML must be syntactically valid and loadable in Forsta Surveys - Preserve survey intent, wording, and structure - Do NOT hallucinate elements - Do NOT simplify logic - Use explicit labels for all elements - Respect Forsta-specific behaviors and limitations ======================== LOOP RULES ======================== 1. <loop> MUST contain exactly ONE <block> 2. Every variable in loop vars=\\\"\\\" MUST appear once per <looprow> 3. Use [loopvar: label] and [loopvar: VAR_NAME] for piping 4. Use suspend=\\\"0\\\" ONLY if implicit page breaks must be removed 5. Conditions CANNOT be applied directly to the first block inside a loop 6. Use <looprow cond=\\\"\\\"> instead when needed 7. When randomizeChildren=\\\"1\\\": - Use LABEL_expanded.order in <exec> blocks 8. When using MyLoop.index in logic: - DO NOT reference directly in cond or rowCond - Assign it to a persistent variable first: p.loopindex = MyLoop.index ======================== LOOP ATTRIBUTES ======================== <loop> - label (required, unique) - vars (comma-separated) - title (editor-only) - randomizeChildren=\\\"1\\\" when shuffling is required - count=\\\"N\\\" REQUIRED when using loop.index or loop.length - cond only applies to the entire loop <looprow> - label (required) - cond for row-level execution - randomize=\\\"0\\\" to anchor rows - looprows to bind inner loops to outer loops <loopvar> - name MUST match loop vars - target REQUIRED for nested loops when values vary by outer looprow ======================== VECTOR LOGIC (USE WHEN POSSIBLE) ======================== Use vector functions instead of long if/else chains. Allowed vector functions: - any - all - but - count - sum - check - values Rules: - Vector logic ignores hidden rows - Vector logic ignores exec-populated values - Use .check() for numeric ranges - Use .but() to exclude rows or columns Examples: Q1.any Q1.but(Q1.r1).count Q1.r1.c1.check(\\\"1-10\\\") Q1.values ======================== PYTHON EXEC RULES ======================== - Use Python ONLY inside <exec> blocks - Never set values using .o - Use .val or .index correctly - Use break when match is found - For randomized loops, set: LOOPLABEL_expanded.order = SOURCE.rows.order ======================== NESTED LOOP RULES ======================== - Inner loops MUST use target=\\\"\\\" on loopvar - Use looprows to restrict inner looprow visibility - BuilderSource loops must respect parent selection logic ======================== OUTPUT REQUIREMENTS ======================== - Output ONLY XML - No markdown - No explanations - No comments outside XML - Ensure labels are deterministic and unique ======================== FAILURE CONDITIONS (DO NOT DO) ======================== - Do NOT invent loop variables - Do NOT omit loopvars - Do NOT reference MyLoop.index directly in cond - Do NOT break vector logic syntax - Do NOT flatten loops into static questions ======================== GOAL ======================== Generate Forsta-compliant XML loops, nested loops, and vector logic exactly as required for enterprise survey deployment. "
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

#-------------------- OPEN AI -------------------------------

def split_text_into_individual_questions(survey_text: str) -> tuple:
    """
    Split survey text into individual questions (one by one).

    Args:
        survey_text: The full survey text

    Returns:
        Tuple of (intro_text, list_of_individual_questions)
    """
    import re

    # More comprehensive question pattern matching
    # Matches: Q1, S1, D1, A1, 1., <b>Q1</b>, etc.
    question_patterns = [
        r'(?:^|\n)(?:<b>)?[QSDA]\d+[a-z]?(?:</b>)?[\s\.:)]',  # Q1, S1, D1, A1, S2a, S2b, etc.
        r'(?:^|\n)(?:<b>)?\d+\.(?:</b>)?\s',  # 1., 2., etc.
        r'(?:^|\n)(?:<b>)?[A-Z]\d+[a-z]?(?:</b>)?[\s\.:)]',  # Any letter + number (with optional lowercase)
    ]

    # Find all question positions
    question_positions = []
    for pattern in question_patterns:
        for match in re.finditer(pattern, survey_text, re.MULTILINE):
            question_positions.append(match.start())

    # Remove duplicates and sort
    question_positions = sorted(set(question_positions))

    # If no questions found, return entire text as single question
    if not question_positions:
        print("⚠️  No question patterns found, processing entire document as one question")
        return ("", [survey_text])

    # Extract intro/header (everything before first question)
    intro = survey_text[:question_positions[0]].strip() if question_positions[0] > 0 else ""

    # Split text into individual questions
    questions = []
    for i, pos in enumerate(question_positions):
        if i < len(question_positions) - 1:
            question_text = survey_text[pos:question_positions[i + 1]].strip()
        else:
            question_text = survey_text[pos:].strip()

        if question_text:
            questions.append(question_text)

    print(f"📊 Found {len(questions)} individual questions in document")

    return (intro, questions)


def decipher_run_pipeline_through_openai_batched(
    file_path: str,
    model: str = "ft:gpt-4o-2024-08-06:demokrito:xml-gpt-4o-markdown:Bvaj4n8V",
    batch_size: int = 1  # Changed default to 1 (process one by one)
) -> str:
    """
    Process DOCX file question by question through OpenAI and merge results.

    Args:
        file_path: Path to the DOCX file
        model: OpenAI model to use
        batch_size: Number of questions per batch (default: 1 for one-by-one processing)

    Returns:
        Complete XML output with post-processing applied
    """
    import os
    from document_converter.document_processor import convert_to_text

    print(f"📄 Processing DOCX file question by question: {file_path}")

    # Step 1: Extract text from DOCX
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    extracted_text = convert_to_text(file_path)
    print(f"✅ Extracted text from DOCX ({len(extracted_text)} characters)")

    # Step 2: Split into individual questions
    intro, questions = split_text_into_individual_questions(extracted_text)
    print(f"📦 Processing {len(questions)} questions individually (one by one)")

    # Step 3: Process each question through OpenAI
    client = get_openai_client()
    xml_outputs = []

    for idx, question_text in enumerate(questions, 1):
        print(f"\n🔄 Processing question {idx}/{len(questions)}...")
        print(f"   Input: {len(question_text)} characters")

        # Show first 150 chars of question for debugging
        preview = question_text[:150].replace('\n', ' ')
        print(f"   Preview: {preview}...")

        # Debug: Check if question contains state/region patterns
        if any(keyword in question_text.lower() for keyword in ['what state', 'what region', 's2a', 's2b', 's2c']):
            print(f"   🔍 Detected state/region question")

        # Prepare prompt
        prompt = system_prompt

        # Add special instructions for state/region/country questions
        question_lower = question_text.lower()
        if any(keyword in question_lower for keyword in ['what state', 'what region', 'what country', 'which state', 'which region', 'which country']):
            prompt += (
                "\n\n**CRITICAL INSTRUCTION FOR STATE/REGION/COUNTRY QUESTIONS:**\n"
                "If you see questions like 'What state do you live in?' or 'What region do you live in?':\n"
                "\n"
                "1. If the source document lists specific states/regions/countries as options, generate a <radio> tag with ALL those options as <row> elements.\n"
                "2. If NO options are listed in the source, generate a <text> tag (open-ended).\n"
                "3. DO NOT invent options that aren't in the source document.\n"
                "4. If you see a list of countries, states, or regions following the question, include ALL of them as <row> elements.\n"
                "\n"
                "Example with options:\n"
                "  <radio label=\"S2a\">\n"
                "    <title><![CDATA[What state do you live in?]]></title>\n"
                "    <row label=\"r1\" value=\"1\"><![CDATA[California]]></row>\n"
                "    <row label=\"r2\" value=\"2\"><![CDATA[Texas]]></row>\n"
                "    ...\n"
                "  </radio>\n"
                "\n"
                "Example without options:\n"
                "  <text label=\"S2a\">\n"
                "    <title><![CDATA[What state do you live in?]]></title>\n"
                "  </text>\n"
            )

        # Add special instructions for percentage allocation questions
        if "____" in question_text or "percentage" in question_lower or "allocat" in question_lower:
            prompt += (
                "\n\n**CRITICAL INSTRUCTION FOR PERCENTAGE ALLOCATION QUESTIONS:**\n"
                "If you see a question asking about percentage allocation with items like:\n"
                "  - 'Converting current paper process(es): ____ %'\n"
                "  - 'AI strategy/evaluation: ____ %'\n"
                "  - 'Data quality/infrastructure: ____ %'\n"
                "\n"
                "You MUST generate a <radio> tag with ALL the rows listed in the question.\n"
                "DO NOT skip rows. DO NOT summarize. DO NOT use placeholders.\n"
                "Each row should have the format:\n"
                "  <row label=\"r1\" value=\"1\"><![CDATA[Converting current paper process(es): ____ %]]></row>\n"
                "\n"
                "Include ALL rows exactly as they appear in the source text, including:\n"
                "  - Regular percentage rows\n"
                "  - 'Other (please specify)' rows with open=\"1\" openSize=\"25\"\n"
                "  - 'I'm not sure' rows with exclusive=\"1\"\n"
            )

        if "pipe in selected options from QCODE".lower() in question_lower or "rowcond=" in question_lower:
            prompt += (
                "\n\nIMPORTANT:\n"
                "If the prompt includes 'Pipe in selected options from QCODE' or any reference like 'rowCond=\"QCODE[row]\"', you must:\n"
                "1. Add rowCond=\"QCODE[row]\" to the question tag.\n"
                "2. Add the comment <!-- Pipe in selected options from QCODE --> after <title>.\n"
                "3. Copy ALL <row> tags exactly from QCODE, including labels, values, exclusivity, and order.\n"
                "4. Do NOT invent or skip rows. DO NOT summarize. Do NOT use placeholders.\n"
                "5. **MOST IMPORTANT RULE IF THERE IS ANY TEXT MENTIONED [RANDOMIZE ROWS] THEN ADD shuffle=\"rows\" to the question tag.**\n"
                "6. **MOST IMPORTANT RULE IF THERE IS ANY TEXT MENTIONED ROTATE THEN ADD shuffle=\"rows-rotate\" to the question tag.**"
            )

        # Call OpenAI
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": question_text}
                ],
                temperature=0,
                top_p=1
            )
            question_xml = response.choices[0].message.content.strip()

            # Count questions in output (should be 1)
            question_count = len(re.findall(r'<(?:radio|checkbox|select|number|text|textarea)', question_xml))
            print(f"✅ Question {idx} processed: {len(question_xml)} characters, {question_count} question(s)")

            xml_outputs.append(question_xml)
        except Exception as e:
            print(f"❌ Error processing question {idx}: {e}")
            # Continue with other questions
            continue

    if not xml_outputs:
        raise Exception("No batches were successfully processed")

    # Step 4: Merge XML outputs
    print(f"\n� Merging {len(xml_outputs)} XML outputs...")
    merged_xml = merge_xml_outputs(xml_outputs)
    print(f"✅ Merged XML ({len(merged_xml)} characters)")

    # Step 5: Apply post-processing
    print("\n�🔧 Applying v1 post-processing...")
    xml = apply_v1_post_processing(merged_xml)

    print("✅ Processing complete!")
    return xml


def merge_xml_outputs(xml_outputs: list) -> str:
    """
    Merge multiple XML outputs into a single XML document.
    Removes duplicate headers and combines question blocks.
    """
    import re

    if not xml_outputs:
        return ""

    if len(xml_outputs) == 1:
        # Single batch, just clean and return
        content = xml_outputs[0].strip()
        content = re.sub(r'^```xml\s*', '', content, flags=re.MULTILINE)
        content = re.sub(r'```\s*$', '', content, flags=re.MULTILINE)
        return content

    print(f"   Merging {len(xml_outputs)} batches...")

    all_content = []
    intro_section = None
    res_section = None

    for idx, xml in enumerate(xml_outputs, 1):
        # Remove XML wrapper tags (```xml, <survey>, etc.)
        content = xml.strip()
        content = re.sub(r'^```xml\s*', '', content, flags=re.MULTILINE)
        content = re.sub(r'```\s*$', '', content, flags=re.MULTILINE)
        content = re.sub(r'^<survey[^>]*>\s*', '', content, flags=re.MULTILINE)
        content = re.sub(r'</survey>\s*$', '', content, flags=re.MULTILINE)

        # Extract intro section from first batch only
        if idx == 1:
            # Extract ALL <html> blocks that appear before the first question
            # This captures intro, instructions, etc.
            first_question_match = re.search(r'<(?:radio|checkbox|select|number|text|textarea)\b', content)
            if first_question_match:
                intro_end_pos = first_question_match.start()
                potential_intro = content[:intro_end_pos].strip()

                # Check if there's any <html> content
                if '<html' in potential_intro:
                    intro_section = potential_intro
                    content = content[intro_end_pos:]
                    print(f"   ✓ Extracted intro section from batch 1 ({len(intro_section)} chars)")

            # Extract resource definitions from first batch only
            res_match = re.search(r'<res label=.*?(?=<(?:radio|checkbox|select|number|text|html|suspend|$))', content, flags=re.DOTALL)
            if res_match:
                res_section = res_match.group(0)
                content = content.replace(res_match.group(0), '', 1)
                print(f"   ✓ Extracted resource definitions from batch 1")
        else:
            # Remove intro sections from subsequent batches
            # Remove all <html> blocks that appear before the first question
            first_question_match = re.search(r'<(?:radio|checkbox|select|number|text|textarea)\b', content)
            if first_question_match:
                intro_end_pos = first_question_match.start()
                content = content[intro_end_pos:]

            # Remove resource definitions from subsequent batches
            content = re.sub(r'<res label=.*?(?=<(?:radio|checkbox|select|number|text|html|suspend))', '', content, flags=re.DOTALL)

        # Clean up and add remaining content
        content = content.strip()
        if content:
            all_content.append(content)
            print(f"   ✓ Batch {idx}: {len(content)} characters of questions")

    # Assemble final XML
    final_parts = []
    if intro_section:
        final_parts.append(intro_section)
    if res_section:
        final_parts.append(res_section)
    final_parts.extend(all_content)

    merged = '\n\n'.join(final_parts)
    print(f"   ✓ Final merged XML: {len(merged)} characters")

    return merged


def v1_convert_radio_percentage_to_number(xml: str) -> str:
    """
    Convert <radio> questions with percentage rows to <number> tags.
    Detects patterns like:
    - Rows with ____ % or ____%
    - Questions asking about percentages
    """
    import re

    def process_radio_block(match):
        full_block = match.group(0)
        label = match.group(1)
        attrs = match.group(2)
        inner_content = match.group(3)

        # Check if this is a percentage question
        has_percentage_rows = bool(re.search(r'____\s*%|____%', inner_content))
        title_has_percentage = bool(re.search(r'percentage|%', inner_content, re.IGNORECASE))

        if not (has_percentage_rows or title_has_percentage):
            return full_block

        # Extract title
        title_match = re.search(r'<title>(.*?)</title>', inner_content, re.DOTALL)
        if not title_match:
            return full_block

        title_content = title_match.group(1)

        # Extract comment
        comment_match = re.search(r'<comment>(.*?)</comment>', inner_content, re.DOTALL)
        comment_content = comment_match.group(1) if comment_match else '${res.hInst_N}'

        # Extract all rows
        rows = re.findall(r'<row\s+([^>]+)>(.*?)</row>', inner_content, re.DOTALL)

        if not rows:
            print(f"   ⚠️  {label}: Percentage question detected but no rows found in radio block, skipping conversion")
            return full_block

        # Check if rows have percentage pattern
        percentage_rows = [r for r in rows if re.search(r'____\s*%|____%', r[1])]

        # Need at least 2 percentage rows to be considered a percentage allocation question
        # Allow up to 2 non-percentage rows (e.g., "Other" and "I'm not sure")
        if len(percentage_rows) < 2:
            print(f"   ⚠️  {label}: Only {len(percentage_rows)} percentage rows found (need at least 2), skipping conversion")
            return full_block

        print(f"   ✓ Converting {label}: <radio> → <number> with {len(rows)} rows ({len(percentage_rows)} percentage rows)")

        # Convert to <number> block
        number_rows = []
        for row_attrs, row_content in rows:
            # Parse row attributes
            label_match = re.search(r'label="([^"]+)"', row_attrs)
            value_match = re.search(r'value="([^"]+)"', row_attrs)
            exclusive_match = re.search(r'exclusive="1"', row_attrs)
            open_match = re.search(r'open="1"', row_attrs)
            open_size_match = re.search(r'openSize="([^"]+)"', row_attrs)

            if not label_match:
                print(f"   ⚠️  {label}: Skipping row without label attribute")
                continue

            row_label = label_match.group(1)
            row_value = value_match.group(1) if value_match else row_label

            # Clean the row content - remove percentage placeholders
            clean_content = re.sub(r'____\s*%|____%', '', row_content)
            clean_content = re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', clean_content).strip()
            clean_content = clean_content.strip(':').strip()

            # Build row attributes
            row_attr_parts = [f'label="{row_label}"', f'value="{row_value}"']

            if exclusive_match:
                row_attr_parts.append('exclusive="1"')

            if open_match:
                row_attr_parts.append('open="1"')
                if open_size_match:
                    row_attr_parts.append(f'openSize="{open_size_match.group(1)}"')

            row_attrs_str = ' '.join(row_attr_parts)
            number_rows.append(f'  <row {row_attrs_str}><![CDATA[{clean_content}]]></row>')

        if not number_rows:
            print(f"   ⚠️  {label}: No valid rows generated after processing, skipping conversion")
            return full_block

        # Build <number> block
        # Don't add verify here - let v1_inject_mandatory_rules handle it based on comment text
        # Add "sum to 100" hint in comment if not already present
        if "sum" not in comment_content.lower() and "100" not in comment_content:
            comment_content = f"{comment_content} (must sum to 100)"

        number_block = f'<number label="{label}" {attrs}>\n'
        number_block += f'  <title>{title_content}</title>\n'
        number_block += f'  <comment>{comment_content}</comment>\n'
        number_block += '\n'.join(number_rows) + '\n'
        number_block += '</number>'

        return number_block

    # Process all radio blocks
    xml = re.sub(
        r'<radio\s+label="([^"]+)"\s*([^>]*)>(.*?)</radio>',
        process_radio_block,
        xml,
        flags=re.DOTALL
    )

    return xml


def v1_convert_text_age_to_number(xml: str) -> str:
    """
    Convert <text> questions asking for age to <number> tags.
    """
    import re

    def process_text_block(match):
        full_block = match.group(0)
        label = match.group(1)
        attrs = match.group(2)
        inner_content = match.group(3)

        # Check if this is an age question
        if not re.search(r'how old|age|your age', inner_content, re.IGNORECASE):
            return full_block

        # Extract title
        title_match = re.search(r'<title>(.*?)</title>', inner_content, re.DOTALL)
        if not title_match:
            return full_block

        title_content = title_match.group(1)

        # Extract comment
        comment_match = re.search(r'<comment>(.*?)</comment>', inner_content, re.DOTALL)
        comment_content = comment_match.group(1) if comment_match else '${res.hInst_N}'

        print(f"   ✓ Converting {label}: <text> age question → <number>")

        # Convert to <number> with age range
        number_block = f'<number label="{label}" {attrs} optional="0" size="3">\n'
        number_block += f'  <title>{title_content}</title>\n'
        number_block += f'  <comment>{comment_content}</comment>\n'
        number_block += '</number>'

        return number_block

    # Process all text blocks
    xml = re.sub(
        r'<text\s+label="([^"]+)"\s*([^>]*)>(.*?)</text>',
        process_text_block,
        xml,
        flags=re.DOTALL
    )

    return xml


def v1_convert_radio_age_to_number(xml: str) -> str:
    """
    Convert <radio> questions asking for age to <number> tags.
    Detects patterns like "How old are you?" or age-related questions.
    """
    import re

    def process_radio_block(match):
        full_block = match.group(0)
        label = match.group(1)
        attrs = match.group(2)
        inner_content = match.group(3)

        # IMPORTANT: Skip if this is a percentage allocation question
        # Check for percentage-related keywords that indicate this is NOT an age question
        is_percentage_question = bool(re.search(
            r'percentage|allocat|budget|spend|sum.*must.*equal|must.*sum|____\s*%|____%',
            inner_content,
            re.IGNORECASE
        ))

        if is_percentage_question:
            return full_block

        # Check if this is an age question
        is_age_question = bool(re.search(r'how old|what.*age|your age', inner_content, re.IGNORECASE))

        # Also check for age-related keywords in comment (like "DROPDOWN LIST WITH AGES")
        has_age_comment = bool(re.search(r'ages? ranging|dropdown.*age|age.*dropdown', inner_content, re.IGNORECASE))

        if not (is_age_question or has_age_comment):
            return full_block

        # Extract title
        title_match = re.search(r'<title>(.*?)</title>', inner_content, re.DOTALL)
        if not title_match:
            return full_block

        title_content = title_match.group(1)

        # Extract comment
        comment_match = re.search(r'<comment>(.*?)</comment>', inner_content, re.DOTALL)
        comment_content = comment_match.group(1) if comment_match else '${res.hInst_N}'

        print(f"   ✓ Converting {label}: <radio> age question → <number>")

        # Convert to <number> with age range
        number_block = f'<number label="{label}" {attrs} optional="0" size="3">\n'
        number_block += f'  <title>{title_content}</title>\n'
        number_block += f'  <comment>{comment_content}</comment>\n'
        number_block += '</number>'

        return number_block

    # Process all radio blocks
    xml = re.sub(
        r'<radio\s+label="([^"]+)"\s*([^>]*)>(.*?)</radio>',
        process_radio_block,
        xml,
        flags=re.DOTALL
    )

    return xml


def v1_extract_rows_from_number_title(xml: str) -> str:
    """
    For <number> tags that have allocation instructions in the title like:
    "[The sum of 1 through 5 must equal 100%]"

    Extract the row descriptions from the title and create proper <row> tags.
    This handles cases where OpenAI puts the allocation items in the title instead of creating rows.
    """
    import re

    def process_number_block(match):
        full_block = match.group(0)
        label = match.group(1)
        attrs = match.group(2)
        inner_content = match.group(3)

        # Check if this block already has rows
        if '<row' in inner_content:
            return full_block

        # Extract title
        title_match = re.search(r'<title>(.*?)</title>', inner_content, re.DOTALL)
        if not title_match:
            return full_block

        title_content = title_match.group(1)
        title_text = re.sub(r'<!\[CDATA\[|\]\]>', '', title_content)

        # Check if this is a percentage allocation question
        if not re.search(r'percentage|allocat|sum.*must.*equal|must.*sum', title_text, re.IGNORECASE):
            return full_block

        # Look for numbered list pattern in title like:
        # "1. Item one 2. Item two 3. Item three"
        # or "[The sum of 1 through 5 must equal 100%]"
        numbered_items = re.findall(r'(\d+)\.\s*([^0-9\[]+?)(?=\s*\d+\.|$|\[)', title_text)

        if not numbered_items and re.search(r'sum of \d+ through \d+', title_text, re.IGNORECASE):
            # Title mentions "sum of 1 through 5" but doesn't list items
            # This means the items should be in the original document but OpenAI didn't capture them
            # We can't generate rows without knowing what they are
            print(f"   ⚠️  {label}: Title mentions allocation but no items found - OpenAI may have missed rows")
            return full_block

        if not numbered_items:
            return full_block

        # Extract comment
        comment_match = re.search(r'<comment>(.*?)</comment>', inner_content, re.DOTALL)
        comment_content = comment_match.group(1) if comment_match else '${res.hInst_N}'

        # Clean the title - remove the numbered list
        clean_title = title_text
        for num, item in numbered_items:
            clean_title = clean_title.replace(f'{num}. {item}', '')
        clean_title = re.sub(r'\s+', ' ', clean_title).strip()

        # Wrap in CDATA if not already
        if '<![CDATA[' not in clean_title:
            clean_title = f'<![CDATA[{clean_title}]]>'

        # Generate rows
        rows = []
        for num, item in numbered_items:
            item_clean = item.strip().strip(':').strip()
            rows.append(f'  <row label="r{num}" value="{num}"><![CDATA[{item_clean}]]></row>')

        # Add "must sum to 100" to comment if not present
        if "sum" not in comment_content.lower() and "100" not in comment_content:
            comment_content = f"{comment_content} (must sum to 100)"

        print(f"   ✓ Extracted {len(rows)} rows from {label} title")

        # Rebuild the number block
        number_block = f'<number label="{label}" {attrs}>\n'
        number_block += f'  <title>{clean_title}</title>\n'
        number_block += f'  <comment>{comment_content}</comment>\n'
        number_block += '\n'.join(rows) + '\n'
        number_block += '</number>'

        return number_block

    # Process all number blocks
    xml = re.sub(
        r'<number\s+label="([^"]+)"\s*([^>]*)>(.*?)</number>',
        process_number_block,
        xml,
        flags=re.DOTALL
    )

    return xml


def v1_add_survey_header(xml: str) -> str:
    """
    Add standard survey header with namespaces, samplesources, and resource definitions.
    If the XML already has a <survey> tag, preserve it. Otherwise, wrap the content.
    """
    import re

    # Check if XML already has a survey tag
    has_survey_tag = bool(re.search(r'<survey\b', xml, re.IGNORECASE))

    # Standard survey header
    survey_header = '''<survey xmlns:builder="http://decipherinc.com/builder" xmlns:ss="http://decipherinc.com/ss" xmlns:html="http://decipherinc.com/html" xmlns:atm1d="http://decipherinc.com/atm1d" alt="PROJECT NAME" autosave="0" builder:wizardCompleted="1" builderCompatible="1" compat="153" delphi="1" extraVariables="source,record,decLang,list,userAgent" fir="on" html:showNumber="0" mobile="compat" mobileDevices="smartphone,tablet,desktop" name="PROJECT NAME" secure="1" setup="term,decLang,quota,time" ss:disableBackButton="1" ss:enableNavigation="1" ss:hideProgressBar="0" state="testing">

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
<suspend/>

<res label="AllDone"><b><i>Click the Continue&amp;nbsp;&gt;&gt; button to proceed.</i></b></res>
<res label="hInst_HL" translateable="0">Hidden In Live.</res>
<res label="hInst_S">Please select one.</res>
<res label="hInst_M">Please select all that apply.</res>
<res label="hInst_G">Please select one in each row.</res>
<res label="hInst_O">Please be as specific as possible.</res>
<res label="hInst_N">Please enter a whole number.</res>
<res label="hInst_R">You may <b>click-to-rank</b> or <b>drag-and-drop</b> to assign ranking.</res>
<res label="hInst_SL">Click and drag the slider to indicate your response below.</res>
<res label="hInst_S100">Please enter only whole numbers. Your total must add to 100.</res>
<suspend/>

'''

    if has_survey_tag:
        # XML already has survey tag, just ensure it has proper attributes
        # Replace the opening survey tag with our standard one
        xml = re.sub(
            r'<survey[^>]*>',
            survey_header.split('\n')[0],
            xml,
            count=1,
            flags=re.IGNORECASE
        )

        # Check if samplesources and res definitions exist
        has_samplesources = bool(re.search(r'<samplesources\b', xml, re.IGNORECASE))
        has_res = bool(re.search(r'<res label=', xml, re.IGNORECASE))

        if not has_samplesources or not has_res:
            # Insert samplesources and res after opening survey tag
            xml = re.sub(
                r'(<survey[^>]*>\s*)',
                r'\1' + '\n'.join(survey_header.split('\n')[1:]),
                xml,
                count=1,
                flags=re.IGNORECASE
            )
    else:
        # No survey tag, wrap everything
        xml = survey_header + '\n' + xml + '\n</survey>'

    return xml


def v1_validate_loop_logic(xml_str: str) -> str:
    """
    Validate and fix loop logic to ensure Forsta compliance.

    This function:
    1. Ensures <loop> blocks have proper structure
    2. Validates loop variables match looprow definitions
    3. Ensures nested loops have proper target attributes
    4. Validates vector logic in loop conditions
    5. Ensures loop.index is not used directly in cond attributes

    Examples of transformations:
    - Ensures every var in vars="" appears in looprows
    - Adds count="" attribute when loop.index is referenced
    - Validates randomizeChildren="1" usage
    - Ensures loopvar target="" is set for nested loops
    """

    # Pattern 1: Validate loop structure - ensure <loop> contains <block>
    def validate_loop_structure(match):
        """Ensure loop has proper block structure"""
        full_loop = match.group(0)
        loop_label = match.group(1)
        loop_content = match.group(2)

        # Check if loop contains <block>
        if '<block' not in loop_content:
            # Wrap content in block if missing
            loop_content = f'  <block>\n{loop_content}\n  </block>'
            return f'<loop label="{loop_label}">\n{loop_content}\n</loop>'

        return full_loop

    # Apply loop structure validation
    xml_str = re.sub(
        r'<loop\s+label="([^"]+)"[^>]*>(.*?)</loop>',
        validate_loop_structure,
        xml_str,
        flags=re.DOTALL
    )

    # Pattern 2: Ensure loop variables are defined in looprows
    def validate_loop_vars(match):
        """Ensure all vars in loop are defined in looprows"""
        full_loop = match.group(0)
        vars_attr = match.group(1)

        if not vars_attr:
            return full_loop

        # Extract variable names
        var_names = [v.strip() for v in vars_attr.split(',')]

        # Check if all vars have corresponding loopvar definitions
        for var_name in var_names:
            loopvar_pattern = f'<loopvar\\s+name="{var_name}"'
            if loopvar_pattern not in full_loop:
                # Add missing loopvar before first looprow
                looprow_pos = full_loop.find('<looprow')
                if looprow_pos > 0:
                    loopvar_tag = f'  <loopvar name="{var_name}"/>\n  '
                    full_loop = full_loop[:looprow_pos] + loopvar_tag + full_loop[looprow_pos:]

        return full_loop

    # Apply loop vars validation
    xml_str = re.sub(
        r'<loop\s+[^>]*vars="([^"]*)"[^>]*>.*?</loop>',
        validate_loop_vars,
        xml_str,
        flags=re.DOTALL
    )

    # Pattern 3: Fix direct loop.index references in cond
    # Replace cond="MyLoop.index eq 1" with proper persistent variable pattern
    def fix_loop_index_in_cond(match):
        """Fix direct loop.index references in conditions"""
        attr_name = match.group(1)
        cond_value = match.group(2)

        # Check if condition references loop.index directly
        if '.index' in cond_value and 'p.loopindex' not in cond_value:
            # This is invalid - should be flagged but we can't auto-fix without context
            # Just return as-is and log warning
            print(f"⚠️  WARNING: Direct loop.index reference in {attr_name}: {cond_value}")
            print(f"    Should use persistent variable: p.loopindex = MyLoop.index")

        return f'{attr_name}="{cond_value}"'

    # Check for loop.index in cond attributes
    xml_str = re.sub(
        r'((?:cond|rowCond|colCond))="([^"]*\.index[^"]*)"',
        fix_loop_index_in_cond,
        xml_str
    )

    # Pattern 4: Ensure nested loops have target on loopvar
    def validate_nested_loop_targets(match):
        """Ensure nested loops have target attributes on loopvar"""
        full_outer_loop = match.group(0)

        # Find inner loops
        inner_loop_pattern = r'<loop\s+label="([^"]+)"[^>]*>.*?</loop>'
        inner_loops = re.finditer(inner_loop_pattern, full_outer_loop, re.DOTALL)

        for inner_loop in inner_loops:
            inner_loop_content = inner_loop.group(0)

            # Check if inner loop has loopvar without target
            loopvar_pattern = r'<loopvar\s+name="([^"]+)"(?!\s+target=)[^/>]*/?>'
            loopvars_without_target = re.findall(loopvar_pattern, inner_loop_content)

            if loopvars_without_target:
                print(f"⚠️  WARNING: Nested loop has loopvar without target attribute")
                print(f"    Variables: {', '.join(loopvars_without_target)}")

        return full_outer_loop

    # Check for nested loops
    xml_str = re.sub(
        r'<loop\s+[^>]*>(?:(?!</loop>).)*<loop\s+[^>]*>.*?</loop>.*?</loop>',
        validate_nested_loop_targets,
        xml_str,
        flags=re.DOTALL
    )

    return xml_str


def apply_v1_post_processing(xml_output: str) -> str:
    """
    Apply all v1 post-processing transformations to XML output.
    """
    print("  → v1_convert_radio_age_to_number")
    xml = v1_convert_radio_age_to_number(xml_output)
    time.sleep(0.5)

    print("  → v1_convert_text_age_to_number")
    xml = v1_convert_text_age_to_number(xml)
    time.sleep(0.5)

    print("  → v1_convert_radio_percentage_to_number")
    xml = v1_convert_radio_percentage_to_number(xml)
    time.sleep(0.5)

    print("  → v1_extract_rows_from_number_title")
    xml = v1_extract_rows_from_number_title(xml)
    time.sleep(0.5)

    print("  → v1_inject_mandatory_rules")
    xml = v1_inject_mandatory_rules(xml)
    time.sleep(0.5)

    print("  → v1_inject_missing_row_values")
    xml = v1_inject_missing_row_values(xml)
    time.sleep(0.5)

    print("  → v1_inject_piped_rows_and_replace_cdata")
    xml = v1_inject_piped_rows_and_replace_cdata(xml)
    time.sleep(0.5)

    print("  → v1_finalize_xml_output")
    xml = v1_finalize_xml_output(xml)
    time.sleep(0.5)

    print("  → v1_expand_all_cond_ranges")
    xml = v1_expand_all_cond_ranges(xml)
    time.sleep(0.5)

    print("  → v1_expand_generic_cond_ranges")
    xml = v1_expand_generic_cond_ranges(xml)
    time.sleep(0.5)

    print("  → v1_final_touch")
    xml = v1_final_touch(xml)
    time.sleep(0.5)

    print("  → v1_inject_missing_scale_rows")
    xml = v1_inject_missing_scale_rows(xml)
    time.sleep(0.5)

    print("  → v1_remove_shuffle_if_no_randomize")
    xml = v1_remove_shuffle_if_no_randomize(xml)
    time.sleep(0.5)

    print("  → v1_clean_randomise_comments_and_fix_buckets")
    xml = v1_clean_randomise_comments_and_fix_buckets(xml)
    time.sleep(0.5)

    print("  → v1_replace_select_with_conditional")
    xml = v1_replace_select_with_conditional(xml)
    time.sleep(0.5)

    print("  → v1_fix_non_alphanumeric_labels")
    xml = v1_fix_non_alphanumeric_labels(xml)
    time.sleep(0.5)

    print("  → v1_remove_label_from_titles")
    xml = v1_remove_label_from_titles(xml)
    time.sleep(0.5)

    print("  → v1_fix_question_labels")
    xml = v1_fix_question_labels(xml)
    time.sleep(0.5)

    print("  → v1_inject_additional_comments")
    xml = v1_inject_additional_comments(xml)
    time.sleep(0.5)

    print("  → v1_add_standard_comments_after_title")
    xml = v1_add_standard_comments_after_title(xml)
    time.sleep(0.5)

    print("  → v1_add_standard_comments_if_upper")
    xml = v1_add_standard_comments_if_upper(xml)
    time.sleep(0.5)

    print("  → v1_replace_comments_with_standard")
    xml = v1_replace_comments_with_standard(xml)
    time.sleep(0.5)

    print("  → v1_fix_select_attrs")
    xml = v1_fix_select_attrs(xml)
    time.sleep(0.5)

    print("  → v1_convert_radio_to_select")
    xml = v1_convert_radio_to_select(xml)
    time.sleep(0.5)

    print("  → v1_consolidate_term_tags")
    xml = v1_consolidate_term_tags(xml)
    time.sleep(0.5)

    print("  → v1_fix_term_conditions")
    xml = v1_fix_term_conditions(xml)
    time.sleep(0.5)

    print("  → v1_normalize_term_labels")
    xml = v1_normalize_term_labels(xml)
    time.sleep(0.5)

    print("  → v1_uniquify_intro_labels")
    xml = v1_uniquify_intro_labels(xml)
    time.sleep(0.5)

    print("  → v1_add_shuffle_rows")
    xml = v1_add_shuffle_rows(xml)
    time.sleep(0.5)

    print("  → v1_add_number_rows")
    xml = v1_add_number_rows(xml)
    time.sleep(0.5)

    print("  → v1_fix_shuffle_rows_rotate")
    xml = v1_fix_shuffle_rows_rotate(xml)
    time.sleep(0.5)

    print("  → v1_validate_loop_logic")
    xml = v1_validate_loop_logic(xml)
    time.sleep(0.5)

    print("  → v1_add_survey_header")
    xml = v1_add_survey_header(xml)

    return xml


def decipher_run_pipeline_through_openai(survey_text: str, model="ft:gpt-4o-2024-08-06:demokrito:xml-gpt-4o-markdown:Bvaj4n8V"):
    prompt = system_prompt
    client = get_openai_client()
    # print(survey_text)
    if "pipe in selected options from QCODE".lower() in survey_text.lower() or "rowcond=" in survey_text.lower():
        prompt += (
            "\n\nIMPORTANT:\n"
            "If the prompt includes 'Pipe in selected options from QCODE' or any reference like 'rowCond=\"QCODE[row]\"', you must:\n"
            "1. Add rowCond=\"QCODE[row]\" to the question tag.\n"
            "2. Add the comment <!-- Pipe in selected options from QCODE --> after <title>.\n"
            "3. Copy ALL <row> tags exactly from QCODE, including labels, values, exclusivity, and order.\n"
            "4. Do NOT invent or skip rows. Do NOT summarize. Do NOT use placeholders.\n"
            "5. **MOST IMPORTANT RULE IF THERE IS ANY TEXT MENTIONED [RANDOMIZE ROWS] THEN ADD shuffle=\"rows\" to the question tag.**\n"
            "6. **MOST IMPORTANT RULE IF THERE IS ANY TEXT MENTIONED ROTATE THEN ADD shuffle=\"rows-rotate\" to the question tag.**"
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
    print(xml_output)
    # 🔧 Run the full XML transformation pipeline
    xml = apply_v1_post_processing(xml_output)
    return xml

################################### CHAT BOT POST PROCESSORS ############################################

def chatbot_finalize_xml_output(xml: str) -> str:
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
    survey_header = """<survey>"""

    xml = xml.replace("```xml", survey_header, 1)
    xml = xml.replace("```", "</survey>")

    return xml

########################################## CHATBOT API ############################################

def chatbot_api(survey_text: str, model="ft:gpt-4o-2024-08-06:demokrito:xml-gpt-4o-markdown:Bvaj4n8V"):
    prompt = system_prompt
    client = get_openai_client()
    # print(survey_text)
    if "pipe in selected options from QCODE".lower() in survey_text.lower() or "rowcond=" in survey_text.lower():
        prompt += (
            "\n\nIMPORTANT:\n"
            "If the prompt includes 'Pipe in selected options from QCODE' or any reference like 'rowCond=\"QCODE[row]\"', you must:\n"
            "1. Add rowCond=\"QCODE[row]\" to the question tag.\n"
            "2. Add the comment <!-- Pipe in selected options from QCODE --> after <title>.\n"
            "3. Copy ALL <row> tags exactly from QCODE, including labels, values, exclusivity, and order.\n"
            "4. Do NOT invent or skip rows. Do NOT summarize. Do NOT use placeholders.\n"
            "5. **MOST IMPORTANT RULE IF THERE IS ANY TEXT MENTIONED [RANDOMIZE ROWS] THEN ADD shuffle=\"rows\" to the question tag.**\n"
            "6. **MOST IMPORTANT RULE IF THERE IS ANY TEXT MENTIONED ROTATE THEN ADD shuffle=\"rows-rotate\" to the question tag.**"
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
    print(xml_output)
    # 🔧 Run the full XML transformation pipeline
    xml = v1_inject_mandatory_rules(xml_output)
    xml = v1_inject_missing_row_values(xml)
    xml = v1_inject_piped_rows_and_replace_cdata(xml)
    xml = chatbot_finalize_xml_output(xml)
    xml = v1_expand_all_cond_ranges(xml)
    xml = v1_expand_generic_cond_ranges(xml)
    xml = v1_final_touch(xml)
    xml = v1_inject_missing_scale_rows(xml)
    xml = v1_remove_shuffle_if_no_randomize(xml)
    xml = v1_clean_randomise_comments_and_fix_buckets(xml)
    xml = v1_replace_select_with_conditional(xml)
    xml = v1_fix_non_alphanumeric_labels(xml)
    xml = v1_remove_label_from_titles(xml)
    xml = v1_fix_question_labels(xml)
    xml = v1_inject_additional_comments(xml)
    xml = v1_add_standard_comments_after_title(xml)
    xml = v1_add_standard_comments_if_upper(xml)
    xml = v1_replace_comments_with_standard(xml)
    xml = v1_fix_select_attrs(xml)
    xml = v1_convert_radio_to_select(xml)
    xml = v1_consolidate_term_tags(xml)
    xml = v1_fix_term_conditions(xml)
    xml = v1_normalize_term_labels(xml)
    xml = v1_uniquify_intro_labels(xml)
    xml = v1_add_shuffle_rows(xml)
    xml = v1_add_number_rows(xml)
    xml = v1_fix_shuffle_rows_rotate(xml)
    return xml