import json
import os
from collections import Counter, defaultdict

# =========================================================
# CONFIG
# =========================================================

CATEGORIES_FILE = "outputsjson/categories_flat.json"
MAPPED_FILE = "outputsjson/mapped_responses.json"
REPORTS_FILE = "outputsjson/reports.json"

CONTROL_CODES = {997, 998}

os.makedirs("outputs", exist_ok=True)

# =========================================================
# LOAD INPUT FILES
# =========================================================

with open(CATEGORIES_FILE, "r", encoding="utf-8") as f:
    categories = json.load(f)

with open(MAPPED_FILE, "r", encoding="utf-8") as f:
    mapped_responses = json.load(f)

TOTAL_RESPONSES = len(mapped_responses)

print(f"✅ Loaded {TOTAL_RESPONSES} mapped responses")

# =========================================================
# BUILD LOOKUPS
# =========================================================

code_to_category = {}
for cat in categories:
    if not cat["isNetCategory"] and cat["numericCode"] is not None:
        code_to_category[cat["numericCode"]] = cat

# =========================================================
# COUNT CATEGORY USAGE
# =========================================================

code_counter = Counter()

for resp in mapped_responses:
    for code in resp["codes"].values():
        if code is not None:
            code_counter[code] += 1

# =========================================================
# REPORT — CATEGORY USAGE
# =========================================================

category_usage = []

for code, count in code_counter.items():
    cat = code_to_category.get(code)
    if not cat:
        continue

    category_usage.append({
        "numericCode": code,
        "category": cat["category"],
        "parentCategory": cat["parentCategory"],
        "mappedCount": count,
        "mappedPercent": round((count / TOTAL_RESPONSES) * 100, 2)
    })

# =========================================================
# REPORT — CODE POSITION ANALYSIS
# =========================================================

position_counter = defaultdict(lambda: defaultdict(int))

for resp in mapped_responses:
    for pos, code in enumerate(resp["codes"].values(), start=1):
        if code is not None:
            position_counter[code][f"Code{pos}"] += 1

code_position_report = []

for code, positions in position_counter.items():
    cat = code_to_category.get(code)

    entry = {
        "numericCode": code,
        "category": cat["category"] if cat else None,
        "parentCategory": cat["parentCategory"] if cat else None,
        "total": sum(positions.values())
    }
    entry.update(positions)
    code_position_report.append(entry)

# =========================================================
# REPORT — CONTROL / RESPONSE QUALITY
# =========================================================

control_summary = []

for code in CONTROL_CODES:
    count = sum(
        1 for resp in mapped_responses
        if code in resp["codes"].values()
    )

    control_summary.append({
        "numericCode": code,
        "count": count,
        "percent": round((count / TOTAL_RESPONSES) * 100, 2)
    })

# =========================================================
# FINAL REPORT OBJECT
# =========================================================

reports = {
    "summary": {
        "totalResponses": TOTAL_RESPONSES,
        "totalCategories": len(code_to_category),
        "controlCodes": list(CONTROL_CODES)
    },
    "categoryUsage": sorted(
        category_usage,
        key=lambda x: x["mappedCount"],
        reverse=True
    ),
    "codePositionReport": code_position_report,
    "controlSummary": control_summary
}

# =========================================================
# SAVE REPORTS JSON
# =========================================================

with open(REPORTS_FILE, "w", encoding="utf-8") as f:
    json.dump(reports, f, indent=2, ensure_ascii=False)

print("🎉 STAGE 3 COMPLETE — REPORTS GENERATED")
print(f"📊 Output → {REPORTS_FILE}")
