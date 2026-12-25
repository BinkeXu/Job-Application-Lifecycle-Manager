import os
import json
import pytest
from app.core.database import (
    add_application,
    get_applications,
    add_interview,
    get_interviews,
    delete_application,
    get_mapped_role,
    get_db_connection,
    init_db,
    update_application_status,
    get_dashboard_stats,
    mark_stale_applied_as_ghosted,
    save_ai_classifications,
    export_applications_csv,
    get_detailed_analytics,
    get_interviews_secured_count,
    get_analytics_data,
    get_daily_status_counts,
    application_exists,
    count_applications_with_name,
    remove_duplicates,
    get_application_by_id,
    update_application_job_description,
    backfill_disk_jds,
)


def test_add_and_get_application():
    app_id = add_application("Google", "Software Engineer", "/mock/path", cv_template="Tech CV")
    assert app_id > 0
    apps = get_applications()
    assert len(apps) == 1
    assert apps[0]["company_name"] == "Google"
    assert apps[0]["cv_template"] == "Tech CV"
    assert apps[0]["highest_stage"] == "Applied"

    # include_jd=False omits heavy JD blobs
    slim = get_applications(include_jd=False)
    assert "job_description" not in slim[0]


def test_add_interview_creates_sequence():
    app_id = add_application("Apple", "Dev", "/mock/path/2")
    seq1 = add_interview(app_id, "First round with HR")
    seq2 = add_interview(app_id, "Technical round")

    assert seq1 == 1
    assert seq2 == 2
    interviews = get_interviews(app_id)
    assert len(interviews) == 2
    assert interviews[0]["notes"] == "First round with HR"


def test_delete_application_cascades_interviews():
    app_id = add_application("Meta", "Engineer", "/mock/path/3")
    add_interview(app_id, "Note")
    delete_application(app_id)
    assert len(get_applications()) == 0
    assert len(get_interviews(app_id)) == 0


def test_get_mapped_role_fallback_not_cached(mocker):
    mocker.patch("app.core.llm_service.classify_job_title", side_effect=Exception("Failed API"))
    category = get_mapped_role("chief vibes officer")
    assert category == "Chief Vibes Officer"

    # Must NOT poison role_mappings cache with the fallback string
    conn = get_db_connection()
    row = conn.execute("SELECT mapped_category FROM role_mappings WHERE original_role = ?", ("chief vibes officer",)).fetchone()
    conn.close()
    assert row is None


def test_init_db_cleans_poisoned_role_mappings():
    conn = get_db_connection()
    conn.execute("INSERT INTO role_mappings VALUES ('2026 Fake Role', '2026 Fake Role')")
    conn.execute("INSERT INTO role_mappings VALUES ('Weird Title', 'Data Scientist')")
    conn.commit()
    conn.close()

    init_db()

    conn = get_db_connection()
    rows = conn.execute("SELECT original_role, mapped_category FROM role_mappings").fetchall()
    conn.close()
    assert [(r[0], r[1]) for r in rows] == [("Weird Title", "Data Scientist")]


def test_highest_stage_retained_when_rejected_or_ghosted():
    app1 = add_application("Xero", "Data Scientist", "/x/1")
    update_application_status(app1, "Interviewed")
    update_application_status(app1, "Rejected")

    app2 = add_application("Atlassian", "Backend Engineer", "/a/1")
    update_application_status(app2, "HR Call")
    add_interview(app2, "HR chat note")
    update_application_status(app2, "Ghosted")

    rec1 = get_application_by_id(app1)
    assert rec1["status"] == "Rejected"
    assert rec1["highest_stage"] == "Interviewed"
    assert get_interviews_secured_count() == 2

    det = get_detailed_analytics(skip_llm=True)
    assert det["interviews_secured"] == 2
    assert det["response_count"] == 2
    assert det["funnel_reached"]["Interviewed"] == 2


