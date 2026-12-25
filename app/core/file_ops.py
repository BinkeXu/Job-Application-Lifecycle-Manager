import os
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from .config_mgr import load_config, get_active_root


def replace_docx_date_placeholder(docx_path):
    """
    Pure-Python replacement for the C# OpenXML cover-letter {Date} updater.
    Safely skips non-zip files (e.g. unit test placeholder files) and writes atomically.
    """
    path = Path(docx_path)
    if not path.is_file() or not zipfile.is_zipfile(path):
        return False

    now = datetime.now()
    date_str = f"{now.day}, {now.strftime('%B %Y')}"
    modified = False
    tmp_path = path.with_suffix(path.suffix + ".tmp")

    try:
        with zipfile.ZipFile(path, "r") as zin, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "word/document.xml":
                    xml_text = data.decode("utf-8")
                    if "{Date}" in xml_text:
                        xml_text = xml_text.replace("{Date}", date_str)
                        data = xml_text.encode("utf-8")
                        modified = True
                zout.writestr(item, data)

        if modified:
            os.replace(tmp_path, path)
        else:
            tmp_path.unlink(missing_ok=True)
        return modified
    except Exception as e:
        print(f"Error updating {{Date}} placeholder in {docx_path}: {e}")
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except Exception:
            pass
        return False


def create_application_folder(company, role, job_description=None, cv_template_path=None):
    """
    Creates a folder for a new job application and copies templates.
    Also replaces {Date} in copied Cover Letter .docx files and saves job_description.txt.
    """
    config = load_config()
    root_path = get_active_root()
    if not root_path:
        raise ValueError("Active root directory is not set.")

    root_dir = Path(root_path)
    if not root_dir.exists():
        raise FileNotFoundError(f"Root directory does not exist: {root_dir}")

    # Guard empty strings so Path("") never resolves to "." (causing PermissionError on copy2)
    cv_raw = cv_template_path if cv_template_path is not None else config.get("cv_template_path", "")
    cl_raw = config.get("cover_letter_template_path", "")
    cv_template = Path(cv_raw) if cv_raw and str(cv_raw).strip() else None
    cover_letter_template = Path(cl_raw) if cl_raw and str(cl_raw).strip() else None

    # Sanitize names for folder paths
    company_clean = "".join(c for c in company if c.isalnum() or c in (' ', '_', '-', '(', ')')).strip()
    role_clean = "".join(c for c in role if c.isalnum() or c in (' ', '_', '-', '(', ')')).strip()

    # Original role name without suffix for templates
    template_role = re.sub(r'\s*\(?\d+\)?$', '', role.strip())
    template_role_clean = "".join(c for c in template_role if c.isalnum() or c in (' ', '_', '-')).strip()

    app_folder = root_dir / company_clean / role_clean
    app_folder.mkdir(parents=True, exist_ok=True)

    # Copy and rename templates
    user_name = config.get("user_name", "User")
    if cv_template and cv_template.is_file():
        cv_dest = app_folder / f"{user_name}_CV_{template_role_clean}{cv_template.suffix}"
        shutil.copy2(cv_template, cv_dest)

    if cover_letter_template and cover_letter_template.is_file():
        cl_dest = app_folder / f"{user_name}_Cover Letter_{template_role_clean}{cover_letter_template.suffix}"
        shutil.copy2(cover_letter_template, cl_dest)
        replace_docx_date_placeholder(cl_dest)

    # Save Job Description
    if job_description:
        jd_path = app_folder / "job_description.txt"
        with open(jd_path, "w", encoding="utf-8") as f:
            f.write(job_description)

    creation_time = get_folder_creation_time(str(app_folder.absolute()))
    return str(app_folder.absolute()), creation_time


def save_job_description_file(folder_path, job_description):
    """Saves or updates job_description.txt in the application folder."""
    if not folder_path or not os.path.exists(folder_path):
        return False
    jd_path = os.path.join(folder_path, "job_description.txt")
    try:
        with open(jd_path, "w", encoding="utf-8") as f:
            f.write(job_description or "")
        return True
    except Exception as e:
        print(f"Error saving job_description.txt: {e}")
        return False


def write_jalm_id(folder_path, app_id):
    """Writes the database application ID to a hidden .jalm_id file in the folder."""
    id_file = Path(folder_path) / ".jalm_id"
    if os.name == 'nt' and id_file.exists():
        import ctypes
        try:
            FILE_ATTRIBUTE_NORMAL = 0x80
            ctypes.windll.kernel32.SetFileAttributesW(str(id_file), FILE_ATTRIBUTE_NORMAL)
        except Exception:
            pass

    with open(id_file, "w", encoding="utf-8") as f:
        f.write(str(app_id))

    if os.name == 'nt':
        import ctypes
        try:
            FILE_ATTRIBUTE_HIDDEN = 0x02
            ctypes.windll.kernel32.SetFileAttributesW(str(id_file), FILE_ATTRIBUTE_HIDDEN)
        except Exception:
            pass


def get_folder_creation_time(path):
    """Returns the creation time of a folder formatted for SQLite."""
    ctime = os.path.getctime(path)
    return datetime.fromtimestamp(ctime).strftime('%Y-%m-%d %H:%M:%S')


def open_folder(path):
    """Opens the folder in the system's file explorer."""
    import sys, subprocess
    if sys.platform == 'win32':
        os.startfile(path)
    elif sys.platform == 'darwin':
        subprocess.run(["open", path])
    else:
        subprocess.run(["xdg-open", path])


def scan_for_existing_applications(root_path):
    """
    Scans the root path for existing Company/Role folder structures.
    Performs 'Status Discovery' and reads job_description.txt when present.
    """
    root = Path(root_path)
    if not root.exists() or not root.is_dir():
        return []

    found_apps = []
    for company_dir in root.iterdir():
        if company_dir.is_dir():
            for role_dir in company_dir.iterdir():
                if role_dir.is_dir():
                    has_interviews = (role_dir / "interviews.txt").exists()

                    jalm_id = None
                    id_file = role_dir / ".jalm_id"
                    if id_file.exists():
                        try:
                            content = id_file.read_text(encoding="utf-8").strip()
                            if content.isdigit():
                                jalm_id = int(content)
                        except Exception:
                            pass

                    jd_text = None
                    jd_file = role_dir / "job_description.txt"
                    if jd_file.is_file():
                        try:
                            raw = jd_file.read_text(encoding="utf-8", errors="replace").strip()
                            if raw:
                                jd_text = raw
                        except Exception:
                            pass

                    found_apps.append({
                        'company': company_dir.name,
                        'role': role_dir.name,
                        'path': str(role_dir.absolute()),
                        'created_at': get_folder_creation_time(role_dir),
                        'has_interviews': has_interviews,
                        'jalm_id': jalm_id,
                        'job_description': jd_text,
                    })
    return found_apps


def append_interview_note(folder_path, sequence, note):
    """Appends an interview note to interviews.txt in the application folder."""
    jd_path = Path(folder_path) / "interviews.txt"
    date_str = datetime.now().strftime('%Y-%m-%d %H:%M')
    formatted_note = f"\n--- Interview {sequence} ({date_str}) ---\n{note}\n"

    with open(jd_path, "a", encoding="utf-8") as f:
        f.write(formatted_note)
