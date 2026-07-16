"""Service for generating codebook from Excel file using GPT"""
import pandas as pd
import json
import uuid
import asyncio
import numpy as np
from sklearn.cluster import KMeans
from openai import OpenAI, AsyncOpenAI
from django.conf import settings
import os


# Configuration
MAX_ONTOLOGY_SAMPLES = 400
MODEL = "gpt-4.1"
TEMPERATURE = 0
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


def get_openai_clients():
    """Get OpenAI sync and async clients"""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not found in environment variables")
    
    sync_client = OpenAI(api_key=api_key)
    async_client = AsyncOpenAI(api_key=api_key)
    return sync_client, async_client


async def embed_texts(texts, async_client):
    """Generate embeddings for texts"""
    res = await async_client.embeddings.create(
        model="text-embedding-3-large",
        input=texts
    )
    return [e.embedding for e in res.data]


def extract_json(response):
    """Extract JSON from OpenAI response - matches sj1.py exactly"""
    txt = ""
    for item in response.output:
        for c in item.content:
            if c.type == "output_text":
                txt += c.text
    print(f"📝 Raw GPT response: {txt[:500]}...")  # Debug log
    return json.loads(txt)


def load_responses_from_excel(file_path, response_column):
    """Load unique responses from Excel file"""
    df = pd.read_excel(file_path)
    
    if response_column not in df.columns:
        raise ValueError(f"Column '{response_column}' not found in Excel file. Available columns: {list(df.columns)}")
    
    responses = (
        df[response_column]
        .dropna()
        .astype(str)
        .str.strip()
        .unique()
        .tolist()
    )
    
    return responses


