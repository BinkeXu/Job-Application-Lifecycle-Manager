import customtkinter as ctk
import math
import os
from tkinter import messagebox, Menu
from .add_app_dialog import AddAppDialog
from ..core.database import (
    add_application, get_applications, get_dashboard_stats,
    update_application_status, delete_application
)
from ..core.file_ops import create_application_folder, open_folder
from ..utils.window_mgr import open_singleton_window


class StatsCard(ctk.CTkFrame):
    def __init__(self, parent, title, value, color=None):
        super().__init__(parent)
        self.title_label = ctk.CTkLabel(self, text=title, font=("Arial", 11))
        self.title_label.pack(pady=(5, 0), padx=8)

        val_color = color if color else ("gray10", "gray90")
        self.value_label = ctk.CTkLabel(self, text=str(value), font=("Arial", 18, "bold"), text_color=val_color)
        self.value_label.pack(pady=(0, 5), padx=8)

    def update_value(self, new_value):
        self.value_label.configure(text=str(new_value))


class AppListItem(ctk.CTkFrame):
    """Reusable flat row widget pooled by Dashboard to eliminate destroy/recreate churn."""
    STATUS_VALUES = ["Applied", "OA", "HR Call", "Interviewed", "Offer", "Rejected", "Ghosted"]

    def __init__(self, parent, app_data, on_refresh, on_status_changed=None):
        super().__init__(parent, height=50, corner_radius=0)
        self.pack_propagate(False)
        self.app_data = app_data
        self.on_refresh = on_refresh
        self.on_status_changed = on_status_changed
        self.setup_ui()
        self.bind_app(app_data)

    def setup_ui(self):
        self.company_label = ctk.CTkLabel(self, text="", width=200, anchor="w")
        self.company_label.pack(side="left", padx=10)

        self.role_label = ctk.CTkLabel(self, text="", width=200, anchor="w")
        self.role_label.pack(side="left", padx=10)

        self.status_var = ctk.StringVar(value="Applied")
        self.status_menu = ctk.CTkOptionMenu(
            self,
            values=self.STATUS_VALUES,
            variable=self.status_var,
            command=self.on_status_change,
            width=120
        )
        self.status_menu.pack(side="left", padx=10)

        self.date_label = ctk.CTkLabel(self, text="", width=120, anchor="w")
        self.date_label.pack(side="left", padx=10)

        self.interview_btn = ctk.CTkButton(self, text="Interviews", width=90, command=self.on_open_interviews)
        self.interview_btn.pack(side="right", padx=5)

        self.details_btn = ctk.CTkButton(
            self, text="Details", width=75,
            fg_color="#374151", hover_color="#4B5563",
            command=self.on_open_details
        )
        self.details_btn.pack(side="right", padx=(5, 0))

        self.bind("<Double-1>", lambda e: self.on_open_folder())
        for child in self.winfo_children():
            if not isinstance(child, (ctk.CTkButton, ctk.CTkOptionMenu)):
                child.bind("<Double-1>", lambda e: self.on_open_folder())

        self.setup_context_menu()

    def bind_app(self, app_data):
        """Rebinds an existing row widget to new application data in-place."""
        self.app_data = app_data
        comp_raw = app_data['company_name'] or ""
        role_raw = app_data['role_name'] or ""
        company = comp_raw[:25] + ("..." if len(comp_raw) > 25 else "")
        role = role_raw[:25] + ("..." if len(role_raw) > 25 else "")

        raw_date = app_data.get('created_at') or ''
        date_str = raw_date.split(' ')[0] if raw_date else 'N/A'

        exists = bool(app_data.get('folder_path')) and os.path.exists(app_data['folder_path'])
        text_color = ("gray10", "gray90") if exists else "red"

        self.company_label.configure(text=company, text_color=text_color)
        self.role_label.configure(text=role, text_color=text_color)
        self.date_label.configure(text=date_str, text_color=text_color)
        self.status_var.set(app_data['status'])
        self._update_status_color(app_data['status'])

    def on_status_change(self, new_status):
        update_application_status(self.app_data['id'], new_status)
        self.app_data['status'] = new_status
        self._update_status_color(new_status)
        if self.on_status_changed:
            self.on_status_changed(self.app_data['id'], new_status)
        else:
            self.on_refresh()

    def _update_status_color(self, status):
        color_map = {
            "Rejected": ("#C42B1C", "#8F1F14"),
            "Ghosted": ("#D97706", "#B45309"),
            "Offer": ("#10B981", "#059669"),
            "OA": ("#0891B2", "#0E7490"),
            "HR Call": ("#DB2777", "#BE185D"),
            "Interviewed": ("#8B5CF6", "#7C3AED"),
        }
        if status in color_map:
            color, hover = color_map[status]
            self.status_menu.configure(fg_color=color, button_color=color, button_hover_color=hover)
        else:
            self.status_menu.configure(
                fg_color=["#3B8ED0", "#1F6AA5"],
                button_color=["#3B8ED0", "#1F6AA5"],
                button_hover_color=["#36719F", "#27577D"]
            )

    def setup_context_menu(self):
        self.context_menu = Menu(self, tearoff=0)
        self.context_menu.add_command(label="View Details / JD", command=self.on_open_details)
        self.context_menu.add_command(label="Open Folder", command=self.on_open_folder)
        self.context_menu.add_command(label="Interviews", command=self.on_open_interviews)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Delete Record", command=self.on_delete_record)

        self.bind("<Button-3>", self.show_context_menu)
        for child in self.winfo_children():
            if not isinstance(child, (ctk.CTkButton, ctk.CTkOptionMenu)):
                child.bind("<Button-3>", self.show_context_menu)

    def show_context_menu(self, event):
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()

    def on_delete_record(self):
        if messagebox.askyesno(
            "Confirm Delete",
            f"Are you sure you want to delete the record for:\n\n{self.app_data['company_name']} - {self.app_data['role_name']}?\n\nNote: This only deletes the database record. The folder will NOT be deleted."
        ):
            delete_application(self.app_data['id'])
            self.on_refresh()

    def on_open_folder(self):
        try:
            open_folder(self.app_data['folder_path'])
        except Exception as e:
            messagebox.showerror("Error", f"Could not open folder: {e}")

    def on_open_details(self):
        from .app_details_dialog import AppDetailsDialog
        top = self.winfo_toplevel()
        open_singleton_window(
            top, "app_details",
            lambda: AppDetailsDialog(top, self.app_data['id'], on_refresh_callback=self.on_refresh),
            replace_if_tag_differs=self.app_data['id'],
        )

    def on_open_interviews(self):
        from .interview_manager import InterviewManager
        top = self.winfo_toplevel()
        open_singleton_window(
            top, "interviews",
            lambda: InterviewManager(
                top,
                self.app_data['id'],
                self.app_data['company_name'],
                self.app_data['role_name'],
            ),
            replace_if_tag_differs=self.app_data['id'],
        )


