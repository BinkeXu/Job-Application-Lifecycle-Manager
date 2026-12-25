import json
import re
from .constants import (
    CATEGORIES,
    INDUSTRIES,
    ROLE_KEYWORD_RULES,
    SENIORITY_RULES,
    INDUSTRY_KEYWORD_RULES,
    SKILL_PATTERNS,
    CASE_SENSITIVE_SKILLS,
)

# Precompile all regexes once at import time for sub-millisecond classification.
_ROLE_COMPILED = [(re.compile(pat, re.IGNORECASE), cat) for pat, cat in ROLE_KEYWORD_RULES]
_SENIORITY_COMPILED = [(re.compile(pat, re.IGNORECASE), lvl) for pat, lvl in SENIORITY_RULES]
_INDUSTRY_COMPILED = [(re.compile(pat, re.IGNORECASE), ind) for pat, ind in INDUSTRY_KEYWORD_RULES]
_SKILL_COMPILED = [
    (
        name,
        re.compile(pat, 0 if name in CASE_SENSITIVE_SKILLS else re.IGNORECASE),
    )
    for name, pat in SKILL_PATTERNS.items()
]
_CATEGORIES_BY_LOWER = {c.lower(): c for c in CATEGORIES}
_INDUSTRIES_BY_LOWER = {i.lower(): i for i in INDUSTRIES}
_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def classify_role_offline(role_name: str):
    """Maps a role title to a standard CATEGORIES entry via fast keyword rules, or None."""
    if not role_name or not str(role_name).strip():
        return None
    text = str(role_name).strip()
    for regex, category in _ROLE_COMPILED:
        if regex.search(text):
            return category
    return None


def detect_seniority(role_name: str) -> str:
    """Detects seniority level from a role title."""
    if not role_name or not str(role_name).strip():
        return "Mid / Unspecified"
    text = str(role_name).strip()
    for regex, level in _SENIORITY_COMPILED:
        if regex.search(text):
            return level
    return "Mid / Unspecified"


def classify_industry_offline(company_name: str, role_name: str = "", jd_text: str = "") -> str:
    """
    Infers company industry strictly from company_name so tech terms inside JDs/roles
    (e.g. 'Databricks', 'Python', 'Cloud', 'Data') never misclassify non-tech employers as Tech.
    Returns 'Other / Uncategorised' honestly when unknown.
    """
    comp = (company_name or "").strip()
    if not comp:
        return "Other / Uncategorised"
    for regex, industry in _INDUSTRY_COMPILED:
        if regex.search(comp):
            return industry
    return "Other / Uncategorised"


def extract_skills_offline(jd_text: str, role_name: str = "") -> list:
    """Extracts sorted canonical skills from JD text (falling back to role_name if JD is empty)."""
    source = (jd_text or "").strip() or (role_name or "").strip()
    if not source:
        return []
    found = [name for name, regex in _SKILL_COMPILED if regex.search(source)]
    return sorted(found)


def merge_skills(offline_skills: list, stored_skills: list) -> list:
    """Case-insensitive deduplicated merge preserving custom AI-extracted skills not in SKILL_PATTERNS."""
    merged = {}
    for skill in (offline_skills or []):
        s = str(skill).strip()
        if s:
            merged.setdefault(s.lower(), s)
    for skill in (stored_skills or []):
        s = str(skill).strip()
        if s:
            merged.setdefault(s.lower(), s)
    return sorted(merged.values(), key=lambda x: x.lower())


def parse_stored_skills(raw_value) -> list:
    """Parses JSON-encoded extracted_skills column safely."""
    if not raw_value:
        return []
    if isinstance(raw_value, list):
        return [str(s).strip() for s in raw_value if str(s).strip()]
    try:
        parsed = json.loads(raw_value)
        if isinstance(parsed, list):
            return [str(s).strip() for s in parsed if str(s).strip()]
    except Exception:
        pass
    return []


def normalize_category(raw: str):
    """Validates a category string against CATEGORIES (case-insensitive)."""
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip().strip('"').strip("'").strip(".")
    if cleaned.lower() in _CATEGORIES_BY_LOWER:
        return _CATEGORIES_BY_LOWER[cleaned.lower()]
    return None


def _extract_json_object(raw_text: str):
    """Extracts JSON object from raw text, markdown code fences, or mixed prose."""
    if not raw_text or not raw_text.strip():
        return None
    text = raw_text.strip()

    # 1. Try fenced code blocks first (```json ... ```)
    for match in _FENCE_RE.finditer(text):
        candidate = match.group(1).strip()
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except Exception:
            continue

    # 2. Try raw text directly
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass

    # 3. Walk to the first balanced { ... } object
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        escape = False
        for i in range(start, len(text)):
            ch = text[i]
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if in_str:
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except Exception:
                        break
        start = text.find("{", start + 1)

    return None


