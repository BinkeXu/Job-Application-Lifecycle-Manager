import sys
from unittest.mock import MagicMock


class DummyWidget:
    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        return MagicMock()

    def __iter__(self):
        return iter([])


class DummyVar:
    def __init__(self, value=""):
        self.val = value

    def get(self):
        return self.val

    def set(self, val):
        self.val = val

    def __getattr__(self, name):
        return MagicMock()


def mock_ctk_environment():
    ctk = MagicMock()
    ctk.CTkFrame = DummyWidget
    ctk.CTkToplevel = DummyWidget
    ctk.CTk = DummyWidget
    ctk.CTkLabel = DummyWidget
    ctk.CTkButton = DummyWidget
    ctk.CTkEntry = DummyWidget
    ctk.CTkOptionMenu = DummyWidget
    ctk.CTkScrollableFrame = DummyWidget
    ctk.CTkTextbox = DummyWidget
    ctk.CTkComboBox = DummyWidget
    ctk.CTkProgressBar = DummyWidget
    ctk.CTkSegmentedButton = DummyWidget
    ctk.CTkTabview = DummyWidget
    ctk.CTkCheckBox = DummyWidget
    ctk.StringVar = DummyVar
    ctk.IntVar = DummyVar
    ctk.BooleanVar = DummyVar
    ctk.get_appearance_mode = MagicMock(return_value="Dark")

    sys.modules['customtkinter'] = ctk
    tk_mod = MagicMock()
    tk_mod.ttk = MagicMock()
    sys.modules['tkinter'] = tk_mod
    sys.modules['tkinter.ttk'] = tk_mod.ttk
    sys.modules['tkinter.messagebox'] = MagicMock()
    sys.modules['tkinter.filedialog'] = MagicMock()
    sys.modules['tkinter.simpledialog'] = MagicMock()
    sys.modules['matplotlib'] = MagicMock()
    sys.modules['matplotlib.pyplot'] = MagicMock()
    sys.modules['matplotlib.backends'] = MagicMock()
    sys.modules['matplotlib.backends.backend_tkagg'] = MagicMock()
    sys.modules['matplotlib.figure'] = MagicMock()
    sys.modules['CTkToolTip'] = MagicMock()
    sys.modules['tkcalendar'] = MagicMock()
    sys.modules['app.utils.tooltip'] = MagicMock()