async def semantic_sampling(responses, async_client):
    """Perform semantic sampling using embeddings and clustering"""
    if len(responses) == 0:
        return []
    
    # Generate embeddings
    embeddings = await embed_texts(responses, async_client)
    X = np.array(embeddings)
    
    # Determine number of clusters
    k = min(120, max(30, len(responses) // 25))
    
    # Perform clustering
    labels = KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(X)
    
    # Sample from each cluster
    samples = []
    for cid in range(k):
        idxs = np.where(labels == cid)[0][:2]
        samples.extend(responses[i] for i in idxs)
    
    # Limit to max samples
    ontology_samples = samples[:MAX_ONTOLOGY_SAMPLES]
    
    return ontology_samples


def get_system_prompt():
    """Get the system prompt for GPT ontology generation"""
    return """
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

A "meaning" is ANY explicit reference to:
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
• "Tezspire", "Tespire" → ONE subcategory: Tezspire
• "Not working", "ineffective" → ONE subcategory: Treatment Ineffectiveness

Subcategory names MUST be:
• Globally unique
• Stable across datasets
• Neutral and professional
• Meaning-based, not sentiment-based

================================
EMOTION & SENTIMENT (IMPORTANT)
================================

DO NOT create generic emotion categories (e.g., "Hate", "Afraid").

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
• Don't know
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


def generate_codebook(file_path, response_column, codebook_id=None):
    """
    Main function to generate codebook from Excel file
    Returns: flat_output (list of dicts in the format shown in the example)
    """
    try:
        # Get OpenAI clients
        sync_client, async_client = get_openai_clients()

        # Load responses from Excel
        print(f"📂 Loading responses from {file_path}, column: {response_column}")
        responses = load_responses_from_excel(file_path, response_column)
        print(f"✅ Loaded {len(responses)} unique responses")

        # Perform semantic sampling
        print(f"🔬 Performing semantic sampling...")
        ontology_samples = asyncio.run(semantic_sampling(responses, async_client))
        print(f"✅ Sampled {len(ontology_samples)} responses for ontology")

        # Generate ontology using GPT
        print(f"🤖 Generating ontology with GPT...")
        system_prompt = get_system_prompt()

        resp = sync_client.responses.create(
            model=MODEL,
            temperature=TEMPERATURE,
            input=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps({"responses": ontology_samples})}
            ]
        )

        ontology = extract_json(resp)
        print(f"✅ Ontology generated")
    except Exception as e:
        print(f"❌ Error in codebook generation: {str(e)}")
        import traceback
        traceback.print_exc()
        raise

    # Ensure control net exists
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

    # Add control subcategories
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

    # Flatten into required JSON format
    flat_output = []

    for net in ontology["categories"]:
        net_id = str(uuid.uuid4())

        # NET ENTRY
        flat_output.append({
            "id": net_id,
            "questionId": codebook_id,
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
                "questionId": codebook_id,
                "category": sub["name"],
                "parentCategory": net["net"],
                "description": sub.get("description", ""),
                "numericCode": sub["numeric_code"],
                "mappedCount": 0,
                "mappedPercent": 0,
                "isNetCategory": False,
                "active": "Y"
            })

    print(f"🎉 Codebook generation complete! Generated {len(flat_output)} categories")

    return flat_output


# =========================================================
# STAGE 2: MAPPING RESPONSES TO CODEBOOK (sj2.py)
# =========================================================

BATCH_SIZE = 10
MAX_CODES = 12
FALLBACK_CODE = 997
CONTROL_CODES = {997, 998}


def get_mapping_system_prompt():
    """Get the system prompt for GPT mapping - From sj2.py"""
    return """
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
• "wheezing and crackling" → TWO Issue codes
• "getting worse" → Severity / Trend
• "because of X" → Reason + Issue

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
10. NEVER use "Unclear" if any Issue, Action, Condition, Severity, or Context exists.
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


def build_code_slots(codes):
    """Build code slots dictionary - From sj2.py"""
    slots = {}
    for i in range(1, MAX_CODES + 1):
        slots[f"Code{i}"] = codes[i - 1] if i - 1 < len(codes) else None
    return slots


def build_ontology_for_gpt(codebook_json):
    """Build ontology structure for GPT from flat codebook JSON"""
    nets = {}
    valid_codes = set()

    # First pass: create nets
    for row in codebook_json:
        if row["isNetCategory"]:
            nets[row["category"]] = {
                "net": row["category"],
                "description": row["description"],
                "subcategories": []
            }

    # Second pass: add subcategories
    for row in codebook_json:
        if not row["isNetCategory"] and row["numericCode"] is not None:
            parent = row["parentCategory"]
            if parent in nets:
                nets[parent]["subcategories"].append({
                    "name": row["category"],
                    "description": row["description"],
                    "code": row["numericCode"]
                })
                valid_codes.add(row["numericCode"])

    return list(nets.values()), valid_codes


def map_responses_to_codebook(file_path, response_column, codebook_json, question_id=None):
    """
    Stage 2: Map responses to codebook - From sj2.py
    Returns: mapped_output (list of dicts)
    """
    import math

    try:
        # Get OpenAI client
        sync_client, _ = get_openai_clients()

        # Load all responses from Excel (not unique, all rows)
        print(f"📂 Loading responses from {file_path}, column: {response_column}")
        df = pd.read_excel(file_path)

        if response_column not in df.columns:
            raise ValueError(f"Column '{response_column}' not found in Excel file.")

        responses = (
            df[response_column]
            .dropna()
            .astype(str)
            .str.strip()
            .tolist()
        )
        print(f"✅ Loaded {len(responses)} responses")

        # Build ontology for GPT
        ontology_for_gpt, valid_codes = build_ontology_for_gpt(codebook_json)
        print(f"✅ Ontology loaded with {len(valid_codes)} valid codes")

        # Get system prompt
        system_prompt = get_mapping_system_prompt()

        # Process in batches
        final_output = []
        total_batches = math.ceil(len(responses) / BATCH_SIZE)

        for i in range(total_batches):
            batch = responses[i * BATCH_SIZE:(i + 1) * BATCH_SIZE]
            print(f"🔄 Processing batch {i + 1}/{total_batches}...")

            resp = sync_client.responses.create(
                model=MODEL,
                temperature=TEMPERATURE,
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps({
                        "ontology": ontology_for_gpt,
                        "responses": batch
                    })}
                ]
            )

            parsed = extract_json(resp)

            for row in parsed:
                codes = sorted(set(c for c in row["codes"] if c in valid_codes))[:MAX_CODES]
                if not codes:
                    codes = [FALLBACK_CODE]

                final_output.append({
                    "responseId": str(uuid.uuid4()),
                    "questionId": question_id,
                    "responseText": row["response"],
                    "confidence": round(float(row["confidence"]), 2),
                    "reason": row["reason"],
                    "codes": build_code_slots(codes)
                })

        print(f"🎉 Mapping complete! Mapped {len(final_output)} responses")
        return final_output

    except Exception as e:
        print(f"❌ Error in mapping: {str(e)}")
        import traceback
        traceback.print_exc()
        raise


