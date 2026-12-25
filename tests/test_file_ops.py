import zipfile
from datetime import datetime
from pathlib import Path
from app.core.file_ops import (
    create_application_folder,
    write_jalm_id,
    scan_for_existing_applications,
    append_interview_note,
    replace_docx_date_placeholder,
    save_job_description_file,
)


def _create_fake_docx(path: Path, body_xml: str):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", body_xml)


def test_create_and_scan_applications(mocker, tmp_path):
    cv = tmp_path / "template.docx"
    cv.write_text("dummy cv")

    cl = tmp_path / "cl.docx"
    _create_fake_docx(cl, "<document><body><p>Date: {Date}</p></body></document>")

    mock_config = {
        "user_name": "TestUser",
        "cv_template_path": str(cv),
        "cover_letter_template_path": str(cl),
    }
    mocker.patch("app.core.file_ops.load_config", return_value=mock_config)
    mocker.patch("app.core.file_ops.get_active_root", return_value=str(tmp_path))

    folder, _ = create_application_folder("Google", "Data Scientist", "Job Desc")
    assert Path(folder).exists()
    assert (Path(folder) / "job_description.txt").exists()

    # Pure-Python {Date} replacement ran on the copied Cover Letter
    cl_dest = Path(folder) / "TestUser_Cover Letter_Data Scientist.docx"
    with zipfile.ZipFile(cl_dest, "r") as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")
    now = datetime.now()
    expected_date = f"{now.day}, {now.strftime('%B %Y')}"
    assert "{Date}" not in doc_xml
    assert expected_date in doc_xml

    write_jalm_id(folder, 5)
    append_interview_note(folder, 1, "Passed HR")

    apps = scan_for_existing_applications(str(tmp_path))
    assert len(apps) == 1
    assert apps[0]["company"] == "Google"
    assert apps[0]["jalm_id"] == 5
    assert apps[0]["has_interviews"] is True
    assert apps[0]["job_description"] == "Job Desc"

    assert save_job_description_file(folder, "Updated JD content") is True
    assert (Path(folder) / "job_description.txt").read_text(encoding="utf-8") == "Updated JD content"
    assert save_job_description_file("/non/existent/path", "test") is False


def test_empty_template_paths_do_not_crash(mocker, tmp_path):
    mock_config = {
        "user_name": "TestUser",
        "cv_template_path": "",
        "cover_letter_template_path": "",
    }
    mocker.patch("app.core.file_ops.load_config", return_value=mock_config)
    mocker.patch("app.core.file_ops.get_active_root", return_value=str(tmp_path))

    folder, _ = create_application_folder("SafeCo", "Engineer")
    assert Path(folder).exists()
    assert replace_docx_date_placeholder(tmp_path / "missing.docx") is False