def test_all_gui_components_headless(mocker):
    mock_ctk_environment()

    dummy_stats = {
        "total": 1, "active": 0, "offers": 0,
        "ghosted_explicit": 0, "stale_applied_30d": 0, "ghosted_30d": 0,
    }
    dummy_metrics = {
        "total_apps": 1, "oa_count": 0, "hr_call_count": 0,
        "interviews_secured": 0, "offers_count": 0,
        "offer_rate": 0.0, "interview_rate": 0.0, "interview_success_rate": 0.0,
        "response_count": 0, "response_rate": 0.0, "stale_applied_30d": 0,
        "weekly_pace": 1.0,
        "funnel_reached": {"Applied": 1, "Screened In": 0, "OA": 0, "HR Call": 0, "Interviewed": 0, "Offer": 0},
        "by_role_strategy": [{"group": "Software Engineer", "applied": 1, "share_pct": 100.0, "responses": 0, "response_rate": 0.0, "interviews": 0, "interview_rate": 0.0, "offers": 0, "fit": "Low Data"}],
        "by_seniority_strategy": [], "by_industry_strategy": [], "by_cv_template_strategy": [],
        "skill_gaps": [], "skills_by_role": {"Software Engineer": []},
        "jd_coverage": {"with_jd": 0, "with_skills": 0, "total": 1, "pct": 0.0},
        "pipeline_details": [], "company_summary": [], "diagnosis": [],
        "interview_roles_list": [], "oa_roles_list": [], "hr_call_roles_list": [],
        "offer_roles_list": [], "by_status": [], "by_company": [], "by_role": [],
    }

    mocker.patch("app.core.config_mgr.is_config_complete", return_value=False)
    mocker.patch("app.core.config_mgr.is_ai_enabled", return_value=False)
    mocker.patch("app.core.config_mgr.load_config", return_value={
        "user_name": "", "cv_template_path": "", "cover_letter_template_path": "",
        "additional_cv_templates": {}, "ai_enabled": False, "ollama_model": "llama3.2",
    })
    mocker.patch("app.core.database.get_dashboard_stats", return_value=dummy_stats)
    mocker.patch("app.core.database.get_analytics_data", return_value=({}, []))
    mocker.patch("app.core.database.get_daily_status_counts", return_value=[])
    mocker.patch("app.core.database.get_interviews_secured_count", return_value=0)
    mocker.patch("app.core.database.get_detailed_analytics", return_value=dummy_metrics)
    mocker.patch("app.core.database.get_applications", return_value=[{
        "id": 1, "company_name": "Apple", "role_name": "Dev", "folder_path": "",
        "status": "Applied", "created_at": "2026-01-01",
    }])
    mocker.patch("app.core.database.get_all_role_mappings", return_value=[])
    mocker.patch("app.core.database.delete_role_mapping", return_value=1)
    mocker.patch("app.core.database.get_all_company_industries", return_value={})
    mocker.patch("app.core.database.get_all_distinct_companies", return_value=["Apple"])
    mocker.patch("app.core.database.update_company_industry")
    mocker.patch("app.core.database.update_application_skills", return_value=["Python", "SQL"])
    mocker.patch("app.core.database.rename_or_delete_skill_globally", return_value=1)

    from app.gui.dashboard import Dashboard
    from app.gui.setup_wizard import SetupWizard
    from app.gui.analytics_view import AnalyticsDashboard
    from app.gui.analytics_summary_dialog import AnalyticsSummaryDialog
    from app.gui.add_app_dialog import AddAppDialog
    from app.gui.export_dialog import ExportDialog
    from app.gui.interview_manager import InterviewManager
    from app.gui.report_dialog import ReportDialog, ImportAIJsonDialog
    from app.gui.role_mapping_dialog import RoleMappingDialog
    from app.gui.calendar_dialog import CalendarDialog
    from app.gui.app_details_dialog import AppDetailsDialog

    mock_master = DummyWidget()

    # Dashboard: pagination, filtering, row pooling, in-place status update
    dash = Dashboard(mock_master)
    assert dash.current_page == 1
    mock_apps = [
        {"id": i, "company_name": "A", "role_name": "D", "folder_path": "",
         "status": ("OA" if i % 2 == 0 else "Applied"), "created_at": "2026-01-01"}
        for i in range(50)
    ]

    def fake_get_apps(search_query=None, sort_by="Date", sort_order="DESC", status=None, days=None, include_jd=True):
        return [a for a in mock_apps if (not status or a["status"] == status)]

    mocker.patch("app.gui.dashboard.get_applications", side_effect=fake_get_apps)
    dash.refresh_list()
    assert len(dash._all_apps) == 50
    assert len(dash._row_pool) == 20  # Pooled to page size

    dash.status_filter_var.set("OA")
    dash.refresh_list()
    assert len(dash._all_apps) == 25
    assert all(a['status'] == "OA" for a in dash._all_apps)
    assert len(dash._row_pool) == 20  # Reused, never grew!

    dash.status_filter_var.set("All Statuses")
    dash.refresh_list()
    assert len(dash._all_apps) == 50
    dash.next_page()
    assert dash.current_page == 2
    dash.next_page()
    assert dash.current_page == 3
    dash.next_page()
    assert dash.current_page == 3
    dash.prev_page()
    assert dash.current_page == 2
    dash.on_item_status_changed(1, "Interviewed")
    dash.clear_search()
    dash.on_header_click("Company")

    # SetupWizard real methods
    sw = SetupWizard(mock_master, lambda: None)
    sw._on_ai_mode_change("Local Ollama (Advanced)")
    sw._on_ai_mode_change("Disabled (Offline + Copy/Import)")

    # AnalyticsDashboard real methods + timeline bucketing
    av = AnalyticsDashboard(mock_master)
    av.set_last_7_days()
    av.set_last_14_days()
    av.set_last_30_days()
    av.clear_dates()
    _, _, _, mode_day = av._bucket_timeline([("2026-01-01", "Applied", 1), ("2026-01-10", "OA", 2)])
    _, _, _, mode_wk = av._bucket_timeline([("2026-01-01", "Applied", 1), ("2026-03-15", "OA", 2)])
    _, _, _, mode_mo = av._bucket_timeline([("2025-01-01", "Applied", 1), ("2026-03-15", "OA", 2)])
    assert (mode_day, mode_wk, mode_mo) == ("Day", "Week", "Month")

    # AnalyticsSummaryDialog real methods
    asd = AnalyticsSummaryDialog(mock_master)
    asd.on_preset_selected("7 Days")
    asd.on_preset_selected("14 Days")
    asd.on_preset_selected("30 Days")
    asd.on_preset_selected("YTD")
    asd.on_preset_selected("All Time")
    asd.refresh_summary()

    # Dialogs real methods
    add = AddAppDialog(mock_master, lambda *a: None)
    assert hasattr(add, "on_save")

    exp = ExportDialog(mock_master, [{"id": 1, "company_name": "A", "folder_path": ""}])
    assert hasattr(exp, "on_export")

    im = InterviewManager(mock_master, 1, "Google", "Dev", on_close_callback=lambda: None)
    im._on_close()

    rd = ReportDialog(mock_master, dummy_metrics, "All Time")
    rd._update_strategy_table("By Industry")
    rd._update_strategy_table("By CV Template")
    rd._filter_pipeline_tree("All Progressed")
    rd._filter_company_tree()
    rd.on_copy_ai_prompt()
    assert hasattr(rd, "close_btn")

    imp = ImportAIJsonDialog(mock_master, on_imported_callback=lambda: None)
    assert hasattr(imp, "on_import")

    rm = RoleMappingDialog(mock_master)
    rm.apply_filter()
    rm.apply_industry_filter()
    rm.apply_skills_filter()
    rm.on_save_industry("Apple", "Tech & Software")
    rm.on_delete_industry("Apple")
    rm.on_delete_role_mapping("Dev")
    rm.on_save_app_skills({"id": 1, "extracted_skills": None}, "Python, SQL")
    rm.on_clear_app_skills({"id": 1, "extracted_skills": '["Python"]'})

    rd.on_copy_jd_skills_prompt()
    rd.on_open_data_editor()
    rd.on_open_data_editor()  # singleton reuse check
    rd.on_open_help()
    rd.on_open_help()  # singleton reuse check

    CalendarDialog(mock_master, lambda x: None, title="Select Start Date")

    mocker.patch("app.core.database.get_application_by_id", return_value={
        "id": 1, "company_name": "Apple", "role_name": "Dev", "folder_path": "",
        "status": "Applied", "created_at": "2026-01-01", "job_description": "Initial text",
        "extracted_skills": '["Python"]',
    })
    mocker.patch("app.core.database.get_interviews", return_value=[])
    mocker.patch("app.core.database.update_application_status")
    mocker.patch("app.core.database.update_application_job_description")

    details = AppDetailsDialog(mock_master, 1)
    details.on_status_change("Interviewed")
    details.on_copy_jd()
    details.on_save_jd()
    details.on_save_skills()
    details._refresh_interview_count()


