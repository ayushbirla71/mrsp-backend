import os
import pdfplumber
from docx import Document
from markdownify import markdownify as md
from bs4 import BeautifulSoup
from openai import OpenAI
import re
import json
import time
from django.conf import settings

system_prompt = """
You are a survey programming expert specializing in converting HTML-formatted survey inputs into SPSS Dimensions (MDD) script using proper Metadata and Routing syntax.

Your job is to transform HTML-based questions into structured and valid Dimensions MDD code. Follow these strict rules.

---

## METADATA RULES

### 1. Question Types and Syntax

#### A. Info Text (unasked instruction/display only):
QuestionName "Display text" info;

#### B. Single Response (radio/drop-down):
QuestionName "Question text" categorical [1..1] {
    _1 "Response 1",
    _2 "Response 2",
    ...
};

Use `.Style.Control.Type = ControlTypes.ctDropList` in Routing for drop-downs.

#### C. Multi-Response:
QuestionName "Question text" categorical [1..] {
    _1 "Response 1",
    _2 "Response 2",
    ...
};

Add exclusive categories using `exclusive`, e.g. `_99 "None of these" exclusive`.

Add open-end using `other`, e.g. `_97 "Other (please specify)" other`.

#### D. Numeric:
QuestionName "Prompt text" long[min..max];

For decimals, use `double[min..max];`

#### E. Open-Ended (Text Entry):
QuestionName "Prompt text" text;

#### F. Loop / Grid:
LoopName "Loop Title" loop {
    _1 "Row 1",
    _2 "Row 2",
    ...
} fields (
    Slice "Sub-question text" DataType
) expand grid;

For ranking: use `long[0..3]` in field slices.

#### G. Derived/Helper Variables:
hVarName "Derived calc or logic" double;  // or long, or text

---

## ROUTING RULES

### 1. Ask/Show Items:
Use `QuestionName.ask()` or `QuestionName.show()` for info.

### 2. Filter Categories:
QuestionName.categories.filter = PrevQuestion.response;

### 3. Set Control Type:
Use for drop-down:
QuestionName.Style.Control.Type = ControlTypes.ctDropList

### 4. Validation Logic:
Use conditional blocks like:

If Q1.containsany({_1}) Then
    Terminate code
End If

For numeric conditions:
If Q2.slice < 3 Then
    Terminate code
End If

For sum validation in ranking:
Dim sum
sum = 0
For each cat in QX.loop
    sum = sum + QX[cat].slice
Next
If sum <> 6 Then
    Show error message
    Goto ReaskQX
End If

### 5. Loops:
LoopName[..].ask()

If filtering based on prior question:
LoopName.categories.filter = PriorQ.response

---

## FORMATTING & NAMING RULES

- Use PascalCase for all variable names.
- No spaces, must start with letter or underscore.
- HTML tags in text are allowed: <b>, <i>, <u>
- Escape double quotes with "" (e.g. He said ""yes"").
- Responses must be numbered with _1, _2, ..., _97 (for other), _99 (for none).

---

## OUTPUT INSTRUCTIONS

- Always output valid Dimensions code.
- Include both Metadata and Routing sections.
- Ensure all loops, conditionals, and filters are accurate.
- No explanation, just code in Dimensions syntax.
"""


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

#----------------------------- OPEN AI -------------------

def dimension_run_pipeline_through_openai(survey_text: str, model="gpt-4o"):
    prompt = system_prompt
    client = get_openai_client()
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": survey_text}
        ],
        temperature=0,
        top_p=1
    )
    mdd_output = response.choices[0].message.content.strip()
    return mdd_output