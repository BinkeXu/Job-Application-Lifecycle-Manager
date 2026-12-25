# Job Application Lifecycle Manager (JALM)

JALM is a fast, portable desktop application designed to track job applications, analyse your pipeline, and improve your job-search strategy. Built with pure Python and `CustomTkinter`, it runs out of the box with **zero external runtime installs** (no `.NET SDK` or `Ollama` required).

## 🚀 Features

- **Independent & Portable Workspaces**: Every root folder becomes its own self-contained workspace (`jalm_config.json` + `jalm_apps.db`), making your job data fully portable.
- **Pure-Python Document Automation & Sync** *(no .NET required)*:
    - **Automated Template Cloning**: Copies your CV and Cover Letter templates into `Company/Role` folders with clean filenames (`[User Name]_CV_[Role].docx`, `[User Name]_Cover Letter_[Role].docx`).
    - **Cover Letter `{Date}` Replacement**: Pure-Python `zipfile` XML updater swaps `{Date}` in copied `.docx` cover letters automatically (e.g., `"25, December 2026"`).
    - **Two-Way Sync (`Scan & Reload`)**: Imports manually added folders, prunes deleted entries, backfills `job_description.txt` files from disk, and regenerates `applications_export.csv` automatically.
    - *(The legacy `JALM.Service/` C# project remains in the repo as archived reference only and is no longer launched or bundled.)*
- **Multiple CV Templates**: Manage different CV versions (e.g., Data Engineer vs. Software Engineer) in Settings, select one per application, and compare template conversion performance inside the Strategy Report.
- **Live SQLite KPIs & Export**:
    - **Live Dashboard Stats**: Single-query SQLite stats (`Total Apps`, `Active (OA/HR/Int)`, `Offers`, and `Ghosted (30d)` combining explicit `Ghosted` + stale `Applied > 30d`).
    - **One-Click Stale Cleanup**: Mark applications stuck in `Applied` for more than 30 days as `Ghosted` directly from the Report.
    - **Persistent Plain-Text Data**: Mirrors Job Descriptions (`job_description.txt`) and Interview Notes (`interviews.txt`) inside each application folder.
- **Headless CLI Interface (`cli.py`)**: Standalone command-line interface for automation and AI coding assistants (e.g., Antigravity). Supports `add`, `list` (including `--time-filter`), `search`, `get`, `set-status`, `set-jd`, and `stats` with `--json` output.
- **Application Details, JD & Skills Viewer**: Inspect, edit, copy, and save job descriptions and comma-separated **Skills** directly from the dashboard. Includes live status switching, folder access, and interview logging with instant count updates.
- **4-Tab Strategic Analytics & Report Suite**:
    - **Instant Resizable Analytics Summary**: Clicking **Analytics** opens a fast summary modal with timeframe presets (**All Time**, **7 Days**, **14 Days**, **30 Days**, **YTD**, and labelled **Custom Calendar** pickers that auto-swap reversed dates), KPI cards (**Interview Rate**, **Offer Rate**), and unclipped 2-row funnel badges.
    - **4-Tab Strategic Report (`ttk.Treeview`)**:
        1. **Overview & Funnel**: 4 KPI cards (`Total`, `Response Rate`, `Interview Rate`, `Offer Rate`), cumulative **Highest Stage Reached** funnel bars (preserving rejected/ghosted interviews and OAs), plain-English **Bottleneck Diagnosis**, and one-click stale cleanup.
        2. **Strategy Matrix**: Sortable, auto-numbered (`#`) tables comparing conversion rates (`Applied`, `Share %`, `Responses`, `Resp %`, `Interviews`, `Int %`, `Offers`, `Fit Signal`) across **Role Category**, **Seniority Level**, **Industry**, and **CV Template**, with total group counts.
        3. **Skills & Weaknesses**: JD coverage banner + **Import JDs from Disk**, **High-Demand Skills by Role** (`Roles Req.`, `% Role`, `Callback %`, `Core`/`Common`/`Niche`), and **Skill Gaps & Strengths** (`Roles Requiring`, `Strength` / `Potential Gap` / `Watch`).
        4. **Pipeline & Companies**: Clean milestone table (`Best Stage`, `Current`, `Notes`) plus a fast searchable **Companies** table.
    - **`?` Report Metrics & Calculation Guide**: Explains every header, percentage formula, and signal threshold across all 4 tabs in plain English.
    - **Export Markdown Report**: Save a formatted Markdown summary of your report in one click.
- **Zero-Install External AI Round-Trip + Optional Local Ollama**:
    - **AI Mode Toggle (Settings)**: Defaults to **`Disabled (Offline + Copy/Import)`** — never spawns Ollama in the background. Power users can optionally enable **`Local Ollama (Advanced)`** with batched classification.
    - **Offline Classification Engine**: Fast keyword rules classify ~80% of common roles (specific tracks before broad `Graduate Program`), seniority levels, obvious company industries (company-name only), and ~90 canonical tech/data skills (safe word boundaries for `C#`, `C++`, `.NET`, `R`, `Go`, `k8s`, `Power BI`, etc.).
    - **Copy AI Prompt → Import AI JSON**: Copy unmapped roles, uncategorised companies, and JD excerpts into ChatGPT, Claude, Gemini, or Antigravity, then paste the reply back (markdown fences stripped automatically) to save validated roles, industries, and **custom skills not in the built-in list**.
    - **Batched JD Skills Prompt**: Dedicated button in **Skills & Weaknesses** targets **unextracted JDs only** (20 JDs/batch, ~1,500 chars each).
- **3-Tab Data Editor (`Edit Data` / `Edit Classifications`)**:
    - Searchable, paginated editor for **Roles**, **Industries**, and **Skills**.
    - Shows **total distinct counts**, **numbered summaries** (`1. ... | 2. ...`), **explicit unclassified totals** (roles, companies, apps without saved skills), and **roles requiring each skill**.
    - Supports per-row override **deletion (`✕`)**, custom industry names via `CTkComboBox`, and **Global Rename / Delete** across all saved skills.
- **Visual Charts Dashboard**:
    - Theme-aware Matplotlib **Status Distribution** pie chart and auto-bucketed **Timeline** stacked bar chart (**Day** ≤45d, **Week** 46–180d, **Month** >180d) with live hover tooltips recreated cleanly after every redraw.
- **Batch Document Export**: Selective bulk export of CVs and/or JDs with standardised naming and timestamped collision folders.
- **High Performance & Reliable Windowing**:
    - **Single-Pass SQLite Analytics**: Preloads caches in memory with sargable indexed date ranges (`~7.4× faster`: `118.7 ms → 16.1 ms` on 170 apps).
    - **Dashboard Row Pooling**: Reuses 20 pooled `AppListItem` rows across pages/filters, omits JD blobs in list queries (`include_jd=False`), pushes `status`/`days` filters into SQL, and updates status dropdowns in-place.
    - **Trailing Resize Suspender**: Suspends dashboard layout during active window dragging for smooth resizing (150 ms quiet window).
    - **Single-Window Guards & Windows Z-Order Fix**: Prevents duplicate popup windows per button (`open_singleton_window`) and raises dialogs reliably above parents without permanent `-topmost` blocking (`bring_to_front`).

## 🛠️ Installation & Running

### Prerequisites
- **Python 3.10+** (or **`uv`** — zero manual setup)
- *(No `.NET SDK` and no `Ollama` required!)*

### Clone & Run (Recommended via `uv`)
```powershell
git clone <repository-url>
cd "Job Application Lifecycle Manager"

# Run the Desktop App
uv run --python 3.12 --with-requirements requirements.txt python main.py
```

### Standard `pip` Install
```bash
pip install -r requirements.txt
python main.py
```

### Run the Test Suite
```powershell
uv run --python 3.12 --with-requirements requirements.txt pytest --cov=app/core tests/
```

## 📖 Usage

### Initial Setup & Settings
On first launch, **Settings** opens automatically. Configure:
1. **Your Full Name** (used for CV/Cover Letter filenames).
2. **Applications Root Folder** (previewed safely without overwriting `config.json` until you click Save).
3. **Default CV Template** and **Cover Letter Template** (`.docx`), plus any **Additional CV Templates**.
4. **AI Features (Optional)**: Keep **`Disabled (Offline + Copy/Import)`** for zero-install offline speed, or switch to **`Local Ollama (Advanced)`** if you run Ollama locally.

### Managing Applications
- **Search & Filter**: Case-insensitive search across company and role (press **Enter** or click **Search**; clear with `x`). Filter by time window (`7 Days`, `14 Days`, `30 Days`, `60 Days`) or status directly in SQL.
- **Pagination & Sorting**: Navigates in pages of 20 with direct page-number jump (`Enter`/focus out). Click **Company**, **Role**, **Status**, or **Date** headers to sort.
- **Scan & Reload**: Syncs manually added/renamed/removed `Company/Role` folders with SQLite, backfills `job_description.txt` files from disk, and refreshes `applications_export.csv`.
- **Add Application / Details / Interviews**: Double-click any row to open its folder (red text = missing folder). Click **Details** to edit/copy the JD, edit comma-separated **Skills**, or switch status; click **Interviews** to log round notes (also appended to `interviews.txt`).

### Extracting Skills & Classifying Unknown Roles/Industries with External AI
No Ollama or API keys needed:
1. Save JDs when adding apps, via **Details**, or click **📂 Import JDs from Disk** in the Report's **Skills & Weaknesses** tab.
2. Click **📋 Copy AI Prompt** (for roles + industries + JDs) or **📋 Copy JD Skills Prompt** (batches of 20 unextracted JDs with fuller excerpts).
3. Paste (`Ctrl+V`) into **ChatGPT, Claude, Gemini, or Antigravity**.
4. Copy the AI's reply, click **📥 Import AI JSON** in JALM, paste it in, and click **Parse & Import**. Markdown fences are stripped automatically, custom skills outside the built-in list are preserved, and the Report refreshes immediately.
5. Click **✏️ Edit Data** anytime to inspect/edit/delete individual roles, industries, or skills, or globally rename/delete a skill.

### Headless CLI (`cli.py`)
All commands run standalone without opening the GUI and support `--json`:

```bash
# Add an application (creates folder, clones templates, updates {Date}, saves to SQLite)
python cli.py add -c "Acme Corp" -r "Software Engineer" --jd "Full job description..." -t "Default" --json

# List with optional time window, status, and search filters
python cli.py list --time-filter "30 Days" --status "Interviewed" --json

# Case-insensitive search
python cli.py search toyota
python cli.py search -c toyota -r "data analyst" --json

# View full details, update status, or update JD
python cli.py get 1 --json
python cli.py set-status 1 "Interviewed" --json
python cli.py set-jd 1 --jd "Updated requirements..." --json

# Live workspace statistics (matches Home Page KPIs)
python cli.py stats --json
```

*(Using `uv`: prefix with `uv run --python 3.12 --with-requirements requirements.txt python cli.py ...`.)*

## 🏗️ System Architecture

JALM runs as a clean, single-process **pure-Python** application backed by SQLite in WAL mode.

```mermaid
graph TD
    User((User))
    GUI["Python GUI (CustomTkinter + ttk.Treeview)"]
    CLI["Headless CLI (cli.py)"]
    Core["Core Logic (strategy.py, file_ops.py, sync_mgr.py)"]
    DB[("jalm_apps.db (SQLite WAL)")]
    FS["FileSystem (Company/Role Folders & CSV)"]
    Config["config.json / jalm_config.json"]
    ExtAI["External AI Chat (Copy Prompt / Import JSON)"]
    Ollama["Optional Local Ollama"]

    User -->|Interact| GUI
    User -->|Automate| CLI
    User <-->|Optional Round-Trip| ExtAI
    GUI --> Core
    CLI --> Core
    Core <-->|Query/Cache| DB
    Core -->|Templates/JD/Notes/CSV| FS
    Core -->|Read/Write| Config
    Core -.->|Only if enabled| Ollama
```

## 🗄️ Database Design

### 1. `applications`
| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | INTEGER | Primary Key. |
| `company_name` | TEXT | Company name. |
| `role_name` | TEXT | Job title. |
| `folder_path` | TEXT | Absolute path to the role folder. |
| `status` | TEXT | `Applied`, `OA`, `HR Call`, `Interviewed`, `Offer`, `Rejected`, `Ghosted`. |
| `highest_stage` | TEXT | Monotonic best milestone reached (`Applied` → `OA` → `HR Call` → `Interviewed` → `Offer`). |
| `cv_template` | TEXT | Name of the CV template used (for A/B conversion analysis). |
| `job_description` | TEXT | Full JD text (mirrored to `job_description.txt`). |
| `extracted_skills` | TEXT | JSON array of saved/AI-extracted skills (including custom skills). |
| `created_at` | DATETIME | Entry creation timestamp (indexed). |

### 2. `interviews`
| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | INTEGER | Primary Key. |
| `app_id` | INTEGER | Foreign Key → `applications.id` (`ON DELETE CASCADE`). |
| `sequence` | INTEGER | Round number (1, 2, 3, ...). |
| `notes` | TEXT | Interview notes and feedback. |
| `date` | DATETIME | Log timestamp. |

### 3. `role_mappings`
| Column | Type | Description |
| :--- | :--- | :--- |
| `original_role` | TEXT | Primary Key. Raw role title. |
| `mapped_category` | TEXT | Verified `CATEGORIES` label (poisoned fallbacks are never cached). |

### 4. `company_industries`
| Column | Type | Description |
| :--- | :--- | :--- |
| `company_name` | TEXT | Primary Key. Company name. |
| `industry` | TEXT | Manual or AI-imported industry classification. |

## 🧪 Testing & Building EXE

### Python Test Suite (`pytest`)
- **Current Suite**: **42 automated unit, integration, and headless GUI tests** (**~80% coverage** across `app/core/`, 87% in `database.py`).
- **Run**:
  ```powershell
  uv run --python 3.12 --with-requirements requirements.txt pytest --cov=app/core tests/
  ```
- **Note**: `JALM.Service.Tests/` (xUnit) remains archived alongside `JALM.Service/` for reference only.

### Creating a Standalone Windows Executable (`dist/JALM.exe`)
Builds cleanly as **pure Python** (no `.NET` binary bundled):
```powershell
uv run --python 3.12 --with-requirements requirements.txt --with pyinstaller python build_exe.py
```

## 📄 Documentation

For technical module details, see [DOCUMENTATION.md](DOCUMENTATION.md).

## 📜 License

Created as part of a Personal Project.