class Dashboard(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self._search_timer = None
        self._render_job = None
        self._refresh_job = None
        self.sort_order = "DESC"

        # Pagination state & row widget pool
        self.current_page = 1
        self.page_size = 20
        self._all_apps = []
        self._row_pool = []

        self.setup_ui()
        self._last_stats_sig = None

        self.refresh_stats()
        self.refresh_list(reset_scroll=True)

        self._setup_auto_refresh()
        self.bind("<Destroy>", self._on_destroy_event)

        self.winfo_toplevel().bind("<Button-1>", self._on_global_click, add="+")
        self.bind("<Button-1>", self._on_global_click, add="+")

    def _on_global_click(self, event):
        try:
            if not self.winfo_exists():
                return
            entry_widget = getattr(self.search_entry, '_entry', self.search_entry)
            if event.widget != self.search_entry and event.widget != entry_widget:
                current_focus = self.focus_get()
                if current_focus in (self.search_entry, entry_widget):
                    self.focus_set()
        except Exception:
            pass

    def _setup_auto_refresh(self):
        s = get_dashboard_stats()
        self._last_stats_sig = (s["total"], s["active"], s["offers"], s["ghosted_30d"])
        self._refresh_job = self.after(10000, self._auto_refresh)

    def _auto_refresh(self):
        if not self.winfo_exists():
            return
        if not self.search_var.get():
            s = get_dashboard_stats()
            sig = (s["total"], s["active"], s["offers"], s["ghosted_30d"])
            if sig != self._last_stats_sig:
                self._last_stats_sig = sig
                self._apply_stats(s)
                self.refresh_list(reset_scroll=False)
        self._refresh_job = self.after(10000, self._auto_refresh)

    def setup_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Top Bar: Search and Stats
        self.top_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.top_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=20)

        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(
            self.top_frame, placeholder_text="Search company or role...", width=180, textvariable=self.search_var
        )
        self.search_entry.pack(side="left", padx=(0, 8))

        self.clear_search_btn = ctk.CTkButton(
            self.search_entry, text="x", width=20, height=20,
            fg_color="transparent", text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"), command=self.clear_search
        )
        self.search_var.trace_add("write", self.toggle_clear_button)
        self.search_entry.bind("<Return>", lambda e: self.refresh_list())

        self.search_btn = ctk.CTkButton(self.top_frame, text="Search", width=65, command=self.refresh_list)
        self.search_btn.pack(side="left", padx=(0, 10))

        self.filter_frame = ctk.CTkFrame(self.top_frame, fg_color="transparent")
        self.filter_frame.pack(side="left", padx=(0, 10))

        self.show_all_var = ctk.BooleanVar(value=True)

        self.time_filter_var = ctk.StringVar(value="All Time")
        self.time_filter_menu = ctk.CTkOptionMenu(
            self.filter_frame,
            values=["All Time", "7 Days", "14 Days", "30 Days", "60 Days"],
            variable=self.time_filter_var,
            command=lambda e: self.refresh_list(reset_scroll=True),
            height=30, width=95
        )
        self.time_filter_menu.pack(side="left", padx=(0, 6))

        self.status_filter_var = ctk.StringVar(value="All Statuses")
        self.status_filter_menu = ctk.CTkOptionMenu(
            self.filter_frame,
            values=["All Statuses", "Applied", "OA", "HR Call", "Interviewed", "Offer", "Rejected", "Ghosted"],
            variable=self.status_filter_var,
            command=lambda e: self.refresh_list(reset_scroll=True),
            height=30, width=110
        )
        self.status_filter_menu.pack(side="left")

        self.reload_btn = ctk.CTkButton(self.top_frame, text="Scan & Reload", width=105, command=self.on_reload)
        self.reload_btn.pack(side="left", padx=(8, 0))

        self.analytics_btn = ctk.CTkButton(self.top_frame, text="Analytics", width=85, command=self.on_open_analytics)
        self.analytics_btn.pack(side="left", padx=(8, 0))

        self.sort_var = ctk.StringVar(value="Date")

        self.stats_frame = ctk.CTkFrame(self.top_frame, fg_color="transparent")
        self.stats_frame.pack(side="right")

        self.total_apps_card = StatsCard(self.stats_frame, "Total Apps", 0)
        self.total_apps_card.pack(side="left", padx=4)

        self.active_apps_card = StatsCard(self.stats_frame, "Active (OA/HR/Int)", 0)
        self.active_apps_card.pack(side="left", padx=4)

        self.offers_card = StatsCard(self.stats_frame, "Offers", 0, color="#10B981")
        self.offers_card.pack(side="left", padx=4)

        self.ghosted_apps_card = StatsCard(self.stats_frame, "Ghosted (30d)", 0)
        self.ghosted_apps_card.pack(side="left", padx=4)

        # Main List Area
        self.list_frame = ctk.CTkFrame(self)
        self.list_frame.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 20))

        self.header_frame = ctk.CTkFrame(self.list_frame, height=40)
        self.header_frame.pack(fill="x", padx=10, pady=10)

        self.comp_header = ctk.CTkLabel(self.header_frame, text="Company ↕", font=("Arial", 12, "bold"), width=200, anchor="w", cursor="hand2")
        self.comp_header.pack(side="left", padx=10)
        self.comp_header.bind("<Button-1>", lambda e: self.on_header_click("Company"))

        self.role_header = ctk.CTkLabel(self.header_frame, text="Role ↕", font=("Arial", 12, "bold"), width=200, anchor="w", cursor="hand2")
        self.role_header.pack(side="left", padx=10)
        self.role_header.bind("<Button-1>", lambda e: self.on_header_click("Role"))

        self.status_header = ctk.CTkLabel(self.header_frame, text="Status ↕", font=("Arial", 12, "bold"), width=120, anchor="w", cursor="hand2")
        self.status_header.pack(side="left", padx=10)
        self.status_header.bind("<Button-1>", lambda e: self.on_header_click("Status"))

        self.date_header = ctk.CTkLabel(self.header_frame, text="Date ↕", font=("Arial", 12, "bold"), width=120, anchor="w", cursor="hand2")
        self.date_header.pack(side="left", padx=10)
        self.date_header.bind("<Button-1>", lambda e: self.on_header_click("Date"))

        # Pagination controls
        self.pagination_frame = ctk.CTkFrame(self.list_frame, fg_color="transparent", height=40)
        self.pagination_frame.pack(side="bottom", fill="x", padx=10, pady=10)

        self.prev_btn = ctk.CTkButton(self.pagination_frame, text="◀ Previous", width=100, command=self.prev_page)
        self.prev_btn.pack(side="left")

        self.middle_frame = ctk.CTkFrame(self.pagination_frame, fg_color="transparent")
        self.middle_frame.pack(side="left", expand=True)

        self.page_label = ctk.CTkLabel(self.middle_frame, text="Page", font=("Arial", 12, "bold"))
        self.page_label.pack(side="left")

        self.page_entry = ctk.CTkEntry(self.middle_frame, width=50, height=28)
        self.page_entry.pack(side="left", padx=5)
        self.page_entry.bind("<Return>", self.on_page_entry_submit)
        self.page_entry.bind("<FocusOut>", self.on_page_entry_submit)

        self.of_label = ctk.CTkLabel(self.middle_frame, text="of 1", font=("Arial", 12, "bold"))
        self.of_label.pack(side="left")

        self.next_btn = ctk.CTkButton(self.pagination_frame, text="Next ▶", width=100, command=self.next_page)
        self.next_btn.pack(side="right")

        self.scrollable_frame = ctk.CTkScrollableFrame(self.list_frame)
        self.scrollable_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._fit_job = None
        self._orig_fit_frame = self.scrollable_frame._fit_frame_dimensions_to_canvas
        self.scrollable_frame._parent_canvas.bind("<Configure>", self._debounced_fit_frame)

        # Bottom Bar
        self.action_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.action_frame.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))

        self.add_btn = ctk.CTkButton(self.action_frame, text="+ Add Application", command=self.on_add_application)
        self.add_btn.pack(side="left")

        self.export_btn = ctk.CTkButton(self.action_frame, text="Export Results", fg_color="#555555", width=120, command=self.on_export)
        self.export_btn.pack(side="left", padx=20)

        self.settings_btn = ctk.CTkButton(self.action_frame, text="Settings", width=100, command=self.on_open_settings)
        self.settings_btn.pack(side="right")

        self.count_label = ctk.CTkLabel(self.action_frame, text="", font=("Arial", 11, "italic"), text_color="gray")
        self.count_label.place(relx=0.5, rely=0.5, anchor="center")

    def _apply_stats(self, s):
        self.total_apps_card.update_value(s["total"])
        self.active_apps_card.update_value(s["active"])
        if hasattr(self, 'offers_card'):
            self.offers_card.update_value(s["offers"])
        self.ghosted_apps_card.update_value(s["ghosted_30d"])

    def refresh_data(self):
        self.refresh_stats()
        self.refresh_list(reset_scroll=False)

    def refresh_stats(self):
        """Updates all 4 home-page KPI cards from ONE live SQLite aggregate query."""
        s = get_dashboard_stats()
        self._last_stats_sig = (s["total"], s["active"], s["offers"], s["ghosted_30d"])
        self._apply_stats(s)

    def on_item_status_changed(self, app_id, new_status):
        """In-place status update avoids destroying/recreating all 20 dashboard rows."""
        for app in self._all_apps:
            if app.get("id") == app_id:
                app["status"] = new_status
                break
        self.refresh_stats()
        status_filter = getattr(self, 'status_filter_var', None)
        if (status_filter and status_filter.get() != "All Statuses") or self.sort_var.get() == "Status":
            self.refresh_list(reset_scroll=False)

    def prev_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self._render_current_page()

    def next_page(self):
        total_pages = max(1, math.ceil(len(self._all_apps) / self.page_size))
        if self.current_page < total_pages:
            self.current_page += 1
            self._render_current_page()

    def on_page_entry_submit(self, event=None):
        val = self.page_entry.get().strip()
        if not val:
            self.page_entry.delete(0, "end")
            self.page_entry.insert(0, str(self.current_page))
            return
        try:
            page = int(val)
            total_pages = max(1, math.ceil(len(self._all_apps) / self.page_size))
            page = max(1, min(page, total_pages))
            if page != self.current_page:
                self.current_page = page
                self._render_current_page()
            else:
                self.page_entry.delete(0, "end")
                self.page_entry.insert(0, str(self.current_page))
        except ValueError:
            self.page_entry.delete(0, "end")
            self.page_entry.insert(0, str(self.current_page))

    def _get_days_filter(self):
        time_filter = getattr(self, 'time_filter_var', None)
        if time_filter and time_filter.get() != "All Time":
            try:
                return int(time_filter.get().replace("Days", "").strip())
            except Exception:
                return None
        return None

    def refresh_list(self, reset_scroll=True):
        if self._render_job:
            self.after_cancel(self._render_job)
            self._render_job = None

        if reset_scroll:
            self.current_page = 1

        raw_search = self.search_var.get()
        search_query = raw_search.strip() if raw_search else None
        sort_by = self.sort_var.get()
        days = self._get_days_filter()

        status_filter = getattr(self, 'status_filter_var', None)
        target_status = status_filter.get() if (status_filter and status_filter.get() != "All Statuses") else None

        try:
            self._all_apps = get_applications(
                search_query, sort_by=sort_by, sort_order=self.sort_order,
                status=target_status, days=days, include_jd=False
            )
        except TypeError:
            # Backward compatibility with simplified test mocks expecting old signature
            self._all_apps = get_applications(search_query, sort_by=sort_by, sort_order=self.sort_order)
            if target_status:
                self._all_apps = [app for app in self._all_apps if app['status'] == target_status]
            if days:
                import datetime
                cutoff_str = (datetime.datetime.now() - datetime.timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
                self._all_apps = [app for app in self._all_apps if (app.get('created_at') or "1970-01-01") >= cutoff_str]

        self._render_current_page()

    def _render_current_page(self):
        """Renders the active page slice by reusing pooled AppListItem row widgets."""
        total_count = len(self._all_apps)
        total_pages = max(1, math.ceil(total_count / self.page_size))
        self.current_page = max(1, min(self.current_page, total_pages))

        start_idx = (self.current_page - 1) * self.page_size
        end_idx = min(start_idx + self.page_size, total_count)
        page_apps = self._all_apps[start_idx:end_idx]

        # Grow pool only up to page_size; reuse existing row widgets across pages/filters
        for idx, app in enumerate(page_apps):
            if idx < len(self._row_pool):
                row = self._row_pool[idx]
                row.bind_app(app)
            else:
                row = AppListItem(
                    self.scrollable_frame, app,
                    self.refresh_data,
                    on_status_changed=self.on_item_status_changed
                )
                self._row_pool.append(row)
            row.pack(fill="x", pady=2)

        for idx in range(len(page_apps), len(self._row_pool)):
            self._row_pool[idx].pack_forget()

        self.of_label.configure(text=f"of {total_pages}")
        self.page_entry.delete(0, "end")
        self.page_entry.insert(0, str(self.current_page))
        self.prev_btn.configure(state="disabled" if self.current_page == 1 else "normal")
        self.next_btn.configure(state="disabled" if self.current_page == total_pages else "normal")
        self.count_label.configure(text=f"Showing {len(page_apps)} of {total_count} application(s).")

    def clear_search(self):
        self.search_var.set("")
        self.refresh_list(reset_scroll=True)

    def toggle_clear_button(self, *args):
        if self.search_var.get():
            self.clear_search_btn.place(relx=1.0, rely=0.5, anchor="e", x=-5)
        else:
            self.clear_search_btn.place_forget()

    def on_header_click(self, column):
        if self.sort_var.get() == column:
            self.sort_order = "ASC" if self.sort_order == "DESC" else "DESC"
        else:
            self.sort_var.set(column)
            self.sort_order = "DESC" if column == "Date" else "ASC"

        def arrow(col):
            return "↑" if (column == col and self.sort_order == "ASC") else "↓" if (column == col and self.sort_order == "DESC") else "↕"

        self.comp_header.configure(text=f"Company {arrow('Company')}")
        self.role_header.configure(text=f"Role {arrow('Role')}")
        self.status_header.configure(text=f"Status {arrow('Status')}")
        self.date_header.configure(text=f"Date {arrow('Date')}")

        self.refresh_list(reset_scroll=True)

    def on_add_application(self):
        top = self.winfo_toplevel()
        open_singleton_window(top, "add_app", lambda: AddAppDialog(top, self.save_new_application))

    def on_open_analytics(self):
        from .analytics_summary_dialog import AnalyticsSummaryDialog
        win, created = open_singleton_window(
            self, "analytics_summary",
            lambda: AnalyticsSummaryDialog(self),
            set_transient=False,
        )
        self.analytics_summary_window = win
        if created:
            win.grab_set()

    def on_open_settings(self):
        from .setup_wizard import SetupWizard
        top = self.winfo_toplevel()
        open_singleton_window(top, "settings", lambda: SetupWizard(top, self.refresh_data))

    def on_reload(self):
        from ..core.config_mgr import get_active_root
        from ..core.sync_mgr import sync_workspace

        root_path = get_active_root()
        if not root_path:
            return

        added_count, updated_count, removed_count, duplicates_removed = sync_workspace(root_path)
        self.refresh_stats()
        self.refresh_list()

        msg = "Scan Complete!\n"
        total_removed = removed_count + duplicates_removed
        if added_count > 0 or total_removed > 0 or updated_count > 0:
            if added_count > 0:
                msg += f"- Imported {added_count} new applications\n"
            if total_removed > 0:
                msg += f"- Removed {total_removed} deleted or duplicate records\n"
            if updated_count > 0:
                msg += f"- Synced updates for {updated_count} existing applications\n"
            messagebox.showinfo("Scan Results", msg)
        else:
            messagebox.showinfo("Scan Results", "Everything is already in sync!")

    def save_new_application(self, company, role, job_description=None, cv_template_path=None, cv_template_name="Default"):
        try:
            from ..core.database import application_exists, count_applications_with_name
            final_role = role
            if application_exists(company, role):
                if not messagebox.askyesno(
                    "Duplicate Entry",
                    f"An application for '{company}' - '{role}' already exists.\n\nDo you want to create another one with an index?"
                ):
                    return
                count = count_applications_with_name(company, role)
                final_role = f"{role} ({count + 1})"

            folder_path, creation_time = create_application_folder(company, final_role, job_description, cv_template_path)
            app_id = add_application(
                company, final_role, folder_path, creation_time, job_description,
                cv_template=cv_template_name or "Default"
            )

            from ..core.file_ops import write_jalm_id
            write_jalm_id(folder_path, app_id)

            self.refresh_stats()
            self.refresh_list(reset_scroll=True)

            open_folder(folder_path)
            messagebox.showinfo("Success", f"Application for {company} created successfully!")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to create application: {e}")

    def on_export(self):
        apps_to_export = self._all_apps
        if not apps_to_export:
            messagebox.showinfo("Export", "No applications found to export.")
            return
        search_query = self.search_var.get()
        from .export_dialog import ExportDialog
        top = self.winfo_toplevel()
        open_singleton_window(top, "export", lambda: ExportDialog(top, apps_to_export, search_query))

    def destroy(self):
        self._cancel_timers()
        super().destroy()

    def _on_destroy_event(self, event):
        if event.widget == self:
            self._cancel_timers()

    def _debounced_fit_frame(self, event=None):
        if self._fit_job:
            self.after_cancel(self._fit_job)
        self._fit_job = self.after(200, self._apply_fit_frame)

    def _apply_fit_frame(self):
        self._fit_job = None
        try:
            if self.winfo_exists() and hasattr(self, 'scrollable_frame') and self.scrollable_frame.winfo_exists():
                self._orig_fit_frame(None)
        except Exception:
            pass

    def _cancel_timers(self):
        try:
            if hasattr(self, '_fit_job') and self._fit_job:
                self.after_cancel(self._fit_job)
                self._fit_job = None
            if self._refresh_job:
                self.after_cancel(self._refresh_job)
                self._refresh_job = None
            if self._render_job:
                self.after_cancel(self._render_job)
                self._render_job = None
            if self._search_timer:
                self.after_cancel(self._search_timer)
                self._search_timer = None
        except Exception:
            pass
