import json
from app.core.strategy import (
    classify_role_offline,
    detect_seniority,
    classify_industry_offline,
    extract_skills_offline,
    merge_skills,
    build_ai_classification_prompt,
    parse_ai_classification_json,
    generate_bottleneck_diagnosis,
    format_markdown_report,
)


def test_role_offline_priority_over_graduate():
    assert classify_role_offline("2026 Graduate Data Scientist (Wellington)") == "Data Scientist"
    assert classify_role_offline("2026 Fujitsu Graduate Program") == "Graduate Program"
    assert classify_role_offline("AI Application Engineer (Graduate Junior)") == "Machine Learning Engineer"
    assert classify_role_offline("Junior Backend Developer") == "Software Engineer"
    assert classify_role_offline("Assistant Data Analyst") == "Data Analyst"
    assert classify_role_offline("Cyber Security Analyst") == "Cybersecurity"
    assert classify_role_offline("Chief Vibes Officer") is None


def test_seniority_detection():
    assert detect_seniority("AI Software Researcher Summer Intern") == "Intern / Summer"
    assert detect_seniority("2026 Graduate Data Scientist") == "Graduate"
    assert detect_seniority("Associate Data Engineer") == "Junior / Associate"
    assert detect_seniority("Senior Platform Engineer") == "Senior / Lead"
    assert detect_seniority("Data Analyst") == "Mid / Unspecified"


def test_industry_offline_honest_uncategorised():
    assert classify_industry_offline("ASB Bank Limited", "Data Analyst") == "Finance & Banking"
    assert classify_industry_offline("Auckland Council", "Policy Analyst") == "Government & Public Sector"
    assert classify_industry_offline("Deloitte", "Graduate Consultant") == "Consulting & Professional Services"
    assert classify_industry_offline("Air New Zealand", "Data Scientist") == "Transport & Aviation"
    assert classify_industry_offline("Mystery Co Pty Ltd", "Operations Coordinator") == "Other / Uncategorised"


def test_skill_extraction_edge_cases():
    jd = (
        "Looking for Python, SQL, PowerBI, k8s, PostgreSQL, scikit-learn, C#, C++, .NET, "
        "and R programming experience. You will go far and rest well."
    )
    skills = extract_skills_offline(jd)
    for expected in ("Python", "SQL", "Power BI", "Kubernetes", "PostgreSQL", "Scikit-learn", "C#", "C++", ".NET", "R"):
        assert expected in skills, f"Missing {expected} in {skills}"
    # Ensure lowercase normal English words "go" and "rest" do NOT false-match Go / REST APIs
    assert "Go" not in skills
    assert "REST APIs" not in skills

    # Role title fallback when JD is empty
    role_skills = extract_skills_offline("", "Computer Vision Analyst")
    assert "Computer Vision" in role_skills


def test_merge_skills_preserves_custom_ai_skills():
    merged = merge_skills(["Python", "SQL"], ["python", "NZ Privacy Act", "Geospatial Analysis"])
    assert merged == ["Geospatial Analysis", "NZ Privacy Act", "Python", "SQL"]


def test_ai_prompt_and_json_roundtrip_with_custom_skills():
    apps = [
        {"id": 1, "company_name": "Mystery Co", "role_name": "Chief Vibes Officer", "job_description": "Need NZ Privacy Act and Databricks."},
        {"id": 2, "company_name": "BNZ", "role_name": "Data Analyst", "job_description": ""},
    ]
    prompt, counts = build_ai_classification_prompt(
        apps, role_mappings={}, industry_mappings={},
        summary_metrics={"total_apps": 2, "response_rate": 50.0, "interview_rate": 0.0, "offer_rate": 0.0, "stale_applied_30d": 0, "by_role_strategy": []},
    )
    assert counts["unmapped_roles"] == 1
    assert counts["uncategorised_companies"] == 1
    assert counts["jd_excerpts"] == 1
    assert "INCLUDING niche or domain-specific skills" in prompt

    reply = """Sure! Here is your analysis:
```json
{
  "roles": {
    "Chief Vibes Officer": "other",
    "Fake Role": "Totally Invented Category"
  },
  "industries": {
    "Mystery Co": "Retail & FMCG"
  },
  "skills": {
    "1": ["Databricks", "NZ Privacy Act", "nz privacy act"]
  }
}
```
Next week, focus on data roles!"""
    parsed = parse_ai_classification_json(reply)
    assert parsed["roles"] == {"Chief Vibes Officer": "Other"}
    assert parsed["industries"] == {"Mystery Co": "Retail & FMCG"}
    assert parsed["skills"] == {1: ["Databricks", "NZ Privacy Act"]}
    assert any("Totally Invented Category" in w for w in parsed["warnings"])


