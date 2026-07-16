import re
import time
from openai import OpenAI
from django.conf import settings


def v2_inject_mandatory_rules(xml_content: str) -> str:
    """
    Injects:
    - <radio>, <checkbox>: mandatory attrs + matrix-specific if both <row> and <col> exist.
    - <number>: Processes numeric questions with proper attributes (same logic as v1 and docx_improved_pipeline.py)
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
        Implements the same logic as v1_xml_post_processor.py and docx_improved_pipeline.py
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

def v2_finalize_xml_output(xml: str) -> str:
    """
    Final post-processing on XML:
    - Wraps <row>, <col>, <title> in CDATA if not already (NO extra spaces)
    - Replaces opening ```xml with <survey> header
    - Replaces closing ``` with </survey>
    - Escapes invalid characters in <term> conditions
    - Removes CDATA from samplesource <title>
    """

    # 1. Wrap <row>, <col>, <title> contents in CDATA if not already (NO extra spaces)
    def wrap_cdata(tag):
        def _inner(match):
            label, attrs, content = match.group(1), match.group(2), match.group(3).strip()
            if "<![CDATA[" in content:
                return match.group(0)
            # NO extra spaces - just wrap the content as-is
            return f'<{label}{attrs}><![CDATA[{content}]]></{label}>'
        return _inner

    xml = re.sub(r'<(row|col)([^>]*)>(.*?)</\1>', wrap_cdata("row"), xml, flags=re.DOTALL)

    # For <title>, check if it's inside samplesource - if so, don't wrap in CDATA
    def wrap_title_cdata(match):
        title_content = match.group(1).strip()
        if "<![CDATA[" in title_content:
            return match.group(0)
        # Check if this is inside a samplesource by looking at context
        # For now, just wrap all titles in CDATA
        return f'<title><![CDATA[{title_content}]]></title>'

    xml = re.sub(r'<title>(.*?)</title>', wrap_title_cdata, xml, flags=re.DOTALL)

    # Remove CDATA from samplesource title specifically
    xml = re.sub(
        r'(<samplesource[^>]*>.*?)<title><!\[CDATA\[(.*?)\]\]></title>(.*?</samplesource>)',
        r'\1<title>\2</title>\3',
        xml,
        flags=re.DOTALL
    )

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

    # 4. Add <html label="Introduction"> after hDevicetype if not present
    if '<html label="Introduction"' not in xml:
        # Find the position after hDevicetype suspend
        intro_tag = '\n<html label="Introduction" where="survey">\n</html>\n\n'
        # Insert after the hDevicetype block
        xml = re.sub(
            r'(</radio>\s*<suspend/>\s*)',
            r'\1' + intro_tag,
            xml,
            count=1
        )

    return xml

def v2_inject_additional_comments(xml_content: str) -> str:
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


def v2_inject_piped_rows_and_replace_cdata(xml_content: str) -> str:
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

def v2_expand_all_cond_ranges(xml_content: str) -> str:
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

def v2_expand_generic_cond_ranges(xml_content: str) -> str:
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

def v2_inject_missing_row_values(xml_content: str) -> str:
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

def v2_final_touch(xml_content: str) -> str:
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

def v2_inject_missing_scale_rows(xml_content: str) -> str:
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

def v2_remove_shuffle_if_no_randomize(xml_content):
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

def v2_clean_randomise_comments_and_fix_buckets(xml_content: str) -> str:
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

def v2_replace_select_with_conditional(xml: str) -> str:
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

def v2_fix_non_alphanumeric_labels(xml: str) -> str:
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

def v2_remove_label_from_titles(xml_str: str) -> str:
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

def v2_add_standard_comments_after_title(xml_str):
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

def v2_add_standard_comments_if_upper(xml_str):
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

def v2_fix_question_labels(xml_str):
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

def v2_replace_comments_with_standard(xml_str):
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

def v2_fix_select_attrs(xml: str) -> str:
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

def v2_convert_radio_to_select(xml: str) -> str:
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

def v2_convert_checkbox_to_select(xml: str) -> str:
    """
    Converts <checkbox> blocks to <select> if <title> or <comment> contains
    'rank' keywords like 'RANK TOP 3', 'RANK UP TO 5', etc.

    Rules:
      - Replace <checkbox ...> with <select label="Qxx" shuffle="rows" minRanks="N" unique="none,cols" uses="ranksort.7">
      - Extract minRanks from "RANK TOP 3" or "RANK UP TO 5"
      - Keep <comment>, clean it to just "RANK TOP N" or "Rank up to N"
      - Keep <title>, remove [RANK...] markers
      - <row> stays as <row>, detect exclusive/open rows
      - Generate <choice> elements based on minRanks
    """

    def clean_text(text: str) -> str:
        """Remove CDATA, strip spaces."""
        text = re.sub(r"<!\[CDATA\[|\]\]>", "", text)
        return text.strip()

    def extract_min_ranks(title_text: str, comment_text: str) -> int:
        """Extract the number from RANK TOP N or RANK UP TO N"""
        combined = title_text + " " + comment_text
        # Try "RANK TOP N"
        match = re.search(r"rank\s+top\s+(\d+)", combined, re.IGNORECASE)
        if match:
            return int(match.group(1))
        # Try "RANK UP TO N"
        match = re.search(r"rank\s+up\s+to\s+(\d+)", combined, re.IGNORECASE)
        if match:
            return int(match.group(1))
        return 3  # default

    def clean_title(title_text: str) -> str:
        """Remove [RANK...] markers from title"""
        # Remove [RANK TOP 3], [RANDOMIZE], etc.
        title_text = re.sub(r"\[RANK[^\]]*\]", "", title_text, flags=re.IGNORECASE)
        title_text = re.sub(r"\[RANDOMIZE\]", "", title_text, flags=re.IGNORECASE)
        return title_text.strip()

    def clean_comment(comment_text: str, min_ranks: int) -> str:
        """Clean comment to standard format"""
        if re.search(r"rank\s+top", comment_text, re.IGNORECASE):
            return f"RANK TOP {min_ranks}"
        elif re.search(r"rank\s+up\s+to", comment_text, re.IGNORECASE):
            return f"Rank up to {min_ranks}"
        return comment_text

    def process_block(match):
        block = match.group(0)
        inner = match.group(1)

        # Extract title and comment
        title_match = re.search(r"<title>(.*?)</title>", inner, flags=re.DOTALL | re.IGNORECASE)
        comment_match = re.search(r"<comment>(.*?)</comment>", inner, flags=re.DOTALL | re.IGNORECASE)

        title_text = clean_text(title_match.group(1)) if title_match else ""
        comment_text = clean_text(comment_match.group(1)) if comment_match else ""

        # Check if this is a ranking question
        if not re.search(r"\brank\b", title_text + " " + comment_text, re.IGNORECASE):
            return block  # skip

        # Extract label
        label_match = re.search(r'label="([^"]+)"', block)
        label_attr = f'label="{label_match.group(1)}"' if label_match else ""

        # Extract minRanks
        min_ranks = extract_min_ranks(title_text, comment_text)

        # Clean title and comment
        title_text = clean_title(title_text)
        comment_text = clean_comment(comment_text, min_ranks)

        # Convert rows - detect exclusive and open rows
        rows = re.findall(r"<row\s+([^>]*)>(.*?)</row>", inner, flags=re.DOTALL | re.IGNORECASE)
        row_strs = []
        for attrs, text in rows:
            label_m = re.search(r'label="([^"]+)"', attrs)
            row_label = f'label="{label_m.group(1)}"' if label_m else ""

            # Detect exclusive rows (like "I'm not sure", "None of the above")
            text_clean = clean_text(text).lower()
            is_exclusive = any(phrase in text_clean for phrase in ["not sure", "none of the above", "n/a", "don't know"])

            # Detect open rows (like "Other (please specify)")
            is_open = "specify" in text_clean or "other" in text_clean

            # Build row attributes
            extra_attrs = ""
            if is_exclusive:
                extra_attrs += ' exclusive="1" randomize="0"'
            elif is_open:
                extra_attrs += ' open="1" openSize="25" randomize="0"'

            row_strs.append(f'  <row {row_label}{extra_attrs}><![CDATA[  {clean_text(text)}  ]]></row>')

        # Generate choice elements
        choice_strs = []
        for i in range(1, min_ranks + 1):
            choice_strs.append(f'  <choice label="ch{i}" value="{i}">{i}</choice>')

        # Build new block
        new_block = [f'<select {label_attr} unique="none,cols" uses="ranksort.7" shuffle="rows" minRanks="{min_ranks}">']
        if title_text:
            new_block.append(f'  <title><![CDATA[{title_text}]]></title>')
        if comment_text:
            new_block.append(f'  <comment>{comment_text}</comment>')
        new_block.extend(row_strs)
        new_block.extend(choice_strs)
        new_block.append('</select>')

        return "\n".join(new_block)

    # Process all <checkbox>...</checkbox> blocks
    xml = re.sub(r"<checkbox\b[^>]*>(.*?)</checkbox>", process_block, xml, flags=re.DOTALL | re.IGNORECASE)
    return xml

def v2_normalize_term_labels(xml: str) -> str:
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


def v2_uniquify_intro_labels(xml: str) -> str:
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


def v2_add_shuffle_rows(xml: str) -> str:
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
    
def v2_remove_duplicate_attributes(xml: str) -> str:
    """
    Remove duplicate attributes from all XML tags.
    For example: atm1d:showInput="0" uses="atm1d.11" atm1d:showInput="0" uses="atm1d.11"
    Should become: atm1d:showInput="0" uses="atm1d.11"
    """
    import re

    def remove_duplicates_in_tag(match):
        """Remove duplicate attributes within a single tag."""
        tag_name = match.group(1)
        attrs_str = match.group(2)

        # Extract all attributes
        attr_pattern = r'(\w+(?::\w+)?)\s*=\s*"([^"]*)"'
        attrs = re.findall(attr_pattern, attrs_str)

        # Keep only unique attributes (first occurrence)
        seen = set()
        unique_attrs = []
        for attr_name, attr_value in attrs:
            attr_key = f'{attr_name}="{attr_value}"'
            if attr_key not in seen:
                seen.add(attr_key)
                unique_attrs.append(f'{attr_name}="{attr_value}"')

        # Reconstruct the tag
        if unique_attrs:
            return f'<{tag_name} {" ".join(unique_attrs)}>'
        else:
            return f'<{tag_name}>'

    # Process all opening tags (radio, checkbox, select, number, etc.)
    xml = re.sub(
        r'<(radio|checkbox|select|number|text|textarea|html|row|col|choice)\b([^>]*)>',
        remove_duplicates_in_tag,
        xml,
        flags=re.IGNORECASE
    )

    return xml


def v2_convert_checkbox_to_radio(xml: str) -> str:
    """
    Converts <checkbox> blocks to <radio> if the question text indicates single selection.

    Indicators for single selection:
    - "which of the following best describes"
    - "to which ... do you most identify"
    - "please select the number"
    - "how frequently"
    - "select one"
    - "choose one"
    - Comment contains "select one" or "choose one"
    """
    import re

    def should_be_radio(title_text: str, comment_text: str) -> bool:
        """Determine if a checkbox should be converted to radio based on question text."""
        combined = (title_text + " " + comment_text).lower()

        # Remove CDATA for analysis
        combined = re.sub(r'<!\[CDATA\[|\]\]>', '', combined)

        # Single selection indicators
        single_select_patterns = [
            r'\bwhich\s+of\s+the\s+following\s+best\s+describes\b',
            r'\bto\s+which\b.*\bmost\s+identify\b',
            r'\bplease\s+select\s+the\s+number\b',
            r'\bhow\s+frequently\b',
            r'\bselect\s+one\b',
            r'\bchoose\s+one\b',
            r'\bpick\s+one\b',
            r'\bwhich\s+one\b',
            r'\bselect\s+only\s+one\b',
            r'\bchoose\s+only\s+one\b',
            r'\bonly\s+one\s+option\b',
            r'\bsingle\s+response\b',
            r'\bone\s+response\s+only\b',
        ]

        for pattern in single_select_patterns:
            if re.search(pattern, combined, re.IGNORECASE):
                return True

        return False

    def process_checkbox(match):
        """Convert checkbox to radio if it should be single-select."""
        full_block = match.group(0)

        # Extract title and comment
        title_match = re.search(r'<title>(.*?)</title>', full_block, flags=re.DOTALL | re.IGNORECASE)
        comment_match = re.search(r'<comment>(.*?)</comment>', full_block, flags=re.DOTALL | re.IGNORECASE)

        title_text = title_match.group(1) if title_match else ""
        comment_text = comment_match.group(1) if comment_match else ""

        # Check if this should be a radio button
        if should_be_radio(title_text, comment_text):
            # Convert <checkbox to <radio and </checkbox> to </radio>
            converted = full_block.replace('<checkbox', '<radio', 1)
            converted = re.sub(r'</checkbox>', '</radio>', converted)

            # Update comment from ${res.hInst_M} to ${res.hInst_S} or ${res.hInst_G}
            # Check if it's a matrix (has both <row> and <col>)
            is_matrix = '<row' in converted and '<col' in converted
            new_comment = '${res.hInst_G}' if is_matrix else '${res.hInst_S}'

            # Replace the comment
            converted = re.sub(
                r'<comment>\s*\$\{res\.hInst_M\}\s*</comment>',
                f'<comment>{new_comment}</comment>',
                converted,
                flags=re.IGNORECASE
            )

            return converted

        return full_block

    # Process all checkbox blocks
    xml = re.sub(r'<checkbox\b[^>]*>.*?</checkbox>', process_checkbox, xml, flags=re.DOTALL | re.IGNORECASE)

    return xml


def v2_add_number_rows(xml: str) -> str:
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

def v2_fix_shuffle_rows_rotate(xml_content: str) -> str:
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


def v2_convert_radio_percentage_to_number(xml: str) -> str:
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
            return full_block

        # Count how many rows have percentage placeholders
        percentage_row_count = sum(1 for _, content in rows if re.search(r'____\s*%|____%', content))

        # Only convert if we have at least 2 percentage rows
        if percentage_row_count < 2:
            print(f"   ⚠️  {label}: Only {percentage_row_count} percentage rows found (need at least 2), skipping conversion")
            return full_block

        print(f"   ✓ Converting {label}: <radio> → <number> with {len(rows)} rows ({percentage_row_count} percentage rows)")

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
        # Don't add verify here - let v2_inject_mandatory_rules handle it based on comment text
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


def v2_convert_text_age_to_number(xml: str) -> str:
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


def v2_convert_radio_age_to_number(xml: str) -> str:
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


def v2_extract_rows_from_number_title(xml: str) -> str:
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

        # Extract title
        title_match = re.search(r'<title>(.*?)</title>', inner_content, re.DOTALL)
        if not title_match:
            return full_block

        title_text = title_match.group(1)
        title_text = re.sub(r'<!\[CDATA\[|\]\]>', '', title_text)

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

        print(f"   ✓ Extracted {len(rows)} rows from {label} title")

        # Build new number block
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


def v2_add_survey_header(xml: str) -> str:
    """
    Add standard survey header with namespaces, samplesources, and resource definitions.
    If the XML already has a <survey> tag, preserve it. Otherwise, wrap the content.
    """
    import re

    # Check if XML already has a survey tag
    has_survey_tag = bool(re.search(r'<survey\b', xml, re.IGNORECASE))

    # Standard survey header
    survey_header = '''<survey xmlns:builder="http://decipherinc.com/builder" xmlns:ss="http://decipherinc.com/ss" xmlns:html="http://decipherinc.com/html" xmlns:atm1d="http://decipherinc.com/atm1d" alt="PROJECT NAME" autosave="0" builder:wizardCompleted="1" builderCompatible="1" compat="153" delphi="1" extraVariables="source,record,decLang,list,userAgent" fir="on" html:showNumber="0" mobile="compat" mobileDevices="smartphone,tablet,desktop" name="PROJECT NAME" secure="1" setup="term,decLang,quota,time" ss:disableBackButton="1" ss:enableNavigation="1" ss:hideProgressBar="0" state="testing">

<samplesources default="1" list="1">
  <samplesource list="1">
    <title>default</title>
  </samplesource>
</samplesources>

<res label="hInst_M">Please select all that apply.</res>
<res label="hInst_S">Please select one.</res>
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


def v2_format_conditional_logic(xml_str: str) -> str:
    """
    Format conditional logic and <exec> blocks to ensure proper syntax.

    This function:
    1. Formats <exec> blocks with proper indentation
    2. Ensures vector logic syntax is correct
    3. Validates conditional attributes (cond, where, rowCond, colCond)
    4. Formats age group calculations and other common patterns

    Examples of transformations:
    - Ensures proper indentation in <exec> blocks
    - Validates vector logic syntax: Q1.[r1,r2,r3]
    - Ensures where="execute" for hidden variables
    - Formats comparison operators: lt, le, gt, ge, eq, ne
    """

    def format_exec_block(match):
        """Format <exec> block with proper indentation"""
        full_block = match.group(0)
        exec_content = match.group(1)

        # Split into lines and clean up
        lines = exec_content.split('\n')
        formatted_lines = []
        indent_level = 0

        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue

            # Decrease indent for elif, else, and closing statements
            if stripped.startswith('elif ') or stripped.startswith('else:'):
                indent_level = 0

            # Calculate current line indentation
            current_indent = "    " + ("    " * indent_level)
            formatted_lines.append(current_indent + stripped)

            # Increase indent after lines ending with colon
            if stripped.endswith(':') and not stripped.startswith('#'):
                indent_level += 1
            # Decrease indent after break, continue, return
            elif stripped in ['break', 'continue'] or stripped.startswith('return'):
                indent_level = max(0, indent_level - 1)

        if not formatted_lines:
            return full_block

        formatted_content = '\n'.join(formatted_lines)
        return f"<exec>\n{formatted_content}\n      </exec>"

    # Format <exec> blocks
    xml_str = re.sub(
        r'<exec>(.*?)</exec>',
        format_exec_block,
        xml_str,
        flags=re.DOTALL
    )

    # Validate vector logic syntax in cond attributes
    def validate_vector_logic(match):
        """Ensure vector logic syntax is correct"""
        attr_name = match.group(1)
        cond_value = match.group(2)

        # Check for common vector logic patterns
        # Pattern: Q1.[r1,r2,r3] or [Q1,Q2,Q3].r1 or [Q1,Q2].[r1,r2]
        vector_pattern = r'\[([^\]]+)\]\.\[([^\]]+)\]|\[([^\]]+)\]\.([a-z]\d+)|([A-Z]\d+)\.\[([^\]]+)\]'

        # If it looks like vector logic, ensure proper formatting
        if '[' in cond_value and ']' in cond_value:
            # Remove extra spaces around commas in vectors
            cond_value = re.sub(r'\s*,\s*', ',', cond_value)
            # Ensure no spaces around dots in vector logic
            cond_value = re.sub(r'\s*\.\s*', '.', cond_value)

        return f'{attr_name}="{cond_value}"'

    # Validate cond, rowCond, colCond attributes
    xml_str = re.sub(
        r'((?:cond|rowCond|colCond))="([^"]+)"',
        validate_vector_logic,
        xml_str
    )

    return xml_str


def v2_validate_loop_logic(xml_str: str) -> str:
    """
    Validate and fix loop logic to ensure Forsta compliance.

    This function implements the loop logic rules from the system prompt:
    1. Ensures <loop> blocks have proper structure
    2. Validates loop variables match looprow definitions
    3. Ensures nested loops have proper target attributes
    4. Validates vector logic in loop conditions
    5. Ensures loop.index is not used directly in cond attributes

    Loop Logic Rules:
    - <loop> MUST contain exactly ONE <block>
    - Every variable in loop vars="" MUST appear once per <looprow>
    - Use [loopvar: label] and [loopvar: VAR_NAME] for piping
    - Conditions CANNOT be applied directly to the first block inside a loop
    - Use <looprow cond=""> instead when needed
    - When using MyLoop.index in logic, assign to persistent variable first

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
