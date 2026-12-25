import json
import math
import customtkinter as ctk
from tkinter import messagebox
from ..core.database import (
    get_all_role_mappings,
    update_role_mapping,
    delete_role_mapping,
    clear_all_role_mappings,
    get_all_distinct_companies,
    get_all_company_industries,
    update_company_industry,
    clear_all_company_industries,
    get_applications,
    update_application_skills,
    rename_or_delete_skill_globally,
)
from ..core.constants import CATEGORIES, INDUSTRIES
from ..core.strategy import (
    classify_role_offline,
    classify_industry_offline,
    extract_skills_offline,
    merge_skills,
    parse_stored_skills,
)


class RoleMappingDialog(ctk.CTkToplevel):
    """
    3-tab searchable & paginated editor for ALL database classifications:
      1. Roles      — live app counts per category + unclassified count + delete/override
      2. Industries — live app counts per industry + unclassified count + dropdown/custom/delete
      3. Skills     — live count of roles requiring each skill + without-skills count + edit/clear/global rename-delete
    """
    PAGE_SIZE = 30
    SKILLS_PAGE_SIZE = 20

    def __init__(self, parent, on_close_callback=None, initial_tab="Roles"):
        super().__init__(parent)
        self.title("Manage Roles, Industries & Skills")
        self.geometry("920x740")
        self.minsize(760, 560)
        self.resizable(True, True)

        self.update_idletasks()
        try:
            x = max(0, parent.winfo_rootx() + (parent.winfo_width() // 2) - 460)
            y = max(0, parent.winfo_rooty() + (parent.winfo_height() // 2) - 370)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

        self.on_close_callback = on_close_callback
        self._changed = False

        # Roles state
        self._all_mappings = []
        self._role_mapping_dict = {}
        self._filtered = []
        self.current_page = 1
        self.row_widgets = []

        # Industries state
        self._all_companies = []
        self._company_app_counts = {}
        self._industry_overrides = {}
        self._filtered_companies = []
        self.ind_page = 1
        self.ind_row_widgets = []

        # Skills state
        self._all_apps = []
        self._filtered_apps = []
        self.skills_page = 1
        self.skill_row_widgets = []

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.setup_ui()
        self.load_data()
        if initial_tab in ("Roles", "Industries", "Skills"):
            try:
                self.tabs.set(initial_tab)
            except Exception:
                pass

    def setup_ui(self):
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=16, pady=(10, 6))

        self.tab_roles = self.tabs.add("Roles")
        self.tab_industries = self.tabs.add("Industries")
        self.tab_skills = self.tabs.add("Skills")

        self._setup_roles_tab()
        self._setup_industries_tab()
        self._setup_skills_tab()

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=20, pady=(0, 12))
        ctk.CTkLabel(
            footer,
            text="All edits and deletions save directly to SQLite and update Analytics Reports on close.",
            font=("Arial", 11, "italic"),
            text_color="gray",
        ).pack(side="left")
        self.close_btn = ctk.CTkButton(footer, text="Close", width=110, fg_color="gray", command=self.on_close)
        self.close_btn.pack(side="right")

    # ------------------------------------------------------------------
    # Summary Box Helper
    # ------------------------------------------------------------------
    def _create_summary_box(self, parent):
        box = ctk.CTkFrame(parent)
        box.pack(fill="x", padx=8, pady=(0, 6))
        status_lbl = ctk.CTkLabel(box, text="", font=("Arial", 12, "bold"), anchor="w", justify="left")
        status_lbl.pack(fill="x", padx=10, pady=(6, 2))
        counts_lbl = ctk.CTkLabel(
            box, text="", font=("Arial", 11), text_color="#D1D5DB",
            anchor="w", justify="left", wraplength=840
        )
        counts_lbl.pack(fill="x", padx=10, pady=(0, 6))
        return status_lbl, counts_lbl

    # ------------------------------------------------------------------
    # Tab 1: Roles
    # ------------------------------------------------------------------
    def _setup_roles_tab(self):
        tab = self.tab_roles
        head = ctk.CTkFrame(tab, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(6, 4))
        ctk.CTkLabel(head, text="Cached Role Classifications", font=("Arial", 15, "bold")).pack(side="left")
        ctk.CTkButton(
            head, text="Clear Role Cache", width=135,
            fg_color="#EF4444", hover_color="#B91C1C",
            command=self.confirm_reclassify
        ).pack(side="right")

        self.roles_status_lbl, self.roles_counts_lbl = self._create_summary_box(tab)

        sbar = ctk.CTkFrame(tab, fg_color="transparent")
        sbar.pack(fill="x", padx=8, pady=(0, 6))
        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(sbar, placeholder_text="Filter roles or categories...", textvariable=self.search_var)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.search_entry.bind("<Return>", lambda e: self.apply_filter())
        ctk.CTkButton(sbar, text="Filter", width=70, command=self.apply_filter).pack(side="left")

        self.grid_frame = ctk.CTkScrollableFrame(tab)
        self.grid_frame.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.grid_frame.grid_columnconfigure(0, weight=2)
        self.grid_frame.grid_columnconfigure(1, weight=1)
        self.grid_frame.grid_columnconfigure(2, weight=0)
        ctk.CTkLabel(self.grid_frame, text="Original Role", font=("Arial", 12, "bold"), anchor="w").grid(row=0, column=0, sticky="ew", padx=10, pady=4)
        ctk.CTkLabel(self.grid_frame, text="Mapped Group", font=("Arial", 12, "bold"), anchor="w").grid(row=0, column=1, sticky="ew", padx=10, pady=4)
        ctk.CTkLabel(self.grid_frame, text="Del", font=("Arial", 12, "bold"), anchor="center").grid(row=0, column=2, sticky="ew", padx=6, pady=4)

        pbar = ctk.CTkFrame(tab, fg_color="transparent")
        pbar.pack(fill="x", padx=8, pady=(0, 4))
        self.prev_btn = ctk.CTkButton(pbar, text="◀ Prev", width=75, command=self.prev_page)
        self.prev_btn.pack(side="left")
        self.page_lbl = ctk.CTkLabel(pbar, text="Page 1 of 1", font=("Arial", 12))
        self.page_lbl.pack(side="left", padx=12)
        self.next_btn = ctk.CTkButton(pbar, text="Next ▶", width=75, command=self.next_page)
        self.next_btn.pack(side="left")

    # ------------------------------------------------------------------
    # Tab 2: Industries
    # ------------------------------------------------------------------
    def _setup_industries_tab(self):
        tab = self.tab_industries
        head = ctk.CTkFrame(tab, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(6, 4))
        ctk.CTkLabel(head, text="Company Industry Overrides", font=("Arial", 15, "bold")).pack(side="left")
        ctk.CTkButton(
            head, text="Clear Overrides", width=130,
            fg_color="#EF4444", hover_color="#B91C1C",
            command=self.confirm_clear_industries
        ).pack(side="right")

        self.ind_status_lbl, self.ind_counts_lbl = self._create_summary_box(tab)

        sbar = ctk.CTkFrame(tab, fg_color="transparent")
        sbar.pack(fill="x", padx=8, pady=(0, 6))
        self.ind_search_var = ctk.StringVar()
        ind_entry = ctk.CTkEntry(sbar, placeholder_text="Filter companies or industries...", textvariable=self.ind_search_var)
        ind_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ind_entry.bind("<Return>", lambda e: self.apply_industry_filter())

        self.ind_uncat_only_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            sbar, text="Uncategorised only", variable=self.ind_uncat_only_var,
            command=self.apply_industry_filter, width=140
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(sbar, text="Filter", width=70, command=self.apply_industry_filter).pack(side="left")

        self.ind_grid_frame = ctk.CTkScrollableFrame(tab)
        self.ind_grid_frame.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.ind_grid_frame.grid_columnconfigure(0, weight=2)
        self.ind_grid_frame.grid_columnconfigure(1, weight=2)
        self.ind_grid_frame.grid_columnconfigure(2, weight=0)
        ctk.CTkLabel(self.ind_grid_frame, text="Company (Apps)", font=("Arial", 12, "bold"), anchor="w").grid(row=0, column=0, sticky="ew", padx=10, pady=4)
        ctk.CTkLabel(self.ind_grid_frame, text="Industry (select or type custom)", font=("Arial", 12, "bold"), anchor="w").grid(row=0, column=1, sticky="ew", padx=10, pady=4)
        ctk.CTkLabel(self.ind_grid_frame, text="Source / Actions", font=("Arial", 12, "bold"), anchor="center").grid(row=0, column=2, sticky="ew", padx=8, pady=4)

        pbar = ctk.CTkFrame(tab, fg_color="transparent")
        pbar.pack(fill="x", padx=8, pady=(0, 4))
        self.ind_prev_btn = ctk.CTkButton(pbar, text="◀ Prev", width=75, command=self.prev_ind_page)
        self.ind_prev_btn.pack(side="left")
        self.ind_page_lbl = ctk.CTkLabel(pbar, text="Page 1 of 1", font=("Arial", 12))
        self.ind_page_lbl.pack(side="left", padx=12)
        self.ind_next_btn = ctk.CTkButton(pbar, text="Next ▶", width=75, command=self.next_ind_page)
        self.ind_next_btn.pack(side="left")

    # ------------------------------------------------------------------
    # Tab 3: Skills
    # ------------------------------------------------------------------
    def _setup_skills_tab(self):
        tab = self.tab_skills
        head = ctk.CTkFrame(tab, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(6, 4))
        ctk.CTkLabel(head, text="Application Extracted Skills", font=("Arial", 15, "bold")).pack(side="left")

        self.skills_status_lbl, self.skills_counts_lbl = self._create_summary_box(tab)

        # Global rename / remove row
        gframe = ctk.CTkFrame(tab)
        gframe.pack(fill="x", padx=8, pady=(0, 6))
        ctk.CTkLabel(gframe, text="Global Rename / Delete:", font=("Arial", 11, "bold")).pack(side="left", padx=(10, 6), pady=6)
        self.old_skill_var = ctk.StringVar()
        ctk.CTkEntry(gframe, placeholder_text="Old skill (e.g. Postgres)", textvariable=self.old_skill_var, width=180).pack(side="left", padx=4, pady=6)
        ctk.CTkLabel(gframe, text="→").pack(side="left", padx=2)
        self.new_skill_var = ctk.StringVar()
        ctk.CTkEntry(gframe, placeholder_text="New name (blank = delete)", textvariable=self.new_skill_var, width=190).pack(side="left", padx=4, pady=6)
        ctk.CTkButton(
            gframe, text="Apply to All", width=100,
            fg_color="#0891B2", hover_color="#0E7490",
            command=self.on_global_skill_update
        ).pack(side="left", padx=(8, 10), pady=6)

        # Search bar
        sbar = ctk.CTkFrame(tab, fg_color="transparent")
        sbar.pack(fill="x", padx=8, pady=(0, 6))
        self.skill_search_var = ctk.StringVar()
        sk_entry = ctk.CTkEntry(sbar, placeholder_text="Filter by company, role, or skill...", textvariable=self.skill_search_var)
        sk_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        sk_entry.bind("<Return>", lambda e: self.apply_skills_filter())

        self.has_jd_or_skills_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            sbar, text="Has JD / Skills only", variable=self.has_jd_or_skills_var,
            command=self.apply_skills_filter, width=150
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(sbar, text="Filter", width=70, command=self.apply_skills_filter).pack(side="left")

        self.skills_grid_frame = ctk.CTkScrollableFrame(tab)
        self.skills_grid_frame.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.skills_grid_frame.grid_columnconfigure(0, weight=2)
        self.skills_grid_frame.grid_columnconfigure(1, weight=3)
        self.skills_grid_frame.grid_columnconfigure(2, weight=0)
        ctk.CTkLabel(self.skills_grid_frame, text="Application (Company — Role)", font=("Arial", 12, "bold"), anchor="w").grid(row=0, column=0, sticky="ew", padx=10, pady=4)
        ctk.CTkLabel(self.skills_grid_frame, text="Saved Skills (comma-separated)", font=("Arial", 12, "bold"), anchor="w").grid(row=0, column=1, sticky="ew", padx=10, pady=4)
        ctk.CTkLabel(self.skills_grid_frame, text="Actions", font=("Arial", 12, "bold"), anchor="center").grid(row=0, column=2, sticky="ew", padx=8, pady=4)

        pbar = ctk.CTkFrame(tab, fg_color="transparent")
        pbar.pack(fill="x", padx=8, pady=(0, 4))
        self.sk_prev_btn = ctk.CTkButton(pbar, text="◀ Prev", width=75, command=self.prev_skills_page)
        self.sk_prev_btn.pack(side="left")
        self.sk_page_lbl = ctk.CTkLabel(pbar, text="Page 1 of 1", font=("Arial", 12))
        self.sk_page_lbl.pack(side="left", padx=12)
        self.sk_next_btn = ctk.CTkButton(pbar, text="Next ▶", width=75, command=self.next_skills_page)
        self.sk_next_btn.pack(side="left")

    # ------------------------------------------------------------------
    # Data loading & live summaries
    # ------------------------------------------------------------------
    def load_data(self):
        self._all_mappings = [(r[0], r[1]) for r in get_all_role_mappings()]
        self._role_mapping_dict = {r: c for r, c in self._all_mappings}
        self._industry_overrides = get_all_company_industries()
        self._all_companies = get_all_distinct_companies()
        self._all_apps = get_applications(include_jd=True)

        comp_counts = {}
        for a in self._all_apps:
            c = (a.get("company_name") or "").strip()
            if c:
                comp_counts[c] = comp_counts.get(c, 0) + 1
        self._company_app_counts = comp_counts

        self._update_all_summaries()
        self.apply_filter()
        self.apply_industry_filter()
        self.apply_skills_filter()

    def _update_all_summaries(self):
        self._update_roles_summary()
        self._update_industries_summary()
        self._update_skills_summary()

    def _update_roles_summary(self):
        cat_counts = {}
        unclassified_roles = set()
        unclassified_apps = 0
        for a in self._all_apps:
            role = (a.get("role_name") or "").strip()
            if not role:
                continue
            if role in self._role_mapping_dict:
                cat = self._role_mapping_dict[role]
            else:
                off = classify_role_offline(role)
                if off:
                    cat = off
                else:
                    unclassified_roles.add(role)
                    unclassified_apps += 1
                    continue
            cat_counts[cat] = cat_counts.get(cat, 0) + 1

        u_cnt = len(unclassified_roles)
        sorted_cats = sorted(cat_counts.items(), key=lambda x: (-x[1], x[0]))
        status_color = "#10B981" if u_cnt == 0 else "#F59E0B"
        self.roles_status_lbl.configure(
            text=f"Total Apps: {len(self._all_apps)}  •  {len(sorted_cats)} Role Categories  •  Unclassified roles: {u_cnt} ({unclassified_apps} apps)  •  Saved overrides: {len(self._all_mappings)}",
            text_color=status_color,
        )
        parts = [f"{i}. {cat} ({cnt})" for i, (cat, cnt) in enumerate(sorted_cats, 1)]
        self.roles_counts_lbl.configure(text=f"{len(sorted_cats)} Role Categories: " + ("  |  ".join(parts) if parts else "None yet"))

    def _update_industries_summary(self):
        ind_counts = {}
        unclassified_companies = 0
        unclassified_apps = 0
        for comp in self._all_companies:
            eff_ind, _ = self._effective_industry(comp)
            app_cnt = self._company_app_counts.get(comp, 0)
            if eff_ind == "Other / Uncategorised":
                unclassified_companies += 1
                unclassified_apps += app_cnt
            else:
                ind_counts[eff_ind] = ind_counts.get(eff_ind, 0) + app_cnt

        sorted_inds = sorted(ind_counts.items(), key=lambda x: (-x[1], x[0]))
        status_color = "#10B981" if unclassified_companies == 0 else "#F59E0B"
        self.ind_status_lbl.configure(
            text=f"Companies: {len(self._all_companies)}  •  {len(sorted_inds)} Industries  •  Unclassified companies: {unclassified_companies} ({unclassified_apps} apps)  •  Saved overrides: {len(self._industry_overrides)}",
            text_color=status_color,
        )
        parts = [f"{i}. {ind} ({cnt})" for i, (ind, cnt) in enumerate(sorted_inds, 1)]
        self.ind_counts_lbl.configure(text=f"{len(sorted_inds)} Industries: " + ("  |  ".join(parts) if parts else "None yet"))

    def _update_skills_summary(self):
        skill_role_counts = {}
        without_saved = 0
        with_jd = 0
        for a in self._all_apps:
            jd = (a.get("job_description") or "").strip()
            role = (a.get("role_name") or "").strip()
            stored = parse_stored_skills(a.get("extracted_skills"))
            if jd:
                with_jd += 1
            if not stored:
                without_saved += 1
            offline = extract_skills_offline(jd, role) if (jd or role) else []
            merged = merge_skills(offline, stored)
            for sk in merged:
                skill_role_counts[sk] = skill_role_counts.get(sk, 0) + 1

        total = len(self._all_apps)
        sorted_sk = sorted(skill_role_counts.items(), key=lambda x: (-x[1], x[0]))
        status_color = "#10B981" if without_saved == 0 else "#F59E0B"
        self.skills_status_lbl.configure(
            text=f"Apps without saved skills: {without_saved} of {total}  •  With JD: {with_jd}  •  {len(sorted_sk)} Unique Skills",
            text_color=status_color,
        )
        shown = sorted_sk[:18]
        parts = [f"{i}. {sk} ({cnt})" for i, (sk, cnt) in enumerate(shown, 1)]
        suffix = f"  (+{len(sorted_sk) - 18} more)" if len(sorted_sk) > 18 else ""
        self.skills_counts_lbl.configure(text=f"{len(sorted_sk)} Skills (roles requiring): " + ("  |  ".join(parts) + suffix if parts else "None yet"))

    # ------------------------------------------------------------------
    # Roles logic
    # ------------------------------------------------------------------
    def apply_filter(self):
        q = self.search_var.get().strip().lower()
        if q:
            self._filtered = [(r, c) for r, c in self._all_mappings if q in r.lower() or q in c.lower()]
        else:
            self._filtered = list(self._all_mappings)
        self.current_page = 1
        self._render_page()

    def _render_page(self):
        for widget in self.row_widgets:
            widget.destroy()
        self.row_widgets.clear()

        if not self._filtered:
            lbl = ctk.CTkLabel(
                self.grid_frame,
                text="No cached role overrides yet.\nUse the Report's 'Copy AI Prompt' / 'Import AI JSON' or enable Ollama to add mappings.",
                text_color="gray"
            )
            lbl.grid(row=1, column=0, columnspan=3, pady=30)
            self.row_widgets.append(lbl)
            self.page_lbl.configure(text="Page 1 of 1 (0)")
            self.prev_btn.configure(state="disabled")
            self.next_btn.configure(state="disabled")
            return

        total_pages = max(1, math.ceil(len(self._filtered) / self.PAGE_SIZE))
        self.current_page = max(1, min(self.current_page, total_pages))
        start = (self.current_page - 1) * self.PAGE_SIZE
        slice_rows = self._filtered[start:start + self.PAGE_SIZE]

        for index, (original_role, mapped_category) in enumerate(slice_rows):
            row_num = start + index + 1
            lbl_role = ctk.CTkLabel(self.grid_frame, text=f"#{row_num}  {original_role}", anchor="w")
            lbl_role.grid(row=index + 1, column=0, sticky="ew", padx=10, pady=4)

            current_categories = list(CATEGORIES)
            if mapped_category and mapped_category not in current_categories:
                current_categories.append(mapped_category)

            opt_category = ctk.CTkOptionMenu(
                self.grid_frame,
                values=current_categories,
                command=lambda new_val, role=original_role: self.on_category_changed(role, new_val)
            )
            opt_category.set(mapped_category)
            opt_category.grid(row=index + 1, column=1, sticky="ew", padx=10, pady=4)

            del_btn = ctk.CTkButton(
                self.grid_frame, text="✕", width=32, height=26,
                fg_color="#C42B1C", hover_color="#8F1F14",
                command=lambda role=original_role: self.on_delete_role_mapping(role)
            )
            del_btn.grid(row=index + 1, column=2, padx=6, pady=4)
            self.row_widgets.extend([lbl_role, opt_category, del_btn])

        self.page_lbl.configure(text=f"Page {self.current_page} of {total_pages} ({len(self._filtered)})")
        self.prev_btn.configure(state="disabled" if self.current_page == 1 else "normal")
        self.next_btn.configure(state="disabled" if self.current_page == total_pages else "normal")

    def prev_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self._render_page()

    def next_page(self):
        total_pages = max(1, math.ceil(len(self._filtered) / self.PAGE_SIZE))
        if self.current_page < total_pages:
            self.current_page += 1
            self._render_page()

    def on_category_changed(self, original_role, new_category):
        update_role_mapping(original_role, new_category)
        self._role_mapping_dict[original_role] = new_category
        self._all_mappings = [(r, new_category if r == original_role else c) for r, c in self._all_mappings]
        self._changed = True
        self._update_roles_summary()

    def on_delete_role_mapping(self, original_role):
        delete_role_mapping(original_role)
        self._role_mapping_dict.pop(original_role, None)
        self._all_mappings = [(r, c) for r, c in self._all_mappings if r != original_role]
        self._filtered = [(r, c) for r, c in self._filtered if r != original_role]
        self._changed = True
        self._update_roles_summary()
        self._render_page()

    def confirm_reclassify(self):
        confirm = messagebox.askyesno(
            "Clear Role Cache",
            "This will clear all cached role mappings and manual overrides.\n\nAre you sure?",
            parent=self
        )
        if confirm:
            clear_all_role_mappings()
            self._changed = True
            self.load_data()
            messagebox.showinfo("Success", "Role mapping cache cleared.", parent=self)

    # ------------------------------------------------------------------
    # Industries logic
    # ------------------------------------------------------------------
    def _effective_industry(self, company):
        if company in self._industry_overrides:
            return self._industry_overrides[company], "Saved"
        return classify_industry_offline(company), "Auto"

    def apply_industry_filter(self):
        q = self.ind_search_var.get().strip().lower()
        uncat_only = bool(self.ind_uncat_only_var.get())
        rows = []
        for comp in self._all_companies:
            eff_ind, src = self._effective_industry(comp)
            if uncat_only and eff_ind != "Other / Uncategorised":
                continue
            if q and q not in comp.lower() and q not in eff_ind.lower():
                continue
            rows.append((comp, eff_ind, src))
        self._filtered_companies = rows
        self.ind_page = 1
        self._render_industries_page()

    def _render_industries_page(self):
        for w in self.ind_row_widgets:
            w.destroy()
        self.ind_row_widgets.clear()

        if not self._filtered_companies:
            lbl = ctk.CTkLabel(self.ind_grid_frame, text="No companies match the current filter.", text_color="gray")
            lbl.grid(row=1, column=0, columnspan=3, pady=30)
            self.ind_row_widgets.append(lbl)
            self.ind_page_lbl.configure(text="Page 1 of 1 (0)")
            self.ind_prev_btn.configure(state="disabled")
            self.ind_next_btn.configure(state="disabled")
            return

        total_pages = max(1, math.ceil(len(self._filtered_companies) / self.PAGE_SIZE))
        self.ind_page = max(1, min(self.ind_page, total_pages))
        start = (self.ind_page - 1) * self.PAGE_SIZE
        slice_rows = self._filtered_companies[start:start + self.PAGE_SIZE]

        for idx, (company, eff_ind, src) in enumerate(slice_rows):
            row_num = start + idx + 1
            cnt = self._company_app_counts.get(company, 0)
            lbl_comp = ctk.CTkLabel(self.ind_grid_frame, text=f"#{row_num}  {company} ({cnt})", anchor="w")
            lbl_comp.grid(row=idx + 1, column=0, sticky="ew", padx=10, pady=3)

            options = list(INDUSTRIES)
            if eff_ind and eff_ind not in options:
                options.append(eff_ind)

            combo = ctk.CTkComboBox(self.ind_grid_frame, values=options, width=230)
            combo.set(eff_ind)
            combo.grid(row=idx + 1, column=1, sticky="ew", padx=10, pady=3)

            action_box = ctk.CTkFrame(self.ind_grid_frame, fg_color="transparent")
            action_box.grid(row=idx + 1, column=2, padx=6, pady=3)
            src_color = "#10B981" if src == "Saved" else "gray"
            src_lbl = ctk.CTkLabel(action_box, text=src, width=42, font=("Arial", 10, "bold"), text_color=src_color)
            src_lbl.pack(side="left", padx=(0, 4))

            del_btn = ctk.CTkButton(
                action_box, text="✕", width=28, height=26,
                fg_color="#C42B1C", hover_color="#8F1F14",
                state=("normal" if src == "Saved" else "disabled"),
            )
            save_btn = ctk.CTkButton(
                action_box, text="Save", width=50, height=26,
                command=lambda c=company, cb=combo, sl=src_lbl, db=del_btn: self.on_save_industry(c, cb.get(), sl, db)
            )
            del_btn.configure(command=lambda c=company, cb=combo, sl=src_lbl, db=del_btn: self.on_delete_industry(c, cb, sl, db))
            save_btn.pack(side="left", padx=(0, 4))
            del_btn.pack(side="left")

            self.ind_row_widgets.extend([lbl_comp, combo, action_box])

        self.ind_page_lbl.configure(text=f"Page {self.ind_page} of {total_pages} ({len(self._filtered_companies)})")
        self.ind_prev_btn.configure(state="disabled" if self.ind_page == 1 else "normal")
        self.ind_next_btn.configure(state="disabled" if self.ind_page == total_pages else "normal")

    def on_save_industry(self, company, new_industry, src_label=None, del_btn=None):
        ind = (new_industry or "").strip()
        update_company_industry(company, ind)
        if ind:
            self._industry_overrides[company] = ind
            if src_label:
                src_label.configure(text="Saved", text_color="#10B981")
            if del_btn:
                del_btn.configure(state="normal")
        else:
            self._industry_overrides.pop(company, None)
            if src_label:
                src_label.configure(text="Auto", text_color="gray")
            if del_btn:
                del_btn.configure(state="disabled")
        self._changed = True
        self._update_industries_summary()

    def on_delete_industry(self, company, combo=None, src_label=None, del_btn=None):
        update_company_industry(company, "")
        self._industry_overrides.pop(company, None)
        reverted = classify_industry_offline(company)
        if combo:
            combo.set(reverted)
        if src_label:
            src_label.configure(text="Auto", text_color="gray")
        if del_btn:
            del_btn.configure(state="disabled")
        self._changed = True
        self._update_industries_summary()

    def prev_ind_page(self):
        if self.ind_page > 1:
            self.ind_page -= 1
            self._render_industries_page()

    def next_ind_page(self):
        total_pages = max(1, math.ceil(len(self._filtered_companies) / self.PAGE_SIZE))
        if self.ind_page < total_pages:
            self.ind_page += 1
            self._render_industries_page()

    def confirm_clear_industries(self):
        confirm = messagebox.askyesno(
            "Clear Industry Overrides",
            "This will clear all saved manual/AI company industry overrides and revert to offline detection.\n\nAre you sure?",
            parent=self
        )
        if confirm:
            clear_all_company_industries()
            self._changed = True
            self.load_data()
            messagebox.showinfo("Success", "Company industry overrides cleared.", parent=self)

    # ------------------------------------------------------------------
    # Skills logic
    # ------------------------------------------------------------------
    def apply_skills_filter(self):
        q = self.skill_search_var.get().strip().lower()
        only_with = bool(self.has_jd_or_skills_var.get())
        rows = []
        for a in self._all_apps:
            stored = parse_stored_skills(a.get("extracted_skills"))
            has_jd = bool((a.get("job_description") or "").strip())
            if only_with and not (has_jd or stored):
                continue
            comp = a.get("company_name") or ""
            role = a.get("role_name") or ""
            sk_str = ", ".join(stored)
            if q and q not in comp.lower() and q not in role.lower() and q not in sk_str.lower():
                continue
            rows.append(a)
        self._filtered_apps = rows
        self.skills_page = 1
        self._render_skills_page()

    def _render_skills_page(self):
        for w in self.skill_row_widgets:
            w.destroy()
        self.skill_row_widgets.clear()

        if not self._filtered_apps:
            lbl = ctk.CTkLabel(self.skills_grid_frame, text="No applications match the current filter.", text_color="gray")
            lbl.grid(row=1, column=0, columnspan=3, pady=30)
            self.skill_row_widgets.append(lbl)
            self.sk_page_lbl.configure(text="Page 1 of 1 (0)")
            self.sk_prev_btn.configure(state="disabled")
            self.sk_next_btn.configure(state="disabled")
            return

        total_pages = max(1, math.ceil(len(self._filtered_apps) / self.SKILLS_PAGE_SIZE))
        self.skills_page = max(1, min(self.skills_page, total_pages))
        start = (self.skills_page - 1) * self.SKILLS_PAGE_SIZE
        slice_rows = self._filtered_apps[start:start + self.SKILLS_PAGE_SIZE]

        for idx, app in enumerate(slice_rows):
            row_num = start + idx + 1
            comp = app.get("company_name") or ""
            role = app.get("role_name") or ""
            jd = (app.get("job_description") or "").strip()
            tag = " [JD]" if jd else ""
            title = f"#{row_num}  {comp[:22]} — {role[:26]}{tag}"
            lbl = ctk.CTkLabel(self.skills_grid_frame, text=title, anchor="w")
            lbl.grid(row=idx + 1, column=0, sticky="ew", padx=10, pady=3)

            stored = parse_stored_skills(app.get("extracted_skills"))
            offline_hint = ""
            if not stored and (jd or role):
                detected = extract_skills_offline(jd, role)
                if detected:
                    offline_hint = "Auto: " + ", ".join(detected[:6])

            entry = ctk.CTkEntry(
                self.skills_grid_frame,
                placeholder_text=offline_hint or "e.g. Python, SQL, Databricks",
            )
            if stored:
                entry.insert(0, ", ".join(stored))
            entry.grid(row=idx + 1, column=1, sticky="ew", padx=10, pady=3)

            action_box = ctk.CTkFrame(self.skills_grid_frame, fg_color="transparent")
            action_box.grid(row=idx + 1, column=2, padx=6, pady=3)
            save_btn = ctk.CTkButton(
                action_box, text="Save", width=50, height=26,
                fg_color="#10B981", hover_color="#059669",
                command=lambda a_obj=app, ent=entry: self.on_save_app_skills(a_obj, ent.get())
            )
            clr_btn = ctk.CTkButton(
                action_box, text="✕", width=28, height=26,
                fg_color="#C42B1C", hover_color="#8F1F14",
                command=lambda a_obj=app, ent=entry: self.on_clear_app_skills(a_obj, ent)
            )
            save_btn.pack(side="left", padx=(0, 4))
            clr_btn.pack(side="left")
            self.skill_row_widgets.extend([lbl, entry, action_box])

        self.sk_page_lbl.configure(text=f"Page {self.skills_page} of {total_pages} ({len(self._filtered_apps)})")
        self.sk_prev_btn.configure(state="disabled" if self.skills_page == 1 else "normal")
        self.sk_next_btn.configure(state="disabled" if self.skills_page == total_pages else "normal")

    def on_save_app_skills(self, app_obj, raw_text):
        skills_list = [s.strip() for s in (raw_text or "").split(",") if s.strip()]
        cleaned = update_application_skills(app_obj["id"], skills_list)
        app_obj["extracted_skills"] = json.dumps(cleaned) if cleaned else None
        self._changed = True
        self._update_skills_summary()

    def on_clear_app_skills(self, app_obj, entry=None):
        update_application_skills(app_obj["id"], [])
        app_obj["extracted_skills"] = None
        if entry:
            entry.delete(0, "end")
        self._changed = True
        self._update_skills_summary()

    def on_global_skill_update(self):
        old_sk = self.old_skill_var.get().strip()
        new_sk = self.new_skill_var.get().strip()
        if not old_sk:
            messagebox.showwarning("Missing Skill", "Enter the existing skill name to rename or delete.", parent=self)
            return
        action_desc = f"rename '{old_sk}' to '{new_sk}'" if new_sk else f"DELETE '{old_sk}'"
        if not messagebox.askyesno("Confirm Global Skill Edit", f"Are you sure you want to {action_desc} across all saved applications?", parent=self):
            return
        updated = rename_or_delete_skill_globally(old_sk, new_sk if new_sk else None)
        self.old_skill_var.set("")
        self.new_skill_var.set("")
        self._changed = True
        self.load_data()
        messagebox.showinfo("Updated", f"Updated {updated} application record(s).", parent=self)

    def prev_skills_page(self):
        if self.skills_page > 1:
            self.skills_page -= 1
            self._render_skills_page()

    def next_skills_page(self):
        total_pages = max(1, math.ceil(len(self._filtered_apps) / self.SKILLS_PAGE_SIZE))
        if self.skills_page < total_pages:
            self.skills_page += 1
            self._render_skills_page()

    def on_close(self):
        if self.on_close_callback:
            self.on_close_callback()
        self.destroy()
