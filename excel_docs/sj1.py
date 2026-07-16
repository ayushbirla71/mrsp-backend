import pandas as pd
import json
import os
import asyncio
import uuid
import numpy as np
from sklearn.cluster import KMeans
from dotenv import load_dotenv
from openai import OpenAI, AsyncOpenAI

# =========================================================
# CONFIG
# =========================================================
#F:\Vikky_demokrito\scripts\Excel_verbatim_and_codes.xlsx
FILE_PATH = "/Users/bikimaharana/Downloads/Excel verbatim and codes.xlsx"
# FILE_PATH = r"C:\Users\ramch\vs-code-projects\demo-krito-2\15\15\Excel verbatim and codes.xlsx"
RESP_COL = ["GameComprehension - GameComprehensio"]

OUTPUT_JSON = "/Users/bikimaharana/Downloads/Excel verbatim and codes.json"

os.makedirs("outputsjson", exist_ok=True)


MAX_ONTOLOGY_SAMPLES = 400
MODEL = "gpt-4.1"
TEMPERATURE = 0

QUESTION_ID = None  # user-provided string or None

CONTROL_NET_NAME = "Other / Unclear"

CONTROL_SUBCATEGORIES = [
    {
        "name": "None / No Answer",
        "description": "Respondent provided no meaningful answer.",
        "numeric_code": 997
    },
    {
        "name": "Don't know",
        "description": "Respondent explicitly stated uncertainty.",
        "numeric_code": 998
    }
]

# =========================================================
# SETUP
# =========================================================

# load_dotenv()
# API_KEY = os.getenv("OPENAI_API_KEY")




if not API_KEY:
    raise RuntimeError("OPENAI_API_KEY missing")

sync_client = OpenAI(api_key=API_KEY)
async_client = AsyncOpenAI(api_key=API_KEY)

os.makedirs("outputs", exist_ok=True)

# =========================================================
# HELPERS
# =========================================================

async def embed_texts(texts):
    res = await async_client.embeddings.create(
        model="text-embedding-3-large",
        input=texts
    )
    return [e.embedding for e in res.data]

def extract_json(response):
    txt = ""
    for item in response.output:
        for c in item.content:
            if c.type == "output_text":
                txt += c.text
    return json.loads(txt)

# =========================================================
# LOAD DATA
# =========================================================

df = pd.read_excel(FILE_PATH)

responses = (
    df[RESP_COL[0]]
    .dropna()
    .astype(str)
    .str.strip()
    .unique()
    .tolist()
)

print(f"✅ Loaded {len(responses)} unique responses")

# =========================================================
# SEMANTIC SAMPLING
# =========================================================

embeddings = asyncio.run(embed_texts(responses))
X = np.array(embeddings)