def test_analytics_and_status_functions():
    app1 = add_application("Netflix", "Engineer", "/n/1")
    app2 = add_application("Hulu", "Designer", "/h/1")
    add_application("Hulu", "Designer", "/h/1")  # duplicate folder path

    add_interview(app2, "Initial HR screening")
    assert application_exists("Netflix", "Engineer")
    assert count_applications_with_name("Hulu", "Designer") == 2
    assert remove_duplicates() == 1

    update_application_status(app1, "Offer")
    update_application_status(app2, "Interviewed")

    status_counts, latest = get_analytics_data()
    assert status_counts.get("Offer") == 1
    assert status_counts.get("Interviewed") == 1
    assert len(latest) >= 1

    daily = get_daily_status_counts(None, None)
    assert len(daily) > 0

    detailed = get_detailed_analytics(None, None, skip_llm=True)
    assert detailed["total_apps"] == 2
    assert detailed["offers_count"] == 1
    assert detailed["interviewed_count"] == 1
    assert detailed["offer_rate"] == 50.0
    assert detailed["interview_rate"] == 100.0
    assert detailed["interview_success_rate"] == 50.0
    assert detailed["offer_roles_list"] == [("Netflix", "Engineer")]
    assert len(detailed["by_role_strategy"]) == 2
    assert len(detailed["skills_by_role"]) == 2
    assert "diagnosis" in detailed


def test_dashboard_stats_stale_cleanup_and_csv_export(tmp_path):
    old_id = add_application("OldCo", "Analyst", "/o/1", created_at="2020-01-01 10:00:00")
    add_application("NewCo", "Data Analyst", "/n/2", created_at="2099-01-01 10:00:00")
    off_id = add_application("OfferCo", "Data Scientist", "/off/1", created_at="2099-01-02 10:00:00")
    update_application_status(off_id, "Offer")

    stats = get_dashboard_stats()
    assert stats["total"] == 3
    assert stats["offers"] == 1
    assert stats["stale_applied_30d"] == 1
    assert stats["ghosted_30d"] == 1

    updated = mark_stale_applied_as_ghosted(days=30)
    assert updated == 1
    assert get_application_by_id(old_id)["status"] == "Ghosted"

    csv_path = tmp_path / "export.csv"
    out = export_applications_csv(str(csv_path))
    assert out == str(csv_path)
    text = csv_path.read_text(encoding="utf-8")
    assert "OfferCo" in text and "Highest Stage" in text


def test_save_ai_classifications_and_backfill_jds(tmp_path):
    folder = tmp_path / "MysteryApp"
    folder.mkdir()
    (folder / "job_description.txt").write_text("Experience in Python, Databricks and NZ Privacy Act.", encoding="utf-8")

    app_id = add_application("MysteryCo", "Chief Vibes Officer", str(folder))
    assert backfill_disk_jds() == 1
    assert "Databricks" in get_application_by_id(app_id)["job_description"]

    counts = save_ai_classifications({
        "roles": {"Chief Vibes Officer": "Data Scientist"},
        "industries": {"MysteryCo": "Agriculture & Environment"},
        "skills": {app_id: ["NZ Privacy Act", "Databricks"]},
    })
    assert counts == {"roles_saved": 1, "industries_saved": 1, "skills_saved": 1}

    det = get_detailed_analytics(skip_llm=True)
    assert det["by_role_strategy"][0]["group"] == "Data Scientist"
    assert det["by_industry_strategy"][0]["group"] == "Agriculture & Environment"
    skill_names = {s["skill"] for s in det["skill_gaps"]}
    assert "NZ Privacy Act" in skill_names
    assert "Databricks" in skill_names
    assert "Python" in skill_names


def test_update_application_job_description():
    app_id = add_application("Stripe", "Backend Engineer", "/stripe/1", job_description="Initial JD")
    assert get_application_by_id(app_id)["job_description"] == "Initial JD"
    update_application_job_description(app_id, "Updated JD")
    assert get_application_by_id(app_id)["job_description"] == "Updated JD"


