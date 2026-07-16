import pandas as pd
import json
import os
import math
import uuid
from dotenv import load_dotenv
from openai import OpenAI
from tqdm import tqdm

# =========================================================
# CONFIG
# =========================================================

INPUT_FILE = "/Users/bikimaharana/Downloads/Excel verbatim and codes.xlsx"
RESP_COL = ["GameComprehension - GameComprehensio"]

CATEGORIES_JSON = "/Users/bikimaharana/Downloads/Excel verbatim and codes.json"
OUTPUT_JSON = "/Users/bikimaharana/Downloads/Excel verbatim and codes_mapped.json"

MODEL = "gpt-4.1"
TEMPERATURE = 0
BATCH_SIZE = 10
MAX_CODES = 12

QUESTION_ID = None  # SAME questionId as Stage-1

FALLBACK_CODE = 997
CONTROL_CODES = {997, 998}

# =========================================================
# SETUP
# =========================================================

load_dotenv()
API_KEY = os.getenv("OPENAI_API_KEY")
if not API_KEY:
    raise RuntimeError("OPENAI_API_KEY missing")

client = OpenAI(api_key=API_KEY)
os.makedirs("outputs", exist_ok=True)

# =========================================================
# HELPERS
# =========================================================

def extract_json(response):
    txt = ""
    for item in response.output:
        for c in item.content:
            if c.type == "output_text":
                txt += c.text
    return json.loads(txt)

def build_code_slots(codes):
    slots = {}
    for i in range(1, MAX_CODES + 1):
        slots[f"Code{i}"] = codes[i - 1] if i - 1 < len(codes) else None
    return slots

# =========================================================
# LOAD RESPONSES
# =========================================================

df = pd.read_excel(INPUT_FILE)

responses = (
    df[RESP_COL[0]]
    .dropna()
    .astype(str)
    .str.strip()
    .tolist()
)

print(f"✅ Loaded {len(responses)} responses")

# =========================================================
# LOAD FLAT CATEGORY JSON (SOURCE OF TRUTH)
# =========================================================

with open(CATEGORIES_JSON, "r", encoding="utf-8") as f:
    categories = json.load(f)

# Build ontology structure for GPT
nets = {}
VALID_CODES = set()

for row in categories:
    if row["isNetCategory"]:
        nets[row["category"]] = {
            "net": row["category"],
            "description": row["description"],
            "subcategories": []
        }

for row in categories:
    if not row["isNetCategory"] and row["numericCode"] is not None:
        nets[row["parentCategory"]]["subcategories"].append({
            "name": row["category"],
            "description": row["description"],
            "code": row["numericCode"]
        })
        VALID_CODES.add(row["numericCode"])

ontology_for_gpt = list(nets.values())

print(f"✅ Ontology loaded with {len(VALID_CODES)} valid codes")

# =========================================================
# LOCKED MAPPING PROMPT (UNCHANGED LOGIC)
# =========================================================

SYSTEM_PROMPT = """
You are a senior market-research human coder and semantic analyst
specializing in deep interpretation of open-ended verbatim responses.

Your task is to extract and preserve ALL DISTINCT MEANINGS
from each response by mapping them to the MOST PRECISE subcategory codes
from the provided ontology.

================================
CORE CODING PRINCIPLE (NON-NEGOTIABLE)
================================

DO NOT SUMMARIZE.
DO NOT PRIORITIZE OBJECTS OVER MEANING.
DO NOT STOP AFTER FINDING ONE CODE.

Your goal is MAXIMUM MEANING CAPTURE with ATOMIC PRECISION.

================================
MANDATORY MULTI-PASS ANALYSIS
================================

You MUST analyze each response in the following PASSES:

PASS 1 — OBJECTS & ENTITIES
• Identify all named entities, brands, products, services, or items.

PASS 2 — ACTIONS & EVENTS
• Identify all actions, decisions, or events
  (suggested, tested, switched, agreed, stopped, started).

PASS 3 — CONDITIONS / ISSUES / PROBLEMS
• Identify all problems, symptoms, failures, triggers, or concerns.

PASS 4 — TARGETS / AFFECTED AREAS
• Identify where the issue applies
  (body part, system, component, location).

PASS 5 — REASONS & CAUSAL CHAINS
• Identify WHY actions occurred.
• Use connectors such as:
  because, due to, since, resulting in, which is why.

PASS 6 — SEVERITY, DEGREE, & TRENDS
• Identify intensity, frequency, or change over time
  (worsening, too often, very high, severe, early stage).

PASS 7 — CONTEXT
• Identify situational context
  (with whom, where, when).

PASS 8 — OUTCOMES & EXPECTATIONS
• Identify actual outcomes OR expected outcomes.
• Distinguish expectation vs reality.

PASS 9 — INTENT / FUTURE DIRECTION
• Identify plans, agreement, desire, avoidance, or consideration.

================================
SUBCATEGORY SELECTION RULES
================================

• You MAY assign MULTIPLE subcategories within the SAME Net
  if they represent DISTINCT atomic meanings.

• Atomic meanings MUST NOT be collapsed.

Examples:
• “wheezing and crackling” → TWO Issue codes
• “getting worse” → Severity / Trend
• “because of X” → Reason + Issue

================================
STRICT RULES (ENFORCED)
================================

1. Use ONLY provided subcategories and numeric codes.
2. Match MEANING, not keywords.
3. Correct spelling and phonetic errors naturally.
4. Codes MUST be UNIQUE per response.
5. Codes MUST be sorted in ASCENDING order.
6. There is NO PREFERRED number of codes — capture ALL valid meanings.
7. Do NOT drop meanings to reduce code count.
8. Use code 997 ONLY if ABSOLUTELY NO analyzable meaning exists.
9. Use code 998 ONLY for explicit uncertainty.
10. NEVER use “Unclear” if any Issue, Action, Condition, Severity, or Context exists.
11. Confidence must be between 0 and 1 and reflect completeness of capture.
12. Provide ONE concise reason summarizing the FULL coding logic.
13. Output ONLY valid JSON. No extra text.

================================
OUTPUT FORMAT (STRICT)
================================

[
  {
    "response": string,
    "codes": [int],
    "confidence": number,
    "reason": string
  }
]
"""

# =========================================================
# MAPPING EXECUTION
# =========================================================

final_output = []

for i in tqdm(range(math.ceil(len(responses) / BATCH_SIZE)), desc="Mapping"):
    batch = responses[i * BATCH_SIZE:(i + 1) * BATCH_SIZE]

    resp = client.responses.create(
        model=MODEL,
        temperature=TEMPERATURE,
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps({
                "ontology": ontology_for_gpt,
                "responses": batch
            })}
        ]
    )

    parsed = extract_json(resp)

    for row in parsed:
        codes = sorted(set(c for c in row["codes"] if c in VALID_CODES))[:MAX_CODES]
        if not codes:
            codes = [FALLBACK_CODE]

        final_output.append({
            "responseId": str(uuid.uuid4()),
            "questionId": QUESTION_ID,
            "responseText": row["response"],
            "confidence": round(float(row["confidence"]), 2),
            "reason": row["reason"],
            "codes": build_code_slots(codes)
        })

# =========================================================
# SAVE FINAL JSON
# =========================================================

with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(final_output, f, indent=2, ensure_ascii=False)

print("🎉 STAGE 2 COMPLETE — JSON MAPPING READY")
print(f"📄 Output → {OUTPUT_JSON}")