def parse_ai_classification_json(raw_text: str) -> dict:
    """
    Parses external AI classification output into validated roles, industries, and skills.
    - roles: strictly validated against CATEGORIES.
    - industries: normalised against INDUSTRIES when matched, otherwise trimmed non-empty text.
    - skills: keyed by int app_id; accepts ALL trimmed non-empty strings including custom/unknown skills.
    """
    result = {"roles": {}, "industries": {}, "skills": {}, "warnings": []}
    obj = _extract_json_object(raw_text)
    if obj is None:
        result["warnings"].append("Could not find a valid JSON object in the pasted text.")
        return result

    raw_roles = obj.get("roles", {})
    if isinstance(raw_roles, dict):
        for role_name, cat in raw_roles.items():
            key = str(role_name).strip()
            norm = normalize_category(str(cat)) if cat is not None else None
            if not key:
                continue
            if norm:
                result["roles"][key] = norm
            else:
                result["warnings"].append(f"Ignored invalid role category '{cat}' for '{key}'.")
    elif raw_roles:
        result["warnings"].append("Expected 'roles' to be a JSON object.")

    raw_industries = obj.get("industries", {})
    if isinstance(raw_industries, dict):
        for company, ind in raw_industries.items():
            key = str(company).strip()
            val = str(ind).strip() if ind is not None else ""
            if key and val:
                result["industries"][key] = _INDUSTRIES_BY_LOWER.get(val.lower(), val)
    elif raw_industries:
        result["warnings"].append("Expected 'industries' to be a JSON object.")

    raw_skills = obj.get("skills", {})
    if isinstance(raw_skills, dict):
        for app_id_raw, skills_list in raw_skills.items():
            try:
                app_id = int(str(app_id_raw).strip())
            except ValueError:
                result["warnings"].append(f"Ignored invalid application ID '{app_id_raw}' in skills.")
                continue
            if not isinstance(skills_list, list):
                result["warnings"].append(f"Ignored non-list skills entry for app ID {app_id}.")
                continue
            seen = set()
            cleaned = []
            for sk in skills_list:
                s = str(sk).strip()
                if s and s.lower() not in seen:
                    seen.add(s.lower())
                    cleaned.append(s)
            if cleaned:
                result["skills"][app_id] = cleaned
    elif raw_skills:
        result["warnings"].append("Expected 'skills' to be a JSON object.")

    return result


