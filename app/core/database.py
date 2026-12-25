import csv
import os
import sqlite3
from datetime import datetime, timedelta

from .config_mgr import get_active_root, is_ai_enabled
from .constants import CATEGORIES, STAGE_ORDER
from .strategy import (
    classify_role_offline,
    detect_seniority,
    classify_industry_offline,
    extract_skills_offline,
    merge_skills,
    parse_stored_skills,
    generate_bottleneck_diagnosis,
)

DB_NAME = "jalm_apps.db"


def get_db_connection():
    """Establishes a connection to the SQLite database inside the active root."""
    root = get_active_root()
    if not root or not os.path.exists(root):
        conn = sqlite3.connect(DB_NAME)
    else:
        db_path = os.path.join(root, DB_NAME)
        conn = sqlite3.connect(db_path)

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Initializes the database with required tables, indexes, and idempotent migrations."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_name TEXT NOT NULL,
                role_name TEXT NOT NULL,
                folder_path TEXT NOT NULL,
                status TEXT DEFAULT 'Applied',
                highest_stage TEXT DEFAULT 'Applied',
                cv_template TEXT,
                job_description TEXT,
                extracted_skills TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Idempotent column migrations for existing databases
        cursor.execute("PRAGMA table_info(applications)")
        columns = {row[1] for row in cursor.fetchall()}
        if "job_description" not in columns:
            cursor.execute("ALTER TABLE applications ADD COLUMN job_description TEXT")
        if "highest_stage" not in columns:
            cursor.execute("ALTER TABLE applications ADD COLUMN highest_stage TEXT DEFAULT 'Applied'")
        if "cv_template" not in columns:
            cursor.execute("ALTER TABLE applications ADD COLUMN cv_template TEXT")
        if "extracted_skills" not in columns:
            cursor.execute("ALTER TABLE applications ADD COLUMN extracted_skills TEXT")

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS interviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                app_id INTEGER NOT NULL,
                sequence INTEGER NOT NULL,
                notes TEXT,
                date DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (app_id) REFERENCES applications (id) ON DELETE CASCADE
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS role_mappings (
                original_role TEXT PRIMARY KEY,
                mapped_category TEXT NOT NULL
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS company_industries (
                company_name TEXT PRIMARY KEY,
                industry TEXT NOT NULL
            )
        ''')

        cursor.execute('CREATE INDEX IF NOT EXISTS idx_apps_company ON applications(company_name)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_apps_role ON applications(role_name)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_apps_created ON applications(created_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_apps_status ON applications(status)')

        # Legacy status normalisation
        cursor.execute("UPDATE applications SET status = 'Interviewed' WHERE status = 'Interviewing'")

        # Backfill highest_stage monotonically from existing status and interview logs
        cursor.execute("UPDATE applications SET highest_stage = 'Applied' WHERE highest_stage IS NULL OR TRIM(highest_stage) = ''")
        cursor.execute("""
            UPDATE applications
            SET highest_stage = status
            WHERE status IN ('OA', 'HR Call', 'Interviewed', 'Offer')
              AND (
                  CASE highest_stage
                      WHEN 'Applied' THEN 1
                      WHEN 'OA' THEN 2
                      WHEN 'HR Call' THEN 3
                      WHEN 'Interviewed' THEN 4
                      WHEN 'Offer' THEN 5
                      ELSE 0
                  END
              ) < (
                  CASE status
                      WHEN 'OA' THEN 2
                      WHEN 'HR Call' THEN 3
                      WHEN 'Interviewed' THEN 4
                      WHEN 'Offer' THEN 5
                      ELSE 0
                  END
              )
        """)
        cursor.execute("""
            UPDATE applications
            SET highest_stage = 'Interviewed'
            WHERE id IN (SELECT DISTINCT app_id FROM interviews)
              AND status NOT IN ('OA', 'HR Call', 'Offer')
              AND (
                  CASE highest_stage
                      WHEN 'Applied' THEN 1
                      WHEN 'OA' THEN 2
                      WHEN 'HR Call' THEN 3
                      WHEN 'Interviewed' THEN 4
                      WHEN 'Offer' THEN 5
                      ELSE 0
                  END
              ) < 4
        """)

        # Remove poisoned role_mappings rows whose cached category isn't in CATEGORIES
        placeholders = ",".join("?" for _ in CATEGORIES)
        cursor.execute(f"DELETE FROM role_mappings WHERE mapped_category NOT IN ({placeholders})", CATEGORIES)

        conn.commit()
    finally:
        conn.close()


def _build_date_filter(start_date=None, end_date=None, col="created_at"):
    """
    Builds a sargable SQL date range condition so idx_apps_created is used.
    Matches both 'YYYY-MM-DD' and 'YYYY-MM-DD HH:MM:SS' timestamps inclusively.
    """
    conds = []
    params = []
    if start_date:
        s = str(start_date).strip()
        if s:
            conds.append(f"{col} >= ?")
            params.append(s if len(s) > 10 else f"{s} 00:00:00")
    if end_date:
        e = str(end_date).strip()
        if e:
            conds.append(f"{col} <= ?")
            params.append(e if len(e) > 10 else f"{e} 23:59:59")
    if conds:
        return " AND ".join(conds), params
    return "", []


def _advance_highest_stage_sql(cursor, app_id, new_stage):
    """Monotonically promotes highest_stage for an application; never demotes."""
    new_rank = STAGE_ORDER.get(new_stage, 0)
    if new_rank <= 0:
        return
    cursor.execute("SELECT highest_stage FROM applications WHERE id = ?", (app_id,))
    row = cursor.fetchone()
    if not row:
        return
    current_rank = STAGE_ORDER.get(row[0] or "Applied", 1)
    if new_rank > current_rank:
        cursor.execute("UPDATE applications SET highest_stage = ? WHERE id = ?", (new_stage, app_id))


def get_mapped_role(role_name, skip_llm=False):
    """
    Checks role_mappings cache -> fast offline keyword rules -> optional verified Ollama call.
    Never caches unverified fallback strings into role_mappings.
    """
    if not role_name:
        return "Unknown Role"

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT mapped_category FROM role_mappings WHERE original_role = ?', (role_name,))
        row = cursor.fetchone()
        if row and row[0] in CATEGORIES:
            return row[0]

        offline = classify_role_offline(role_name)
        if offline:
            return offline

        if skip_llm:
            return role_name.title()

        try:
            from .llm_service import classify_job_title
            category, is_verified = classify_job_title(role_name, return_verified=True)
        except Exception as e:
            print(f"LLM Classification failed for '{role_name}': {e}")
            return role_name.title()

        if is_verified and category in CATEGORIES:
            try:
                cursor.execute(
                    "INSERT OR REPLACE INTO role_mappings (original_role, mapped_category) VALUES (?, ?)",
                    (role_name, category)
                )
                conn.commit()
            except Exception as e:
                print(f"Failed to cache role mapping: {e}")
            return category

        return category or role_name.title()
    finally:
        conn.close()


def add_application(company, role, folder_path, created_at=None, job_description=None, cv_template=None):
    """Inserts a new application record."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if created_at:
            cursor.execute('''
                INSERT INTO applications (company_name, role_name, folder_path, created_at, job_description, cv_template, highest_stage)
                VALUES (?, ?, ?, ?, ?, ?, 'Applied')
            ''', (company, role, folder_path, created_at, job_description, cv_template))
        else:
            cursor.execute('''
                INSERT INTO applications (company_name, role_name, folder_path, job_description, cv_template, highest_stage)
                VALUES (?, ?, ?, ?, ?, 'Applied')
            ''', (company, role, folder_path, job_description, cv_template))
        app_id = cursor.lastrowid
        conn.commit()
        return app_id
    finally:
        conn.close()


def get_applications(search_query=None, sort_by="created_at", sort_order="DESC",
                     company=None, role=None, status=None, days=None, include_jd=True):
    """Fetches applications, optionally filtered and sorted in SQL (skipping JD blobs when include_jd=False)."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        sort_order = sort_order.upper()
        if sort_order not in ("ASC", "DESC"):
            sort_order = "DESC"

        sort_map = {
            "Date": "created_at",
            "Company": "company_name",
            "Role": "role_name",
            "Status": "status",
        }
        column = sort_map.get(sort_by, "created_at")

        if include_jd:
            select_cols = "*"
        else:
            select_cols = "id, company_name, role_name, folder_path, status, highest_stage, cv_template, created_at"

        query_str = f"SELECT {select_cols} FROM applications"
        conditions = []
        params = []

        if search_query and search_query.strip():
            escaped_search = search_query.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            search_val = f"%{escaped_search.lower()}%"
            conditions.append("(LOWER(company_name) LIKE ? ESCAPE '\\' OR LOWER(role_name) LIKE ? ESCAPE '\\')")
            params.extend([search_val, search_val])

        if company and company.strip():
            escaped_comp = company.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            conditions.append("LOWER(company_name) LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped_comp.lower()}%")

        if role and role.strip():
            escaped_role = role.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            conditions.append("LOWER(role_name) LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped_role.lower()}%")

        if status and status.strip():
            conditions.append("LOWER(status) = ?")
            params.append(status.strip().lower())

        if days is not None and int(days) > 0:
            cutoff_str = (datetime.now() - timedelta(days=int(days))).strftime("%Y-%m-%d %H:%M:%S")
            conditions.append("created_at >= ?")
            params.append(cutoff_str)

        if conditions:
            query_str += " WHERE " + " AND ".join(conditions)

        if column == "status":
            query_str += f""" ORDER BY
                CASE status
                    WHEN 'Applied' THEN 1
                    WHEN 'OA' THEN 2
                    WHEN 'HR Call' THEN 3
                    WHEN 'Interviewed' THEN 4
                    WHEN 'Offer' THEN 5
                    WHEN 'Rejected' THEN 6
                    WHEN 'Ghosted' THEN 7
                    ELSE 8
                END {sort_order}
            """
        else:
            query_str += f" ORDER BY {column} {sort_order}"

        cursor.execute(query_str, params)
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_dashboard_stats():
    """Returns live dashboard KPIs in ONE SQLite query (replaces stale analytics.json)."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cutoff_30d = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute('''
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status IN ('Interviewed', 'HR Call', 'OA') THEN 1 ELSE 0 END) AS active,
                SUM(CASE WHEN status = 'Offer' THEN 1 ELSE 0 END) AS offers,
                SUM(CASE WHEN status = 'Ghosted' THEN 1 ELSE 0 END) AS ghosted_explicit,
                SUM(CASE WHEN status = 'Applied' AND created_at < ? THEN 1 ELSE 0 END) AS stale_applied_30d
            FROM applications
        ''', (cutoff_30d,))
        row = cursor.fetchone()
        total = row[0] or 0
        active = row[1] or 0
        offers = row[2] or 0
        ghosted_explicit = row[3] or 0
        stale_30d = row[4] or 0
        return {
            "total": total,
            "active": active,
            "offers": offers,
            "ghosted_explicit": ghosted_explicit,
            "stale_applied_30d": stale_30d,
            "ghosted_30d": ghosted_explicit + stale_30d,
        }
    finally:
        conn.close()


def get_stats():
    """Returns (total, active) tuple for backward compatibility."""
    s = get_dashboard_stats()
    return s["total"], s["active"]


def mark_stale_applied_as_ghosted(days=30):
    """Marks applications stuck in 'Applied' older than `days` as 'Ghosted'."""
    conn = get_db_connection()
    try:
        cutoff = (datetime.now() - timedelta(days=int(days))).strftime("%Y-%m-%d %H:%M:%S")
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE applications SET status = 'Ghosted' WHERE status = 'Applied' AND created_at < ?",
            (cutoff,)
        )
        updated = cursor.rowcount
        conn.commit()
        return updated
    finally:
        conn.close()


def export_applications_csv(output_path=None):
    """Pure-Python replacement for C# AnalyticsService CSV export."""
    if not output_path:
        root = get_active_root()
        if not root or not os.path.exists(root):
            return None
        output_path = os.path.join(root, "applications_export.csv")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT company_name, role_name, status, highest_stage, created_at, folder_path "
            "FROM applications ORDER BY created_at DESC"
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Company", "Role", "Status", "Highest Stage", "Date Applied", "Path"])
        for row in rows:
            writer.writerow([row[0], row[1], row[2], row[3] or row[2], row[4], row[5]])
    return output_path


def update_application_status(app_id, status):
    """Updates current status and monotonically advances highest_stage."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('UPDATE applications SET status = ? WHERE id = ?', (status, app_id))
        _advance_highest_stage_sql(cursor, app_id, status)
        conn.commit()
    finally:
        conn.close()


def update_application_job_description(app_id, job_description):
    """Updates the job description of an application."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('UPDATE applications SET job_description = ? WHERE id = ?', (job_description, app_id))
        conn.commit()
    finally:
        conn.close()


def update_application_paths(app_id, company_name, role_name, folder_path):
    """Updates the company, role, and folder path for an existing application."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE applications
            SET company_name = ?, role_name = ?, folder_path = ?
            WHERE id = ?
        ''', (company_name, role_name, folder_path, app_id))
        conn.commit()
    finally:
        conn.close()