def test_skip_llm_and_dict_returns():
    role = get_mapped_role("senior rust ninja", skip_llm=True)
    assert role == "Senior Rust Ninja"

    app_id = add_application("Tesla", "Autopilot Engineer", "/t/1")
    apps = get_applications()
    assert isinstance(apps[0], dict)
    assert apps[0].get("company_name") == "Tesla"

    app = get_application_by_id(app_id)
    assert app.get("non_existent_key", "default") == "default"

    add_interview(app_id, "Test note")
    interviews = get_interviews(app_id)
    assert isinstance(interviews[0], dict)


def test_database_search_case_insensitivity_and_filters():
    add_application("Toyota Motor", "Data Analyst", "/mock/toyota")
    add_application("Honda", "Senior Data Analyst", "/mock/honda")
    add_application("Toyota Finance", "Financial Analyst", "/mock/toyota_fin")

    assert len(get_applications(search_query="toyota")) == 2
    assert len(get_applications(search_query="TOYOTA")) == 2
    assert len(get_applications(company="HONDA")) == 1
    assert len(get_applications(role="data analyst")) == 2
    combined = get_applications(company="toyota", role="data analyst")
    assert len(combined) == 1
    assert combined[0]["company_name"] == "Toyota Motor"


def test_detailed_analytics_zero_division():
    res = get_detailed_analytics()
    assert res["total_apps"] == 0
    assert res["interviews_secured"] == 0
    assert res["offers_count"] == 0
    assert res["offer_rate"] == 0.0
    assert res["interview_rate"] == 0.0
    assert res["interview_success_rate"] == 0.0
    assert res["response_rate"] == 0.0
    assert res["offer_roles_list"] == []
    assert get_interviews_secured_count() == 0


def test_industry_and_skill_editor_helpers():
    from app.core.database import (
        get_all_distinct_companies,
        get_all_company_industries,
        update_company_industry,
        clear_all_company_industries,
        update_application_skills,
        rename_or_delete_skill_globally,
    )
    a1 = add_application("Alpha", "Data Analyst", "/al/1", job_description="SQL and Postgres")
    a2 = add_application("Beta", "Data Engineer", "/be/1", job_description="Postgres and Spark")

    assert get_all_distinct_companies() == ["Alpha", "Beta"]
    update_company_industry("Alpha", "Retail & FMCG")
    assert get_all_company_industries() == {"Alpha": "Retail & FMCG"}
    # Blank deletes override
    update_company_industry("Alpha", "  ")
    assert get_all_company_industries() == {}

    update_company_industry("Beta", "Energy")
    clear_all_company_industries()
    assert get_all_company_industries() == {}

    # Per-app skills save + deduplication
    saved = update_application_skills(a1, ["SQL", "Postgres", "postgres", "NZ Privacy Act"])
    assert saved == ["SQL", "Postgres", "NZ Privacy Act"]
    update_application_skills(a2, ["Postgres", "Spark"])

    # Global rename (case-insensitive, deduplicates)
    assert rename_or_delete_skill_globally("postgres", "PostgreSQL") == 2
    assert json.loads(get_application_by_id(a1)["extracted_skills"]) == ["SQL", "PostgreSQL", "NZ Privacy Act"]
    assert json.loads(get_application_by_id(a2)["extracted_skills"]) == ["PostgreSQL", "Spark"]

    # Global delete
    assert rename_or_delete_skill_globally("SQL", None) == 1
    assert json.loads(get_application_by_id(a1)["extracted_skills"]) == ["PostgreSQL", "NZ Privacy Act"]

    # Clearing last skill sets column to NULL
    update_application_skills(a1, [])
    assert get_application_by_id(a1)["extracted_skills"] is None

    # Single role mapping delete
    from app.core.database import update_role_mapping, delete_role_mapping, get_all_role_mappings
    update_role_mapping("Role One", "Data Scientist")
    update_role_mapping("Role Two", "Data Analyst")
    assert delete_role_mapping("Role One") == 1
    assert [(r[0], r[1]) for r in get_all_role_mappings()] == [("Role Two", "Data Analyst")]