def build_ai_classification_prompt(apps: list, role_mappings: dict, industry_mappings: dict, summary_metrics: dict = None):
    """
    Builds a compact copy-paste prompt for an external AI tool (ChatGPT / Claude / Gemini / Antigravity)
    asking it to classify unmapped roles, uncategorised companies, and extract ALL key skills
    (including skills not in our built-in list) in a strict JSON block.
    Returns (prompt_text, counts_dict).
    """
    unmapped_roles = []
    seen_roles = set()
    uncategorised_companies = []
    seen_companies = set()
    jd_items = []

    for app in apps:
        role = (app.get("role_name") or "").strip()
        company = (app.get("company_name") or "").strip()
        jd = (app.get("job_description") or "").strip()
        app_id = app.get("id")

        if role and role not in role_mappings and role not in seen_roles:
            if classify_role_offline(role) is None:
                seen_roles.add(role)
                unmapped_roles.append(role)

        if company and company not in industry_mappings and company not in seen_companies:
            if classify_industry_offline(company, role, jd) == "Other / Uncategorised":
                seen_companies.add(company)
                uncategorised_companies.append(company)

        if jd and app_id is not None and len(jd_items) < 25:
            excerpt = re.sub(r"\s+", " ", jd)[:700]
            jd_items.append((app_id, company, role, excerpt))

    lines = [
        "You are an expert career coach and technical recruiter analysing my job applications.",
        "",
        "Please perform these tasks and return ONE valid JSON code block FIRST:",
        "1. **roles**: Map every listed role title to EXACTLY ONE category from ALLOWED_CATEGORIES.",
        "2. **industries**: Map every listed company name to the best industry from ALLOWED_INDUSTRIES (use your world knowledge of the company).",
        "3. **skills**: For each listed job description excerpt (keyed by app_id string), extract ALL key technical, analytical, cloud, tool, and domain skills required — INCLUDING niche or domain-specific skills NOT in any standard list (e.g. 'Geospatial Analysis', 'NZ Privacy Act', 'Databricks', 'Stakeholder Management'). Keep skill names short and canonical (max 8–12 per role).",
        "",
        f"ALLOWED_CATEGORIES = {json.dumps(CATEGORIES)}",
        f"ALLOWED_INDUSTRIES = {json.dumps(INDUSTRIES)}",
        "",
        "Return JSON in this exact structure (omit empty sections only if nothing was listed):",
        "```json",
        "{",
        '  "roles": { "<role title>": "<category>" },',
        '  "industries": { "<company name>": "<industry>" },',
        '  "skills": { "<app_id>": ["Skill 1", "Skill 2"] }',
        "}",
        "```",
    ]

    if unmapped_roles:
        lines.append("")
        lines.append(f"### Unclassified Roles ({len(unmapped_roles)})")
        for r in unmapped_roles[:80]:
            lines.append(f"- {r}")

    if uncategorised_companies:
        lines.append("")
        lines.append(f"### Uncategorised Companies ({len(uncategorised_companies)})")
        for c in uncategorised_companies[:100]:
            lines.append(f"- {c}")

    if jd_items:
        lines.append("")
        lines.append(f"### Job Description Excerpts for Skill Extraction ({len(jd_items)})")
        for app_id, company, role, excerpt in jd_items:
            lines.append(f'- [app_id: "{app_id}"] {company} — {role}: {excerpt}')

    if summary_metrics:
        lines.extend([
            "",
            "### Current Application Funnel Summary (for coaching below the JSON block)",
            f"- Total Applications: {summary_metrics.get('total_apps', 0)}",
            f"- Response Rate (OA/HR/Interview/Offer): {summary_metrics.get('response_rate', 0.0):.1f}%",
            f"- Interview Rate: {summary_metrics.get('interview_rate', 0.0):.1f}%",
            f"- Offer Rate: {summary_metrics.get('offer_rate', 0.0):.1f}%",
            f"- Stale 'Applied' (>30d): {summary_metrics.get('stale_applied_30d', 0)}",
        ])
        role_rows = summary_metrics.get("by_role_strategy", [])[:8]
        if role_rows:
            lines.append("- Top Role Tracks:")
            for r in role_rows:
                lines.append(
                    f"  - {r['group']}: {r['applied']} apps, {r['response_rate']:.1f}% resp, "
                    f"{r['interview_rate']:.1f}% int, {r['offers']} offers"
                )
        lines.append("")
        lines.append(
            "After the JSON block, give me 3–5 concrete, actionable strategy recommendations "
            "highlighting my strongest tracks, likely industry/skill gaps, and what to prioritise next week."
        )

    counts = {
        "unmapped_roles": len(unmapped_roles),
        "uncategorised_companies": len(uncategorised_companies),
        "jd_excerpts": len(jd_items),
    }
    return "\n".join(lines), counts


def build_jd_skills_prompt(apps: list, batch_size: int = 20, max_chars: int = 1500, include_already_extracted: bool = False):
    """
    Builds a dedicated batch prompt to extract ALL technical, analytical, tool, and domain skills
    from saved job descriptions (default: unextracted JDs only, 20 per batch, ~1500 chars each).
    Returns (prompt_text, {"batch_count", "total_remaining", "total_with_jd"}).
    """
    with_jd = [a for a in apps if (a.get("job_description") or "").strip() and a.get("id") is not None]
    if include_already_extracted:
        candidates = with_jd
    else:
        candidates = [a for a in with_jd if not parse_stored_skills(a.get("extracted_skills"))]

    batch = candidates[:max(1, batch_size)]
    counts = {
        "batch_count": len(batch),
        "total_remaining": len(candidates),
        "total_with_jd": len(with_jd),
    }

    if not batch:
        return "", counts

    lines = [
        "You are an expert technical recruiter extracting structured job skills from job descriptions.",
        "",
        "For EACH job description below (keyed by app_id string), extract ALL key technical, analytical, cloud, tool, software, and domain-specific skills required or strongly preferred — INCLUDING niche/custom skills NOT in any standard list (e.g. 'Geospatial Analysis', 'NZ Privacy Act', 'Databricks', 'SAP', 'Stakeholder Management').",
        "Keep skill names concise and canonical (e.g. 'PostgreSQL' not 'postgres', 'Power BI' not 'powerbi', max 12–15 skills per role).",
        "",
        "Return ONLY ONE valid JSON code block in this exact structure (compatible with JALM Import AI JSON):",
        "```json",
        "{",
        '  "skills": {',
        '    "<app_id>": ["Skill 1", "Skill 2", "Skill 3"]',
        "  }",
        "}",
        "```",
        "",
        f"### Job Descriptions (Batch of {len(batch)} / {len(candidates)} remaining)",
    ]

    for app in batch:
        app_id = app.get("id")
        company = (app.get("company_name") or "").strip()
        role = (app.get("role_name") or "").strip()
        jd = re.sub(r"\s+", " ", (app.get("job_description") or "").strip())[:max_chars]
        lines.append(f'- [app_id: "{app_id}"] {company} — {role}: {jd}')

    return "\n".join(lines), counts