def test_bottleneck_diagnosis_and_markdown_export():
    metrics = {
        "total_apps": 20,
        "response_count": 1,
        "response_rate": 5.0,
        "interviews_secured": 0,
        "interview_rate": 0.0,
        "offers_count": 0,
        "offer_rate": 0.0,
        "interview_success_rate": 0.0,
        "stale_applied_30d": 12,
        "weekly_pace": 5.0,
        "funnel_reached": {"Applied": 20, "Screened In": 1, "OA": 1, "HR Call": 0, "Interviewed": 0, "Offer": 0},
        "by_role_strategy": [
            {"group": "Data Scientist", "applied": 10, "share_pct": 50.0, "responses": 1, "response_rate": 10.0, "interviews": 0, "interview_rate": 0.0, "offers": 0, "fit": "Average"},
            {"group": "Software Engineer", "applied": 10, "share_pct": 50.0, "responses": 0, "response_rate": 0.0, "interviews": 0, "interview_rate": 0.0, "offers": 0, "fit": "Low ROI"},
        ],
        "by_seniority_strategy": [],
        "by_industry_strategy": [],
        "by_cv_template_strategy": [],
        "skill_gaps": [{"skill": "AWS", "demand": 3, "callbacks": 0, "callback_rate": 0.0, "signal": "Potential Gap"}],
        "jd_coverage": {"with_jd": 3, "total": 20, "pct": 15.0},
        "pipeline_details": [],
    }
    diag = generate_bottleneck_diagnosis(metrics)
    titles = [d["title"] for d in diag]
    assert any("CV & Targeting Screen" in t for t in titles)
    assert any("Stale Pipeline" in t for t in titles)
    assert any("Role Track Gap" in t for t in titles)
    assert any("Low Job Description Coverage" in t for t in titles)

    metrics["diagnosis"] = diag
    md = format_markdown_report(metrics, "All Time")
    assert "# JALM Strategic Job Search Report (All Time)" in md
    assert "AWS" in md
    assert "Data Scientist" in md


def test_build_jd_skills_prompt_skips_already_extracted_and_batches():
    from app.core.strategy import build_jd_skills_prompt
    apps = [
        {"id": 1, "company_name": "DoneCo", "role_name": "SWE", "job_description": "Python", "extracted_skills": '["Python"]'},
        {"id": 2, "company_name": "NoJD", "role_name": "SWE", "job_description": "", "extracted_skills": None},
    ] + [
        {"id": i, "company_name": f"Co{i}", "role_name": "Data Eng", "job_description": "SQL " * 600, "extracted_skills": None}
        for i in range(10, 35)
    ]

    prompt, counts = build_jd_skills_prompt(apps, batch_size=20, max_chars=1500, include_already_extracted=False)
    assert counts == {"batch_count": 20, "total_remaining": 25, "total_with_jd": 26}
    assert '[app_id: "1"]' not in prompt
    assert '[app_id: "10"]' in prompt
    assert '[app_id: "29"]' in prompt
    assert '[app_id: "30"]' not in prompt
    assert "INCLUDING niche/custom skills NOT in any standard list" in prompt

    # Re-extract mode includes id=1 too
    prompt_all, counts_all = build_jd_skills_prompt(apps, batch_size=50, include_already_extracted=True)
    assert counts_all["batch_count"] == 26
    assert '[app_id: "1"]' in prompt_all