k = min(120, max(30, len(responses) // 25))
labels = KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(X)

samples = []
for cid in range(k):
    idxs = np.where(labels == cid)[0][:2]
    samples.extend(responses[i] for i in idxs)

ontology_samples = samples[:MAX_ONTOLOGY_SAMPLES]

print(f"✅ Sampled {len(ontology_samples)} responses for ontology")

# =========================================================
# GPT ONTOLOGY GENERATION (UNCHANGED PROMPT)
# =========================================================

SYSTEM_PROMPT = """
You are a senior market-research ontology architect with deep expertise in
open-ended response coding across ALL domains
(medical, consumer, gaming, finance, technology, advertising, education).

Your task is to create a MASTER, UNIVERSAL, MEANING-COMPLETE CATEGORY ONTOLOGY
from open-ended survey responses.

The ontology MUST be:
• Domain-agnostic
• Analytically defensible
• Meaning-complete
• Stable across datasets
• Reusable across projects
• Suitable for large-scale automated coding (50+ codes per response allowed)

================================
CORE PRINCIPLE (NON-NEGOTIABLE)
================================

EVERY DISTINCT MEANING expressed by respondents MUST have a place in the ontology.

A “meaning” is ANY explicit reference to:
• A named thing
• An action or decision
• A problem, issue, or trigger
• A reason or justification
• A target, component, or affected area
• A condition or subject matter
• A change, severity, or trend
• A result or outcome
• An intent or future behavior
• A time or frequency reference

DO NOT DROP MEANING.
DO NOT COLLAPSE MEANING.
DO NOT GENERALIZE MEANING.

================================
ATOMICITY RULE (CRITICAL)
================================

Each subcategory MUST represent ONE AND ONLY ONE ATOMIC MEANING.

An atomic meaning:
• Cannot be split further without losing clarity
• Does NOT bundle multiple ideas
• Does NOT mix object + sentiment + reason
• Is reusable across datasets

If a subcategory could capture two different ideas,
IT MUST BE SPLIT.

================================
UNIVERSAL NET DESIGN (MANDATORY)
================================

You MUST organize subcategories under these UNIVERSAL NET TYPES
(use only those that are relevant to the data):

1. Entity  
   WHO or WHICH named authority, organization, brand, person, or institution.

2. Object / Offering  
   WHAT product, service, treatment, system, feature, or item is referenced.

3. Condition / Subject Area  
   WHAT problem domain, condition, topic, or subject is being discussed.

4. Issue / Problem / Trigger  
   WHAT is wrong, failing, causing concern, or motivating action.

5. Target / Component / Affected Area  
   WHERE the issue applies (body part, system, device part, app area, location).

6. Attribute / Property  
   WHAT characteristic or quality of the object
   (functional, physical, visual, structural — NOT emotion).

7. Action / Decision / Event  
   WHAT action occurred or was taken
   (suggested, switched, tested, stopped, started, used).

8. Reason / Justification / Cause  
   WHY an action, decision, or change occurred.

9. Severity / Degree / Trend  
   HOW strong, frequent, intense, or changing something is
   (worsening, too often, very high, mild, severe).

10. Evidence / Proof  
    WHAT evidence, test, data, or information supports a claim.

11. Context / Situation  
    WHERE, WHEN, WITH WHOM, or UNDER WHAT CIRCUMSTANCES something occurs.

12. Outcome / Result / Impact  
    WHAT happened or is expected to happen as a result.

13. Intent / Future Direction  
    WHAT the respondent plans, wants, agrees to, avoids, or considers.

14. Time / Frequency  
    Explicit references to timing, repetition, duration, or stage.

15. Other / Unclear  
    ONLY for responses that contain no analyzable meaning.

================================
ANTI-DUPLICATION & CANONICAL NAMING (STRICT)
================================

1. BEFORE creating a new subcategory, check if the SAME meaning already exists.
2. DO NOT create synonyms, near-synonyms, or spelling variants as separate rows.
3. Use CANONICAL, PROFESSIONAL labels.
4. Handle spelling mistakes, abbreviations, and phonetic variants
   within ONE canonical subcategory.

Examples:
• “Tezspire”, “Tespire” → ONE subcategory: Tezspire
• “Not working”, “ineffective” → ONE subcategory: Treatment Ineffectiveness

Subcategory names MUST be:
• Globally unique
• Stable across datasets
• Neutral and professional
• Meaning-based, not sentiment-based

================================
EMOTION & SENTIMENT (IMPORTANT)
================================

DO NOT create generic emotion categories (e.g., “Hate”, “Afraid”).

ONLY create emotion-related subcategories when:
• The emotion is EXPLICIT
• AND the OBJECT or REASON for the emotion is clear

Example:
• GOOD: Fear of Side Effects
• BAD: Afraid

================================
CONTROL CATEGORY RULE (STRICT)
================================

DO NOT create subcategories for:
• None / No Answer
• Don’t know
• Not sure
• Blank or meaningless text

These CONTROL CATEGORIES will be added externally.

================================
CODING RULES
================================

• Assign UNIQUE INTEGER numeric_code values to ALL subcategories.
• Numeric codes MUST be GLOBAL and sequential starting from 1.
• Write clear, client-ready descriptions.
• Do NOT infer meaning that is not explicitly stated.
• Preserve word-level meaning whenever possible.

================================
OUTPUT RULES (ABSOLUTE)
================================

• Output ONLY valid JSON.
• No markdown.
• No commentary.
• No explanations.
• No extra text.

================================
OUTPUT SCHEMA (DO NOT CHANGE)
================================

{
  "categories": [
    {
      "net": string,
      "net_description": string,
      "sentiment": {
        "positive": number,
        "neutral": number,
        "negative": number
      },
      "confidence": number,
      "active": "Y",
      "subcategories": [
        {
          "name": string,
          "description": string,
          "numeric_code": integer,
          "sentiment": {
            "positive": number,
            "neutral": number,
            "negative": number
          },
          "confidence": number,
          "active": "Y"
        }
      ]
    }
  ]
}
"""

resp = sync_client.responses.create(
    model=MODEL,
    temperature=TEMPERATURE,
    input=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps({"responses": ontology_samples})}
    ]
)

ontology = extract_json(resp)

# =========================================================
# ENSURE CONTROL NET EXISTS
# =========================================================

control_net = None
for cat in ontology["categories"]:
    if cat["net"].strip().lower() == CONTROL_NET_NAME.lower():
        control_net = cat
        break

if not control_net:
    control_net = {
        "net": CONTROL_NET_NAME,
        "net_description": "Responses that contain no analyzable meaning.",
        "sentiment": {"positive": 0, "neutral": 0, "negative": 0},
        "confidence": 1.0,
        "active": "Y",
        "subcategories": []
    }
    ontology["categories"].append(control_net)

existing_codes = {
    sub["numeric_code"]
    for cat in ontology["categories"]
    for sub in cat.get("subcategories", [])
}

for sub in CONTROL_SUBCATEGORIES:
    if sub["numeric_code"] not in existing_codes:
        control_net["subcategories"].append({
            "name": sub["name"],
            "description": sub["description"],
            "numeric_code": sub["numeric_code"],
            "sentiment": {"positive": 0, "neutral": 0, "negative": 0},
            "confidence": 1.0,
            "active": "Y"
        })

# =========================================================
# FLATTEN INTO REQUIRED JSON FORMAT
# =========================================================

flat_output = []

for net in ontology["categories"]:
    net_id = str(uuid.uuid4())

    # NET ENTRY
    flat_output.append({
        "id": net_id,
        "questionId": QUESTION_ID,
        "category": net["net"],
        "parentCategory": None,
        "description": net.get("net_description", ""),
        "numericCode": None,
        "mappedCount": 0,
        "mappedPercent": 0,
        "isNetCategory": True,
        "active": "Y"
    })

    # SUBCATEGORIES
    for sub in net.get("subcategories", []):
        flat_output.append({
            "id": str(uuid.uuid4()),
            "questionId": QUESTION_ID,
            "category": sub["name"],
            "parentCategory": net["net"],
            "description": sub.get("description", ""),
            "numericCode": sub["numeric_code"],
            "mappedCount": 0,
            "mappedPercent": 0,
            "isNetCategory": False,
            "active": "Y"
        })

# =========================================================
# SAVE FINAL JSON
# =========================================================

with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(flat_output, f, indent=2, ensure_ascii=False)

print("🎉 STAGE 1 COMPLETE — FLAT CATEGORY JSON READY")
print(f"📄 Output → {OUTPUT_JSON}")