def generate_bottleneck_diagnosis(metrics: dict) -> list:
    """Produces plain-English strategic bottleneck insights from aggregated analytics."""
    insights = []
    total = metrics.get("total_apps", 0)
    if total == 0:
        return [{
            "level": "info",
            "title": "No applications in this timeframe",
            "detail": "Try broadening your date filter or adding applications to unlock strategy diagnostics.",
        }]

    funnel = metrics.get("funnel_reached", {})
    screened_in = funnel.get("Screened In", 0)
    interviewed = funnel.get("Interviewed", 0)
    offers = funnel.get("Offer", 0)
    response_rate = metrics.get("response_rate", 0.0)
    interview_rate = metrics.get("interview_rate", 0.0)
    stale_30d = metrics.get("stale_applied_30d", 0)

    # 1. Primary funnel bottleneck
    if total >= 10:
        if response_rate < 10.0:
            insights.append({
                "level": "warning",
                "title": "Primary Bottleneck: CV & Targeting Screen",
                "detail": (
                    f"Only {response_rate:.1f}% ({screened_in}/{total}) received an OA, HR call, or interview. "
                    "Focus on tailoring your CV keywords to each JD, narrowing onto your highest-converting role tracks, "
                    "and checking if your seniority target matches your experience."
                ),
            })
        elif screened_in >= 5 and (interviewed / screened_in * 100) < 40.0:
            insights.append({
                "level": "warning",
                "title": "Primary Bottleneck: Early Screening (OA / HR Call)",
                "detail": (
                    f"Your CV gets attention ({response_rate:.1f}% response rate), but only "
                    f"{(interviewed / screened_in * 100):.1f}% ({interviewed}/{screened_in}) progressed to interviews. "
                    "Practise timed coding/SQL assessments and tighten your 2-minute HR intro pitch."
                ),
            })
        elif interviewed >= 5 and (offers / interviewed * 100) < 15.0:
            insights.append({
                "level": "warning",
                "title": "Primary Bottleneck: Interview-to-Offer Conversion",
                "detail": (
                    f"Strong top-of-funnel! {interviewed} applications reached interviews ({interview_rate:.1f}%), "
                    f"with {offers} offer(s). Review interview notes to spot recurring technical or behavioural gaps."
                ),
            })
        else:
            insights.append({
                "level": "good",
                "title": "Healthy Funnel Conversion",
                "detail": (
                    f"Response rate is {response_rate:.1f}% and interview rate is {interview_rate:.1f}% "
                    f"across {total} applications. Double down on the role tracks showing Strong fit."
                ),
            })

    # 2. Strongest vs weakest role track (requires sample >= 5)
    qualified_roles = [r for r in metrics.get("by_role_strategy", []) if r.get("applied", 0) >= 5]
    if len(qualified_roles) >= 2:
        best = max(qualified_roles, key=lambda r: (r["interview_rate"], r["response_rate"], r["applied"]))
        worst = min(qualified_roles, key=lambda r: (r["interview_rate"], r["response_rate"], -r["applied"]))
        if best["group"] != worst["group"] and best["response_rate"] > worst["response_rate"]:
            insights.append({
                "level": "info",
                "title": f"Role Track Gap: {best['group']} vs {worst['group']}",
                "detail": (
                    f"'{best['group']}' converts best ({best['response_rate']:.1f}% resp, {best['interview_rate']:.1f}% int "
                    f"over {best['applied']} apps), while '{worst['group']}' lags at "
                    f"{worst['response_rate']:.1f}% resp over {worst['applied']} apps."
                ),
            })

    # 3. Stale pipeline warning
    if stale_30d > 0:
        insights.append({
            "level": "warning",
            "title": f"Stale Pipeline: {stale_30d} Applications Stuck in 'Applied' (>30 days)",
            "detail": (
                "Applications with no response after 30 days are likely ghosted. "
                "Use the cleanup button below to mark them as 'Ghosted' so your active pipeline stays honest."
            ),
        })

    # 4. JD coverage hint for skill-gap analysis
    jd_cov = metrics.get("jd_coverage", {})
    with_jd = jd_cov.get("with_jd", 0)
    if total >= 5 and with_jd < 5:
        insights.append({
            "level": "info",
            "title": f"Low Job Description Coverage ({with_jd}/{total} apps)",
            "detail": (
                "Skill-gap analysis becomes much more accurate once you save JDs on more applications. "
                "Paste JDs when adding apps or click 'Import JDs from Disk' in the Skills tab."
            ),
        })

    return insights