def get_application_by_id(app_id):
    """Fetches a single application by its ID."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM applications WHERE id = ?', (app_id,))
        app = cursor.fetchone()
        return dict(app) if app else None
    finally:
        conn.close()


def update_application_date(app_id, created_at):
    """Updates the creation date of an application."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('UPDATE applications SET created_at = ? WHERE id = ?', (created_at, app_id))
        conn.commit()
    finally:
        conn.close()


def add_interview(app_id, notes):
    """Adds a new interview record with incremental sequence and promotes highest_stage."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO interviews (app_id, sequence, notes)
            VALUES (?, COALESCE((SELECT MAX(sequence) FROM interviews WHERE app_id = ?) + 1, 1), ?)
        ''', (app_id, app_id, notes))

        cursor.execute('SELECT sequence FROM interviews WHERE rowid = ?', (cursor.lastrowid,))
        next_sequence = cursor.fetchone()[0]

        _advance_highest_stage_sql(cursor, app_id, "Interviewed")
        conn.commit()
        return next_sequence
    finally:
        conn.close()


def get_interviews(app_id):
    """Fetches all interviews for a specific application."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM interviews WHERE app_id = ? ORDER BY sequence ASC', (app_id,))
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def application_exists(company, role):
    """Checks if an application with the same company and role already exists."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT 1 FROM applications WHERE company_name = ? AND role_name = ?', (company, role))
        return cursor.fetchone() is not None
    finally:
        conn.close()


def count_applications_with_name(company, role):
    """Counts how many applications exist for a company where the role name starts with 'role'."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        escaped_role = role.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        pattern = f"{escaped_role}%"
        cursor.execute("SELECT COUNT(*) FROM applications WHERE company_name = ? AND role_name LIKE ? ESCAPE '\\'", (company, pattern))
        return cursor.fetchone()[0]
    finally:
        conn.close()