def test_open_singleton_window_reuses_and_replaces():
    from app.utils.window_mgr import open_singleton_window

    class FakeWin:
        def __init__(self, label):
            self.label = label
            self.alive = True
            self.lifted = 0
            self.destroyed = 0

        def winfo_exists(self):
            return self.alive

        def deiconify(self):
            pass

        def lift(self):
            self.lifted += 1

        def focus_force(self):
            pass

        def destroy(self):
            self.alive = False
            self.destroyed += 1

    owner = DummyWidget()
    created = []

    def make(lbl):
        w = FakeWin(lbl)
        created.append(w)
        return w

    # Clicking 10 times with the same key creates ONLY 1 window
    first, is_new = open_singleton_window(owner, "data_editor", lambda: make("ed"))
    assert is_new is True
    for _ in range(9):
        again, is_new = open_singleton_window(owner, "data_editor", lambda: make("ed"))
        assert is_new is False
        assert again is first
    assert len(created) == 1
    assert first.lifted == 10

    # Different tag replaces cleanly (e.g. clicking Details on another app row)
    d1, is_new = open_singleton_window(owner, "app_details", lambda: make("app1"), replace_if_tag_differs=1)
    assert is_new is True
    d1_again, is_new = open_singleton_window(owner, "app_details", lambda: make("app1"), replace_if_tag_differs=1)
    assert is_new is False and d1_again is d1
    d2, is_new = open_singleton_window(owner, "app_details", lambda: make("app2"), replace_if_tag_differs=2)
    assert is_new is True and d2 is not d1 and d1.destroyed == 1


def test_bring_to_front_sets_transient_and_pulses_topmost():
    from app.utils.window_mgr import bring_to_front

    scheduled = []

    class FakeTop:
        def winfo_toplevel(self):
            return self

    class FakeDialog:
        def __init__(self):
            self.transient_parent = None
            self.attrs = []
            self.lifted = 0
            self.focused = 0

        def winfo_exists(self):
            return True

        def transient(self, parent):
            self.transient_parent = parent

        def deiconify(self):
            pass

        def lift(self):
            self.lifted += 1

        def attributes(self, name, val):
            self.attrs.append((name, val))

        def focus_force(self):
            self.focused += 1

        def after(self, ms, cb):
            scheduled.append((ms, cb))

    parent = FakeTop()
    dlg = FakeDialog()
    bring_to_front(dlg, parent=parent, set_transient=True)

    assert dlg.transient_parent is parent
    assert dlg.attrs == [("-topmost", True)]
    assert dlg.lifted == 1 and dlg.focused == 1
    assert len(scheduled) == 1 and scheduled[0][0] == 250

    # Simulate 250ms post-titlebar callback -> lifts again & releases permanent -topmost
    scheduled[0][1]()
    assert dlg.attrs == [("-topmost", True), ("-topmost", False)]
    assert dlg.lifted == 2 and dlg.focused == 2