def format_markdown_report(metrics: dict, date_range_text: str) -> str:
    """Renders the 4-tab strategic analytics dictionary into a clean Markdown report."""
    total = metrics.get("total_apps", 0)
    funnel = metrics.get("funnel_reached", {})
    lines = [
        f"# JALM Strategic Job Search Report ({date_range_text})",
        "",
        "## 1. Executive Overview",
        f"- **Total Applications:** {total}",
        f"- **Response Rate (OA / HR / Interview / Offer):** {metrics.get('response_rate', 0.0):.1f}% ({metrics.get('response_count', 0)}/{total})",
        f"- **Interview Rate (ever reached):** {metrics.get('interview_rate', 0.0):.1f}% ({metrics.get('interviews_secured', 0)}/{total})",
        f"- **Offer Rate:** {metrics.get('offer_rate', 0.0):.1f}% ({metrics.get('offers_count', 0)}/{total})",
        f"- **Interview → Offer Rate:** {metrics.get('interview_success_rate', 0.0):.1f}%",
        f"- **Application Pace:** {metrics.get('weekly_pace', 0.0):.1f} apps/week",
        f"- **Stale 'Applied' (>30d):** {metrics.get('stale_applied_30d', 0)}",
        "",
        "### Stage-by-Stage Funnel (Cumulative Highest Stage Reached)",
        "| Stage | Reached | % of Total |",
        "| :--- | ---: | ---: |",
    ]
    for stage in ("Applied", "Screened In", "OA", "HR Call", "Interviewed", "Offer"):
        cnt = funnel.get(stage, 0)
        pct = (cnt / total * 100) if total > 0 else 0.0
        lines.append(f"| {stage} | {cnt} | {pct:.1f}% |")

    diagnosis = metrics.get("diagnosis", [])
    if diagnosis:
        lines.extend(["", "### Automated Diagnosis"])
        for item in diagnosis:
            lines.append(f"- **{item['title']}:** {item['detail']}")

    def _add_strategy_table(heading: str, rows: list):
        if not rows:
            return
        lines.extend([
            "",
            f"## {heading}",
            "| Group | Applied | Share % | Responses | Resp % | Interviews | Int % | Offers | Fit |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
        ])
        for r in rows[:25]:
            lines.append(
                f"| {r['group']} | {r['applied']} | {r['share_pct']:.1f}% | "
                f"{r['responses']} | {r['response_rate']:.1f}% | {r['interviews']} | "
                f"{r['interview_rate']:.1f}% | {r['offers']} | {r['fit']} |"
            )

    _add_strategy_table("2. Strategy Matrix — By Role Category", metrics.get("by_role_strategy", []))
    _add_strategy_table("3. Strategy Matrix — By Seniority Level", metrics.get("by_seniority_strategy", []))
    _add_strategy_table("4. Strategy Matrix — By Industry", metrics.get("by_industry_strategy", []))
    _add_strategy_table("5. Strategy Matrix — By CV Template", metrics.get("by_cv_template_strategy", []))

    skill_gaps = metrics.get("skill_gaps", [])
    lines.extend(["", "## 6. Skills & Weaknesses"])
    jd_cov = metrics.get("jd_coverage", {})
    lines.append(f"- JD Coverage: **{jd_cov.get('with_jd', 0)}/{jd_cov.get('total', total)}** applications ({jd_cov.get('pct', 0.0):.1f}%)")
    if skill_gaps:
        lines.extend([
            "",
            "| Skill | Demand (Apps) | Callbacks | Callback % | Signal |",
            "| :--- | ---: | ---: | ---: | :--- |",
        ])
        for s in skill_gaps[:30]:
            lines.append(
                f"| {s['skill']} | {s['demand']} | {s['callbacks']} | {s['callback_rate']:.1f}% | {s['signal']} |"
            )

    pipeline = metrics.get("pipeline_details", [])
    if pipeline:
        lines.extend([
            "",
            "## 7. Progressed Pipeline",
            "| Highest Stage | Company | Role | Date | Status | Notes |",
            "| :--- | :--- | :--- | :--- | :--- | ---: |",
        ])
        for p in pipeline[:50]:
            lines.append(
                f"| {p['stage']} | {p['company']} | {p['role']} | {p['date']} | {p['status']} | {p['notes_count']} |"
            )

    return "\n".join(lines) + "\n"