def delete_application(app_id):
    """Deletes an application record from the database."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM applications WHERE id = ?', (app_id,))
        conn.commit()
    finally:
        conn.close()


def remove_duplicates():
    """Removes duplicate records based on folder_path, keeping the one with the lowest ID."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT folder_path, COUNT(*)
            FROM applications
            GROUP BY folder_path
            HAVING COUNT(*) > 1
        ''')
        duplicates = cursor.fetchall()
        removed_count = 0
        for row in duplicates:
            path = row['folder_path']
            cursor.execute('''
                DELETE FROM applications
                WHERE folder_path = ? AND id NOT IN (
                    SELECT MIN(id) FROM applications WHERE folder_path = ?
                )
            ''', (path, path))
            removed_count += cursor.rowcount
        conn.commit()
        return removed_count
    finally:
        conn.close()


def backfill_disk_jds():
    """Imports job_description.txt from application folders where DB job_description is empty."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, folder_path FROM applications "
            "WHERE job_description IS NULL OR TRIM(job_description) = ''"
        )
        rows = cursor.fetchall()
        updated = 0
        for app_id, folder_path in rows:
            if not folder_path:
                continue
            jd_path = os.path.join(folder_path, "job_description.txt")
            if os.path.isfile(jd_path):
                try:
                    with open(jd_path, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read().strip()
                    if content:
                        cursor.execute("UPDATE applications SET job_description = ? WHERE id = ?", (content, app_id))
                        updated += 1
                except Exception:
                    pass
        if updated:
            conn.commit()
        return updated
    finally:
        conn.close()


def get_analytics_data(start_date=None, end_date=None):
    """Fetches status counts and daily counts using sargable indexed date filtering."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        where_sql, params = _build_date_filter(start_date, end_date, "created_at")
        clause = f" WHERE {where_sql}" if where_sql else ""

        cursor.execute(f"SELECT status, COUNT(*) FROM applications{clause} GROUP BY status", params)
        status_counts = {row[0]: row[1] for row in cursor.fetchall()}

        cursor.execute(
            f"SELECT substr(created_at, 1, 10) as day, COUNT(*) FROM applications{clause} GROUP BY day ORDER BY day ASC",
            params
        )
        daily_counts = cursor.fetchall()
        return status_counts, daily_counts
    finally:
        conn.close()


def get_daily_status_counts(start_date=None, end_date=None):
    """Fetches daily counts broken down by status using sargable indexed date filtering."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        where_sql, params = _build_date_filter(start_date, end_date, "created_at")
        clause = f" WHERE {where_sql}" if where_sql else ""

        cursor.execute(
            f"SELECT substr(created_at, 1, 10) as day, status, COUNT(*) "
            f"FROM applications{clause} GROUP BY day, status ORDER BY day ASC",
            params
        )
        return cursor.fetchall()
    finally:
        conn.close()


def get_interviews_secured_count(start_date=None, end_date=None):
    """
    Returns distinct applications that ever reached the Interview stage or higher
    (highest_stage in ('Interviewed', 'Offer') OR legacy status/interview logs).
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        where_sql, params = _build_date_filter(start_date, end_date, "a.created_at")
        stage_cond = "(a.highest_stage IN ('Interviewed', 'Offer') OR a.status IN ('Interviewed', 'Offer'))"
        full_where = f"WHERE {where_sql} AND {stage_cond}" if where_sql else f"WHERE {stage_cond}"
        cursor.execute(f"SELECT COUNT(*) FROM applications a {full_where}", params)
        return cursor.fetchone()[0]
    finally:
        conn.close()


def _effective_stage(status, highest_stage):
    """Returns canonical highest stage name ('Applied' | 'OA' | 'HR Call' | 'Interviewed' | 'Offer')."""
    if highest_stage in STAGE_ORDER:
        best = highest_stage
    else:
        best = "Applied"
    if status in STAGE_ORDER and STAGE_ORDER[status] > STAGE_ORDER[best]:
        best = status
    return best


def _fit_signal(applied, response_rate, baseline_response, offers):
    """Assigns a simple human-readable fit badge for strategy tables."""
    if offers > 0:
        return "Strong (Offer)"
    if applied < 3:
        return "Low Data"
    if response_rate >= max(baseline_response + 3.0, 12.0):
        return "Strong"
    if response_rate >= max(baseline_response - 3.0, 5.0):
        return "Average"
    return "Low ROI"


def _build_strategy_rows(buckets: dict, total_apps: int, baseline_response: float) -> list:
    rows = []
    for group, st in buckets.items():
        applied = st["applied"]
        responses = st["responses"]
        interviews = st["interviews"]
        offers = st["offers"]
        resp_rate = round(responses / applied * 100, 1) if applied > 0 else 0.0
        int_rate = round(interviews / applied * 100, 1) if applied > 0 else 0.0
        rows.append({
            "group": group,
            "applied": applied,
            "share_pct": round(applied / total_apps * 100, 1) if total_apps > 0 else 0.0,
            "responses": responses,
            "response_rate": resp_rate,
            "interviews": interviews,
            "interview_rate": int_rate,
            "offers": offers,
            "fit": _fit_signal(applied, resp_rate, baseline_response, offers),
        })
    # Put roles with offers first, then meaningful samples (>=3 apps) sorted by conversion,
    # keeping tiny 1-2 app 'Low Data' entries at the bottom so they don't overshadow real tracks.
    rows.sort(
        key=lambda r: (r["offers"], r["applied"] >= 3, r["response_rate"], r["interviews"], r["applied"]),
        reverse=True
    )
    return rows


def get_detailed_analytics(start_date=None, end_date=None, progress_callback=None, skip_llm=False, check_skip_fn=None):
    """
    Single-pass high-speed analytics engine.
    Opens ONE SQLite connection, preloads role_mappings and company_industries in memory,
    applies offline keyword classification (plus optional batched Ollama when enabled),
    and returns both legacy keys and 4-tab strategic metrics.
    """
    import json
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        where_sql, params = _build_date_filter(start_date, end_date, "a.created_at")
        clause = f" WHERE {where_sql}" if where_sql else ""

        # 1. Fetch all filtered applications + interview note counts in ONE query
        cursor.execute(f"""
            SELECT a.id, a.company_name, a.role_name, a.status, a.highest_stage,
                   a.cv_template, a.job_description, a.extracted_skills, a.created_at,
                   COUNT(i.id) AS notes_count
            FROM applications a
            LEFT JOIN interviews i ON a.id = i.app_id
            {clause}
            GROUP BY a.id
            ORDER BY a.created_at DESC
        """, params)
        apps = [dict(row) for row in cursor.fetchall()]

        # 2. Preload caches in 2 tiny queries (eliminates 143x N+1 connection churn)
        cursor.execute("SELECT original_role, mapped_category FROM role_mappings")
        role_cache = {r[0]: r[1] for r in cursor.fetchall() if r[1] in CATEGORIES}

        cursor.execute("SELECT company_name, industry FROM company_industries")
        industry_cache = {r[0]: r[1] for r in cursor.fetchall() if r[1]}

        # 3. Resolve role categories (cache -> offline regex -> optional batched Ollama)
        unique_roles = sorted({(a["role_name"] or "").strip() for a in apps if (a["role_name"] or "").strip()})
        resolved_roles = {}
        unmapped_for_llm = []
        for role_name in unique_roles:
            if role_name in role_cache:
                resolved_roles[role_name] = role_cache[role_name]
            else:
                offline = classify_role_offline(role_name)
                if offline:
                    resolved_roles[role_name] = offline
                else:
                    unmapped_for_llm.append(role_name)

        allow_llm = (not skip_llm) and is_ai_enabled()
        new_mappings_to_save = []
        if allow_llm and unmapped_for_llm:
            from .llm_service import classify_roles_batch
            total_u = len(unmapped_for_llm)
            for idx in range(0, total_u, 20):
                if check_skip_fn and check_skip_fn():
                    break
                chunk = unmapped_for_llm[idx:idx + 20]
                if progress_callback:
                    progress_callback(min(idx + len(chunk), total_u), total_u, chunk[0])
                batch_res = classify_roles_batch(chunk)
                for rname, cat in batch_res.items():
                    resolved_roles[rname] = cat
                    new_mappings_to_save.append((rname, cat))

        if new_mappings_to_save:
            cursor.executemany(
                "INSERT OR REPLACE INTO role_mappings (original_role, mapped_category) VALUES (?, ?)",
                new_mappings_to_save
            )
            conn.commit()

        # Assign readable fallback for any still-unmapped role (never written to DB)
        unmapped_roles_count = 0
        for role_name in unique_roles:
            if role_name not in resolved_roles:
                resolved_roles[role_name] = role_name.title()
                unmapped_roles_count += 1

        # 4. Single-pass aggregation across all metrics
        total = len(apps)
        cutoff_30d = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")

        status_counts = {}
        funnel_reached = {"Applied": 0, "Screened In": 0, "OA": 0, "HR Call": 0, "Interviewed": 0, "Offer": 0}
        role_buckets = {}
        seniority_buckets = {}
        industry_buckets = {}
        cv_buckets = {}
        company_stats = {}

        offer_roles_list = []
        oa_roles_list = []
        hr_call_roles_list = []
        interview_roles_list = []
        pipeline_details = []

        skill_overall = {}          # skill -> {"demand": int, "callbacks": int}
        skills_by_role_map = {}     # role_cat -> {"total": int, "with_skills": int, "skills": {s: [d, cb]}}
        with_jd = 0
        with_any_skills = 0
        stale_applied_30d = 0
        uncategorised_companies = set()

        dates_seen = []

        for a in apps:
            comp = a["company_name"] or ""
            role = (a["role_name"] or "").strip()
            status = a["status"] or "Applied"
            eff_stage = _effective_stage(status, a["highest_stage"])
            stage_rank = STAGE_ORDER.get(eff_stage, 1)
            created = a["created_at"] or ""
            date_only = created[:10] if created else "N/A"
            if date_only != "N/A":
                dates_seen.append(date_only)

            jd = (a["job_description"] or "").strip()
            stored_skills = parse_stored_skills(a["extracted_skills"])
            if jd:
                with_jd += 1

            status_counts[status] = status_counts.get(status, 0) + 1
            if status == "Applied" and created and created < cutoff_30d:
                stale_applied_30d += 1

            # Cumulative funnel counts are computed from effective highest stage below
            is_response = stage_rank >= 2
            reached_int = eff_stage in ("Interviewed", "Offer")
            reached_offer = eff_stage == "Offer"

            role_cat = resolved_roles.get(role, role.title() if role else "Unknown Role")
            seniority = detect_seniority(role)
            if comp in industry_cache:
                industry = industry_cache[comp]
            else:
                industry = classify_industry_offline(comp, role, jd)
            if industry == "Other / Uncategorised" and comp:
                uncategorised_companies.add(comp)
            cv_tpl = (a["cv_template"] or "").strip() or "Default"

            for bucket_dict, key in (
                (role_buckets, role_cat),
                (seniority_buckets, seniority),
                (industry_buckets, industry),
                (cv_buckets, cv_tpl),
            ):
                b = bucket_dict.get(key)
                if not b:
                    b = {"applied": 0, "responses": 0, "interviews": 0, "offers": 0}
                    bucket_dict[key] = b
                b["applied"] += 1
                if is_response:
                    b["responses"] += 1
                if reached_int:
                    b["interviews"] += 1
                if reached_offer:
                    b["offers"] += 1

            # Company summary
            cs = company_stats.get(comp)
            if not cs:
                cs = {"company": comp, "industry": industry, "apps": 0, "best_rank": 0, "best_stage": "Applied", "latest_date": date_only}
                company_stats[comp] = cs
            cs["apps"] += 1
            if stage_rank > cs["best_rank"]:
                cs["best_rank"] = stage_rank
                cs["best_stage"] = eff_stage
            if date_only != "N/A" and (cs["latest_date"] == "N/A" or date_only > cs["latest_date"]):
                cs["latest_date"] = date_only

            # Milestone role lists (preserves current status + highest stage accuracy)
            if reached_offer:
                offer_roles_list.append((comp, role))
            if reached_int:
                interview_roles_list.append((comp, role))
            if status == "OA" or eff_stage == "OA":
                oa_roles_list.append((comp, role))
            if status == "HR Call" or eff_stage == "HR Call":
                hr_call_roles_list.append((comp, role))

            if stage_rank >= 2:
                pipeline_details.append({
                    "stage": eff_stage,
                    "stage_rank": stage_rank,
                    "company": comp,
                    "role": role,
                    "date": date_only,
                    "status": status,
                    "notes_count": a["notes_count"] or 0,
                })

            # Skills extraction (offline regex + custom AI-stored skills)
            offline_sk = extract_skills_offline(jd, role) if (jd or role) else []
            # For overall skill-gap accuracy, only score JD/AI-extracted skills (plus role-title fallback when JD missing)
            combined_sk = merge_skills(offline_sk, stored_skills)
            if jd or stored_skills:
                with_any_skills += 1
                for sk in combined_sk:
                    se = skill_overall.get(sk)
                    if not se:
                        se = {"demand": 0, "callbacks": 0}
                        skill_overall[sk] = se
                    se["demand"] += 1
                    if is_response:
                        se["callbacks"] += 1

            rm = skills_by_role_map.get(role_cat)
            if not rm:
                rm = {"total": 0, "with_skills": 0, "skills": {}}
                skills_by_role_map[role_cat] = rm
            rm["total"] += 1
            if combined_sk:
                rm["with_skills"] += 1
                for sk in combined_sk:
                    pair = rm["skills"].get(sk)
                    if not pair:
                        pair = [0, 0]
                        rm["skills"][sk] = pair
                    pair[0] += 1
                    if is_response:
                        pair[1] += 1

        # Recompute clean stage counts for funnel_reached
        oa_reached_count = sum(1 for a in apps if _effective_stage(a["status"] or "Applied", a["highest_stage"]) == "OA")
        hr_reached_count = sum(1 for a in apps if _effective_stage(a["status"] or "Applied", a["highest_stage"]) == "HR Call")
        int_reached_count = len(interview_roles_list)
        offer_reached_count = len(offer_roles_list)
        funnel_reached = {
            "Applied": total,
            "Screened In": oa_reached_count + hr_reached_count + int_reached_count,
            "OA": oa_reached_count,
            "HR Call": hr_reached_count,
            "Interviewed": int_reached_count,
            "Offer": offer_reached_count,
        }

        response_count = funnel_reached["Screened In"]
        response_rate = round(response_count / total * 100, 1) if total > 0 else 0.0
        interview_rate = round(int_reached_count / total * 100, 1) if total > 0 else 0.0
        offer_rate = round(offer_reached_count / total * 100, 1) if total > 0 else 0.0
        interview_success_rate = round(offer_reached_count / int_reached_count * 100, 1) if int_reached_count > 0 else 0.0

        # Strategy tables
        by_role_strategy = _build_strategy_rows(role_buckets, total, response_rate)
        by_seniority_strategy = _build_strategy_rows(seniority_buckets, total, response_rate)
        by_industry_strategy = _build_strategy_rows(industry_buckets, total, response_rate)
        by_cv_template_strategy = _build_strategy_rows(cv_buckets, total, response_rate)

        # Skill gap list
        skill_gaps = []
        for sk, st in skill_overall.items():
            d = st["demand"]
            cb = st["callbacks"]
            cb_rate = round(cb / d * 100, 1) if d > 0 else 0.0
            if d >= 2 and cb_rate >= max(response_rate + 5.0, 20.0):
                signal = "Strength"
            elif d >= 2 and cb_rate <= max(response_rate - 5.0, 5.0):
                signal = "Potential Gap"
            else:
                signal = "Watch" if d >= 2 else "1 App"
            skill_gaps.append({
                "skill": sk,
                "demand": d,
                "callbacks": cb,
                "callback_rate": cb_rate,
                "signal": signal,
            })
        skill_gaps.sort(key=lambda x: (x["demand"], -x["callback_rate"]), reverse=True)

        # High-demand skills per role category
        skills_by_role = {}
        for rc, rm in skills_by_role_map.items():
            denom = rm["with_skills"] or rm["total"] or 1
            rows = []
            for sk, (d, cb) in rm["skills"].items():
                cb_rate = round(cb / d * 100, 1) if d > 0 else 0.0
                pct_role = round(d / denom * 100, 1)
                sig = "Core" if pct_role >= 40 else ("Common" if pct_role >= 20 else "Niche")
                rows.append({
                    "skill": sk,
                    "demand": d,
                    "pct_of_role": pct_role,
                    "callbacks": cb,
                    "callback_rate": cb_rate,
                    "signal": sig,
                })
            rows.sort(key=lambda x: (x["demand"], x["callback_rate"]), reverse=True)
            skills_by_role[rc] = rows

        # Pace (apps/week)
        weekly_pace = 0.0
        if dates_seen:
            try:
                d_min = datetime.strptime(min(dates_seen), "%Y-%m-%d")
                d_max = datetime.strptime(max(dates_seen), "%Y-%m-%d")
                span_days = max((d_max - d_min).days + 1, 7)
                weekly_pace = round(total / (span_days / 7.0), 1)
            except Exception:
                pass

        # Sort pipeline details highest stage first, then latest date
        pipeline_details.sort(key=lambda p: (p["stage_rank"], p["date"]), reverse=True)

        company_summary = sorted(
            company_stats.values(),
            key=lambda c: (c["best_rank"], c["apps"], c["latest_date"]),
            reverse=True
        )

        # Legacy sorted breakdowns
        by_company = sorted(((k, v["apps"]) for k, v in company_stats.items()), key=lambda x: x[1], reverse=True)
        by_role = sorted(((k, v["applied"]) for k, v in role_buckets.items()), key=lambda x: x[1], reverse=True)
        by_status = sorted(status_counts.items(), key=lambda x: x[1], reverse=True)

        metrics = {
            # Legacy keys preserved 100%
            "total_apps": total,
            "interviews_secured": int_reached_count,
            "oa_count": status_counts.get("OA", 0),
            "hr_call_count": status_counts.get("HR Call", 0),
            "interviewed_count": status_counts.get("Interviewed", 0),
            "offers_count": status_counts.get("Offer", 0),
            "offer_rate": offer_rate,
            "interview_rate": interview_rate,
            "interview_success_rate": interview_success_rate,
            "offer_roles_list": sorted(offer_roles_list),
            "oa_roles_list": sorted(oa_roles_list),
            "hr_call_roles_list": sorted(hr_call_roles_list),
            "interview_roles_list": sorted(interview_roles_list),
            "by_company": by_company,
            "by_role": by_role,
            "by_status": by_status,
            # New strategic report keys
            "response_count": response_count,
            "response_rate": response_rate,
            "stale_applied_30d": stale_applied_30d,
            "funnel_reached": funnel_reached,
            "by_role_strategy": by_role_strategy,
            "by_seniority_strategy": by_seniority_strategy,
            "by_industry_strategy": by_industry_strategy,
            "by_cv_template_strategy": by_cv_template_strategy,
            "skill_gaps": skill_gaps,
            "skills_by_role": skills_by_role,
            "jd_coverage": {
                "with_jd": with_jd,
                "with_skills": with_any_skills,
                "total": total,
                "pct": round(with_jd / total * 100, 1) if total > 0 else 0.0,
            },
            "pipeline_details": pipeline_details,
            "company_summary": company_summary,
            "weekly_pace": weekly_pace,
            "unmapped_roles_count": unmapped_roles_count,
            "uncategorised_companies_count": len(uncategorised_companies),
        }
        metrics["diagnosis"] = generate_bottleneck_diagnosis(metrics)
        return metrics
    finally:
        conn.close()


def get_all_role_mappings():
    """Returns all rows in the role_mappings table."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT original_role, mapped_category FROM role_mappings ORDER BY original_role ASC')
        return cursor.fetchall()
    finally:
        conn.close()


def get_all_company_industries():
    """Returns {company_name: industry} dict."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT company_name, industry FROM company_industries ORDER BY company_name ASC')
        return {row[0]: row[1] for row in cursor.fetchall()}
    finally:
        conn.close()


def get_all_distinct_companies():
    """Returns sorted list of distinct company names from applications and company_industries."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT company_name FROM applications WHERE company_name IS NOT NULL AND TRIM(company_name) != ''")
        names = {row[0].strip() for row in cursor.fetchall()}
        cursor.execute("SELECT company_name FROM company_industries WHERE company_name IS NOT NULL AND TRIM(company_name) != ''")
        names.update(row[0].strip() for row in cursor.fetchall())
        return sorted(names, key=lambda s: s.lower())
    finally:
        conn.close()


def update_company_industry(company_name, industry):
    """Upserts an industry override for a company; deletes the override if industry is blank."""
    comp = (company_name or "").strip()
    if not comp:
        return
    ind = (industry or "").strip()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if not ind:
            cursor.execute("DELETE FROM company_industries WHERE company_name = ?", (comp,))
        else:
            cursor.execute(
                "INSERT INTO company_industries (company_name, industry) VALUES (?, ?) "
                "ON CONFLICT(company_name) DO UPDATE SET industry=excluded.industry",
                (comp, ind),
            )
        conn.commit()
    finally:
        conn.close()


def clear_all_company_industries():
    """Clears all manual/AI company industry overrides."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM company_industries")
        conn.commit()
    finally:
        conn.close()


def update_application_skills(app_id, skills_list):
    """Deduplicates, trims, and saves extracted_skills JSON for one application (NULL if empty)."""
    import json
    seen = set()
    cleaned = []
    for raw in (skills_list or []):
        s = str(raw).strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            cleaned.append(s)
    value = json.dumps(cleaned) if cleaned else None
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE applications SET extracted_skills = ? WHERE id = ?", (value, int(app_id)))
        conn.commit()
        return cleaned
    finally:
        conn.close()


def rename_or_delete_skill_globally(old_skill, new_skill=None):
    """
    Case-insensitively renames (or removes when new_skill is blank/None) a skill
    across every application's extracted_skills JSON array in one transaction.
    Returns the number of application rows updated.
    """
    import json
    target = (old_skill or "").strip().lower()
    if not target:
        return 0
    replacement = (new_skill or "").strip() if new_skill else ""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, extracted_skills FROM applications WHERE extracted_skills IS NOT NULL AND TRIM(extracted_skills) != ''")
        rows = cursor.fetchall()
        updated = 0
        for app_id, raw_json in rows:
            skills = parse_stored_skills(raw_json)
            if not any(s.lower() == target for s in skills):
                continue
            seen = set()
            new_list = []
            for s in skills:
                item = replacement if s.lower() == target else s
                if item and item.lower() not in seen:
                    seen.add(item.lower())
                    new_list.append(item)
            new_val = json.dumps(new_list) if new_list else None
            cursor.execute("UPDATE applications SET extracted_skills = ? WHERE id = ?", (new_val, app_id))
            updated += 1
        conn.commit()
        return updated
    finally:
        conn.close()


def save_ai_classifications(parsed: dict) -> dict:
    """Persists parsed AI JSON (roles, industries, custom skills) in a single transaction."""
    import json
    counts = {"roles_saved": 0, "industries_saved": 0, "skills_saved": 0}
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        for role_name, category in (parsed.get("roles") or {}).items():
            if category in CATEGORIES:
                cursor.execute(
                    "INSERT INTO role_mappings (original_role, mapped_category) VALUES (?, ?) "
                    "ON CONFLICT(original_role) DO UPDATE SET mapped_category=excluded.mapped_category",
                    (role_name, category)
                )
                counts["roles_saved"] += 1

        for company, industry in (parsed.get("industries") or {}).items():
            cursor.execute(
                "INSERT INTO company_industries (company_name, industry) VALUES (?, ?) "
                "ON CONFLICT(company_name) DO UPDATE SET industry=excluded.industry",
                (company, industry)
            )
            counts["industries_saved"] += 1

        for app_id, skills_list in (parsed.get("skills") or {}).items():
            cursor.execute("SELECT extracted_skills FROM applications WHERE id = ?", (int(app_id),))
            row = cursor.fetchone()
            if not row:
                continue
            existing = parse_stored_skills(row[0])
            merged = merge_skills(existing, skills_list)
            cursor.execute(
                "UPDATE applications SET extracted_skills = ? WHERE id = ?",
                (json.dumps(merged), int(app_id))
            )
            counts["skills_saved"] += 1

        conn.commit()
        return counts
    finally:
        conn.close()


def update_role_mapping(original_role, new_category):
    """Manually updates the category for a specific role."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO role_mappings (original_role, mapped_category)
            VALUES (?, ?)
            ON CONFLICT(original_role) DO UPDATE SET mapped_category=excluded.mapped_category
        ''', (original_role, new_category))
        conn.commit()
    finally:
        conn.close()


def delete_role_mapping(original_role):
    """Deletes a single role mapping override from role_mappings."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM role_mappings WHERE original_role = ?', (original_role,))
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def clear_all_role_mappings():
    """Clears the mapping cache so roles will be re-classified next time."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM role_mappings')
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully.")