# =========================================================
# STAGE 3: REPORT GENERATION
# =========================================================

CONTROL_CODES = {997, 998}


def generate_report(codebook_json: list, mapped_json: list, codebook_id: str) -> dict:
    """
    Generate comprehensive report from codebook and mapped responses.

    Args:
        codebook_json: List of category dicts from codebook
        mapped_json: List of mapped response dicts
        codebook_id: The codebook identifier

    Returns:
        Dict with all report data ready for charts/graphs
    """
    from collections import Counter, defaultdict
    import hashlib

    print(f"📊 Generating report for {codebook_id}...")

    total_responses = len(mapped_json)
    if total_responses == 0:
        return _empty_report()

    # =========================================================
    # BUILD LOOKUPS
    # =========================================================

    code_to_category = {}
    net_categories = []
    sub_categories = []

    for cat in codebook_json:
        if cat.get("numericCode") is not None:
            code_to_category[cat["numericCode"]] = cat

        if cat.get("isNetCategory"):
            net_categories.append(cat)
        else:
            sub_categories.append(cat)

    total_categories = len(code_to_category)
    total_net_categories = len(net_categories)
    total_sub_categories = len(sub_categories)

    # =========================================================
    # COUNT CATEGORY USAGE
    # =========================================================

    code_counter = Counter()
    codes_per_response = []
    all_confidences = []
    response_lengths = []

    for resp in mapped_json:
        codes = resp.get("codes", {})
        non_null_codes = [c for c in codes.values() if c is not None]
        codes_per_response.append(len(non_null_codes))

        for code in non_null_codes:
            code_counter[code] += 1

        if "confidence" in resp:
            all_confidences.append(resp["confidence"])

        if "responseText" in resp:
            response_lengths.append(len(resp["responseText"]))

    avg_codes_per_response = sum(codes_per_response) / len(codes_per_response) if codes_per_response else 0
    avg_confidence = sum(all_confidences) / len(all_confidences) if all_confidences else 0

    # =========================================================
    # CATEGORY USAGE REPORT
    # =========================================================

    category_usage = []

    for code, count in code_counter.items():
        cat = code_to_category.get(code)
        if not cat:
            continue

        category_usage.append({
            "numericCode": code,
            "category": cat.get("category"),
            "parentCategory": cat.get("parentCategory"),
            "isNetCategory": cat.get("isNetCategory", False),
            "count": count,
            "percent": round((count / total_responses) * 100, 2)
        })

    category_usage = sorted(category_usage, key=lambda x: x["count"], reverse=True)

    # =========================================================
    # CODE POSITION ANALYSIS
    # =========================================================

    position_counter = defaultdict(lambda: defaultdict(int))

    for resp in mapped_json:
        codes = resp.get("codes", {})
        for pos, (key, code) in enumerate(codes.items(), start=1):
            if code is not None:
                position_counter[code][f"Code{pos}"] += 1

    code_position_report = []

    for code, positions in position_counter.items():
        cat = code_to_category.get(code)

        entry = {
            "numericCode": code,
            "category": cat.get("category") if cat else None,
            "parentCategory": cat.get("parentCategory") if cat else None,
            "total": sum(positions.values())
        }
        entry.update(dict(positions))
        code_position_report.append(entry)

    code_position_report = sorted(code_position_report, key=lambda x: x["total"], reverse=True)

    # =========================================================
    # CONTROL CODES SUMMARY
    # =========================================================

    control_summary = []

    for code in CONTROL_CODES:
        count = sum(
            1 for resp in mapped_json
            if code in (resp.get("codes", {}).values())
        )

        cat = code_to_category.get(code)
        control_summary.append({
            "numericCode": code,
            "category": cat.get("category") if cat else f"Control {code}",
            "count": count,
            "percent": round((count / total_responses) * 100, 2)
        })

    # =========================================================
    # PARENT CATEGORY AGGREGATION (for pie charts)
    # =========================================================

    parent_agg = defaultdict(lambda: {"count": 0, "children": []})

    for usage in category_usage:
        if usage["isNetCategory"]:
            continue

        parent = usage.get("parentCategory") or "Uncategorized"
        parent_agg[parent]["count"] += usage["count"]
        parent_agg[parent]["children"].append({
            "category": usage["category"],
            "numericCode": usage["numericCode"],
            "count": usage["count"],
            "percent": usage["percent"]
        })

    parent_category_summary = []
    for parent, data in parent_agg.items():
        parent_category_summary.append({
            "parentCategory": parent,
            "totalCount": data["count"],
            "percent": round((data["count"] / total_responses) * 100, 2),
            "childCount": len(data["children"]),
            "childCategories": sorted(data["children"], key=lambda x: x["count"], reverse=True)
        })

    parent_category_summary = sorted(parent_category_summary, key=lambda x: x["totalCount"], reverse=True)

    # =========================================================
    # CONFIDENCE DISTRIBUTION (for histograms)
    # =========================================================

    confidence_buckets = [0] * 10  # 0.0-0.1, 0.1-0.2, ..., 0.9-1.0

    for conf in all_confidences:
        bucket_idx = min(int(conf * 10), 9)
        confidence_buckets[bucket_idx] += 1

    confidence_distribution = []
    for i, count in enumerate(confidence_buckets):
        confidence_distribution.append({
            "range": f"{i/10:.1f}-{(i+1)/10:.1f}",
            "rangeStart": i / 10,
            "rangeEnd": (i + 1) / 10,
            "count": count,
            "percent": round((count / len(all_confidences)) * 100, 2) if all_confidences else 0
        })

    # =========================================================
    # SENTIMENT ANALYSIS (based on category keywords)
    # =========================================================

    positive_keywords = ["positive", "good", "great", "love", "like", "happy", "enjoy", "best", "excellent"]
    negative_keywords = ["negative", "bad", "hate", "dislike", "worst", "terrible", "poor", "awful"]

    sentiment_counts = {"positive": 0, "negative": 0, "neutral": 0}

    for usage in category_usage:
        cat_name = (usage.get("category") or "").lower()
        count = usage["count"]

        if any(kw in cat_name for kw in positive_keywords):
            sentiment_counts["positive"] += count
        elif any(kw in cat_name for kw in negative_keywords):
            sentiment_counts["negative"] += count
        else:
            sentiment_counts["neutral"] += count

    total_sentiment = sum(sentiment_counts.values())
    sentiment_summary = {
        "positive": {
            "count": sentiment_counts["positive"],
            "percent": round((sentiment_counts["positive"] / total_sentiment) * 100, 2) if total_sentiment else 0
        },
        "negative": {
            "count": sentiment_counts["negative"],
            "percent": round((sentiment_counts["negative"] / total_sentiment) * 100, 2) if total_sentiment else 0
        },
        "neutral": {
            "count": sentiment_counts["neutral"],
            "percent": round((sentiment_counts["neutral"] / total_sentiment) * 100, 2) if total_sentiment else 0
        }
    }

    # =========================================================
    # TOP CATEGORIES
    # =========================================================

    top_categories = category_usage[:10]

    # =========================================================
    # RESPONSE LENGTH STATS
    # =========================================================

    response_length_stats = {
        "avgLength": round(sum(response_lengths) / len(response_lengths), 2) if response_lengths else 0,
        "minLength": min(response_lengths) if response_lengths else 0,
        "maxLength": max(response_lengths) if response_lengths else 0,
        "totalResponses": len(response_lengths)
    }

    # Length distribution buckets
    length_buckets = {"0-50": 0, "51-100": 0, "101-200": 0, "201-500": 0, "500+": 0}
    for length in response_lengths:
        if length <= 50:
            length_buckets["0-50"] += 1
        elif length <= 100:
            length_buckets["51-100"] += 1
        elif length <= 200:
            length_buckets["101-200"] += 1
        elif length <= 500:
            length_buckets["201-500"] += 1
        else:
            length_buckets["500+"] += 1

    response_length_stats["distribution"] = [
        {"range": k, "count": v, "percent": round((v / len(response_lengths)) * 100, 2) if response_lengths else 0}
        for k, v in length_buckets.items()
    ]

    # =========================================================
    # CHART-READY DATA
    # =========================================================

    chart_data = {
        # Pie chart data for parent categories
        "pieChart": {
            "labels": [p["parentCategory"] for p in parent_category_summary[:8]],
            "values": [p["totalCount"] for p in parent_category_summary[:8]],
            "percentages": [p["percent"] for p in parent_category_summary[:8]]
        },
        # Bar chart for top categories
        "barChart": {
            "labels": [c["category"] for c in top_categories],
            "values": [c["count"] for c in top_categories],
            "percentages": [c["percent"] for c in top_categories]
        },
        # Horizontal bar for code positions
        "horizontalBar": {
            "labels": [c["category"] for c in code_position_report[:10] if c["category"]],
            "datasets": {
                "Code1": [c.get("Code1", 0) for c in code_position_report[:10]],
                "Code2": [c.get("Code2", 0) for c in code_position_report[:10]],
                "Code3": [c.get("Code3", 0) for c in code_position_report[:10]],
            }
        },
        # Line/Area chart for confidence distribution
        "confidenceChart": {
            "labels": [c["range"] for c in confidence_distribution],
            "values": [c["count"] for c in confidence_distribution]
        },
        # Donut chart for sentiment
        "sentimentDonut": {
            "labels": ["Positive", "Negative", "Neutral"],
            "values": [
                sentiment_summary["positive"]["count"],
                sentiment_summary["negative"]["count"],
                sentiment_summary["neutral"]["count"]
            ],
            "colors": ["#4CAF50", "#F44336", "#9E9E9E"]
        }
    }

    # =========================================================
    # VERSION HASHES
    # =========================================================

    codebook_hash = hashlib.md5(json.dumps(codebook_json, sort_keys=True).encode()).hexdigest()
    mapping_hash = hashlib.md5(json.dumps(mapped_json, sort_keys=True).encode()).hexdigest()

    print(f"✅ Report generated for {codebook_id}")

    return {
        "summary": {
            "total_responses": total_responses,
            "total_categories": total_categories,
            "total_net_categories": total_net_categories,
            "total_sub_categories": total_sub_categories,
            "avg_codes_per_response": round(avg_codes_per_response, 2),
            "avg_confidence": round(avg_confidence, 4)
        },
        "category_usage": category_usage,
        "code_position_report": code_position_report,
        "control_summary": control_summary,
        "parent_category_summary": parent_category_summary,
        "confidence_distribution": confidence_distribution,
        "sentiment_summary": sentiment_summary,
        "top_categories": top_categories,
        "response_length_stats": response_length_stats,
        "chart_data": chart_data,
        "codebook_version_hash": codebook_hash,
        "mapping_version_hash": mapping_hash
    }


def _empty_report():
    """Return empty report structure"""
    return {
        "summary": {
            "total_responses": 0,
            "total_categories": 0,
            "total_net_categories": 0,
            "total_sub_categories": 0,
            "avg_codes_per_response": 0,
            "avg_confidence": 0
        },
        "category_usage": [],
        "code_position_report": [],
        "control_summary": [],
        "parent_category_summary": [],
        "confidence_distribution": [],
        "sentiment_summary": {"positive": {"count": 0, "percent": 0}, "negative": {"count": 0, "percent": 0}, "neutral": {"count": 0, "percent": 0}},
        "top_categories": [],
        "response_length_stats": {"avgLength": 0, "minLength": 0, "maxLength": 0, "totalResponses": 0, "distribution": []},
        "chart_data": {},
        "codebook_version_hash": None,
        "mapping_version_hash": None
    }
