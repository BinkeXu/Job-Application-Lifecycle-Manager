import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import customtkinter as ctk

from ..core.database import (
    get_applications,
    get_all_role_mappings,
    get_all_company_industries,
    get_detailed_analytics,
    save_ai_classifications,
    mark_stale_applied_as_ghosted,
    backfill_disk_jds,
)
from ..core.strategy import (
    build_ai_classification_prompt,
    build_jd_skills_prompt,
    parse_ai_classification_json,
    format_markdown_report,
)
from ..utils.window_mgr import open_singleton_window


def _configure_treeview_style(is_dark: bool):
    """Configures a crisp dark/light-matched ttk.Treeview style (renders 1,000+ rows in <10ms)."""
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    if is_dark:
        bg = "#1F2937"
        alt_bg = "#273244"
        fg = "#F3F4F6"
        head_bg = "#111827"
        head_fg = "#E5E7EB"
        sel_bg = "#2563EB"
        sel_fg = "#FFFFFF"
    else:
        bg = "#FFFFFF"
        alt_bg = "#F3F4F6"
        fg = "#111827"
        head_bg = "#E5E7EB"
        head_fg = "#111827"
        sel_bg = "#3B8ED0"
        sel_fg = "#FFFFFF"

    style.configure(
        "JALM.Treeview",
        background=bg,
        fieldbackground=bg,
        foreground=fg,
        rowheight=28,
        borderwidth=0,
        font=("Arial", 10),
    )
    style.configure(
        "JALM.Treeview.Heading",
        background=head_bg,
        foreground=head_fg,
        relief="flat",
        font=("Arial", 10, "bold"),
        padding=(6, 6),
    )
    style.map(
        "JALM.Treeview",
        background=[("selected", sel_bg)],
        foreground=[("selected", sel_fg)],
    )
    style.map(
        "JALM.Treeview.Heading",
        background=[("active", sel_bg)],
        foreground=[("active", "#FFFFFF")],
    )
    return alt_bg


class ReportHelpDialog(ctk.CTkToplevel):
    """Scrollable plain-English guide explaining every Report header and formula."""
    SECTIONS = [
        ("Overview & Funnel", [
            ("Total Applications", "All applications created inside the selected timeframe."),
            ("Pace (apps / week)", "Total Applications divided by weeks spanned in the timeframe (minimum 1 week)."),
            ("Response Rate", "Applications that received at least an OA, HR Call, Interview, or Offer ÷ Total Applications × 100."),
            ("Interview Rate (ever reached)", "Applications whose Highest Stage reached Interviewed or Offer ÷ Total Applications × 100. Stays accurate even if later marked Rejected or Ghosted."),
            ("Offer Rate", "Applications that reached Offer ÷ Total Applications × 100."),
            ("Interview → Offer %", "Offers ÷ Interviews (ever reached) × 100."),
            ("Stale 'Applied' (>30d)", "Applications still stuck in 'Applied' for more than 30 days with no update."),
            ("Unclassified / Without skills", "Unclassified roles (neither saved override nor offline keyword match), unclassified companies (resolved to 'Other / Uncategorised'), and apps with neither a saved JD nor saved skills."),
        ]),
        ("Strategy Matrix (Role, Seniority, Industry, CV Template)", [
            ("#", "Display rank (1..N) in the current sorted order. Re-numbers automatically whenever you sort."),
            ("Applied & Share %", "Number of applications in that group, and its percentage of Total Applications."),
            ("Responses & Resp %", "Count reaching OA, HR Call, Interviewed, or Offer, divided by Applied in that group × 100."),
            ("Interviews & Int %", "Count ever reaching Interviewed or Offer, divided by Applied in that group × 100."),
            ("Offers", "Total offers received in that group."),
            ("Fit Signal", "Strong (Offer): ≥1 offer  •  Low Data: <3 apps  •  Strong: Resp % ≥ max(baseline + 3%, 12%)  •  Average: Resp % ≥ max(baseline − 3%, 5%)  •  Low ROI: below Average."),
        ]),
        ("Skills & Weaknesses", [
            ("#", "Display rank (1..N) in the current sorted order."),
            ("Roles Req. / Roles Requiring", "How many applications/roles require that skill (merged from saved extracted skills + offline JD regex scan; role-title fallback used inside the per-role table when JD is empty)."),
            ("% Role", "Roles Req. ÷ apps with skills in that role category × 100. Level: Core ≥40%  •  Common ≥20%  •  Niche <20%."),
            ("Callbacks & Callback %", "Of the roles requiring that skill, how many reached OA/HR/Interview/Offer (and that percentage)."),
            ("Signal", "Strength: ≥2 apps & Callback % ≥ max(baseline + 5%, 20%)  •  Potential Gap: ≥2 apps & Callback % ≤ max(baseline − 5%, 5%)  •  Watch: ≥2 apps between those thresholds  •  1 App: single sample."),
        ]),
        ("Pipeline & Companies", [
            ("Best Stage", "Highest milestone ever reached (Applied → OA → HR Call → Interviewed → Offer). Never drops when later marked Rejected/Ghosted."),
            ("Current", "Current status dropdown value on the Dashboard."),
            ("Notes", "Count of interview log entries saved for that application."),
            ("Latest", "Most recent application date for that company."),
        ]),
    ]

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Report Metrics & Formulas Guide")
        self.geometry("760x660")
        self.minsize(620, 480)
        self.resizable(True, True)

        self.update_idletasks()
        try:
            x = max(0, parent.winfo_rootx() + (parent.winfo_width() // 2) - 380)
            y = max(0, parent.winfo_rooty() + (parent.winfo_height() // 2) - 330)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(14, 6))
        ctk.CTkLabel(header, text="❓ Report Metrics & Calculation Guide", font=("Arial", 18, "bold")).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="Plain-English explanation of every column header, percentage, and signal badge in this report.",
            font=("Arial", 11, "italic"), text_color="gray",
        ).pack(anchor="w", pady=(2, 0))

        scroll = ctk.CTkScrollableFrame(self)
        scroll.pack(fill="both", expand=True, padx=20, pady=(4, 10))

        for section_title, items in self.SECTIONS:
            card = ctk.CTkFrame(scroll)
            card.pack(fill="x", pady=6, padx=4)
            ctk.CTkLabel(card, text=section_title, font=("Arial", 14, "bold"), text_color="#3B8ED0").pack(anchor="w", padx=12, pady=(10, 4))
            for name, desc in items:
                row = ctk.CTkFrame(card, fg_color="transparent")
                row.pack(fill="x", padx=12, pady=3)
                ctk.CTkLabel(row, text=f"• {name}:", font=("Arial", 11, "bold"), width=185, anchor="w").pack(side="left", anchor="n")
                ctk.CTkLabel(row, text=desc, font=("Arial", 11), anchor="w", justify="left", wraplength=480).pack(side="left", fill="x", expand=True)
            ctk.CTkFrame(card, height=6, fg_color="transparent").pack()

        ctk.CTkButton(self, text="Close", width=110, fg_color="gray", command=self.destroy).pack(side="bottom", pady=(0, 14))


class ImportAIJsonDialog(ctk.CTkToplevel):
    """Modal for pasting external AI JSON (roles, industries, custom skills) back into JALM."""
    def __init__(self, parent, on_imported_callback):
        super().__init__(parent)
        self.title("Import AI Classification JSON")
        self.geometry("680x520")
        self.minsize(540, 400)
        self.on_imported_callback = on_imported_callback

        self.update_idletasks()
        try:
            x = max(0, parent.winfo_rootx() + (parent.winfo_width() // 2) - 340)
            y = max(0, parent.winfo_rooty() + (parent.winfo_height() // 2) - 260)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

        self.transient(parent)
        self.grab_set()
        self.setup_ui()

    def setup_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(15, 8))
        ctk.CTkLabel(header, text="📥 Paste AI Classification Output", font=("Arial", 17, "bold")).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text=(
                "Paste the JSON reply (or the whole AI message — markdown fences are stripped automatically). "
                "Supports roles, company industries, and custom JD skills not in the built-in list."
            ),
            font=("Arial", 11),
            text_color="gray",
            wraplength=630,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

        self.textbox = ctk.CTkTextbox(self, font=("Consolas", 11), wrap="word")
        self.textbox.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 10))
        self.textbox.focus_set()

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 15))
        ctk.CTkButton(footer, text="Cancel", width=100, fg_color="gray", command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            footer, text="Parse & Import", width=150,
            fg_color="#10B981", hover_color="#059669",
            command=self.on_import
        ).pack(side="right")

    def on_import(self):
        raw = self.textbox.get("1.0", "end-1c").strip()
        if not raw:
            messagebox.showwarning("Empty Input", "Please paste the AI JSON response first.", parent=self)
            return

        parsed = parse_ai_classification_json(raw)
        has_data = bool(parsed["roles"] or parsed["industries"] or parsed["skills"])
        if not has_data:
            warn_text = "\n".join(parsed["warnings"][:5]) if parsed["warnings"] else "No valid entries found."
            messagebox.showerror("Import Failed", f"Could not import any classifications:\n\n{warn_text}", parent=self)
            return

        counts = save_ai_classifications(parsed)
        msg = (
            f"Imported successfully!\n\n"
            f"• Role mappings saved: {counts['roles_saved']}\n"
            f"• Company industries saved: {counts['industries_saved']}\n"
            f"• Applications updated with skills: {counts['skills_saved']}"
        )
        if parsed["warnings"]:
            msg += f"\n\nWarnings ({len(parsed['warnings'])}):\n" + "\n".join(parsed["warnings"][:4])
        messagebox.showinfo("AI Import Complete", msg, parent=self)

        if self.on_imported_callback:
            self.on_imported_callback()
        self.destroy()


class ReportDialog(ctk.CTkToplevel):
    """
    Fast, readable 4-Tab Strategic Job Search Report powered by ttk.Treeview tables:
      1. Overview & Funnel (KPIs, visual funnel, bottleneck diagnosis, stale cleanup)
      2. Strategy Matrix (Role, Seniority, Industry, CV Template conversion tables)
      3. Skills & Weaknesses (JD coverage, High-Demand Skills by Role, Skill Gaps + AI custom skills)
      4. Pipeline & Companies (Milestone details + searchable Companies table)
    """
    def __init__(self, parent, metrics, date_range_text, start_date=None, end_date=None):
        super().__init__(parent)
        self.date_range_text = date_range_text
        self.start_date = start_date
        self.end_date = end_date
        self.metrics = metrics or {}

        self.title(f"Strategic Analytics Report ({date_range_text})")
        self.geometry("1160x820")
        self.minsize(920, 650)
        self.resizable(True, True)

        self.update_idletasks()
        try:
            x = max(0, parent.winfo_rootx() + (parent.winfo_width() // 2) - 580)
            y = max(0, parent.winfo_rooty() + (parent.winfo_height() // 2) - 410)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

        try:
            self._is_dark = (str(ctk.get_appearance_mode()).lower() == "dark")
        except Exception:
            self._is_dark = True
        self._alt_row_bg = _configure_treeview_style(self._is_dark)

        self._tree_sort_state = {}
        self.setup_ui()
        self.render_metrics()

    def setup_ui(self):
        # 1. Top Header & Action Bar
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(14, 6))

        left = ctk.CTkFrame(header, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(left, text="📊 Strategic Job Search Report", font=("Arial", 20, "bold")).pack(anchor="w")
        self.lbl_subtitle = ctk.CTkLabel(
            left,
            text=f"Timeframe: {self.date_range_text}",
            font=("Arial", 12),
            text_color="#3B8ED0",
        )
        self.lbl_subtitle.pack(anchor="w")

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.pack(side="right")

        self.btn_copy_prompt = ctk.CTkButton(
            actions, text="📋 Copy AI Prompt", width=135, height=32,
            fg_color="#8B5CF6", hover_color="#7C3AED",
            command=self.on_copy_ai_prompt
        )
        self.btn_copy_prompt.pack(side="left", padx=4)

        self.btn_import_ai = ctk.CTkButton(
            actions, text="📥 Import AI JSON", width=130, height=32,
            fg_color="#0891B2", hover_color="#0E7490",
            command=self.on_open_import_dialog
        )
        self.btn_import_ai.pack(side="left", padx=4)

        self.btn_edit_data = ctk.CTkButton(
            actions, text="✏️ Edit Data", width=105, height=32,
            fg_color="#374151", hover_color="#4B5563",
            command=self.on_open_data_editor
        )
        self.btn_edit_data.pack(side="left", padx=4)

        self.btn_export_md = ctk.CTkButton(
            actions, text="💾 Export Markdown", width=135, height=32,
            fg_color="#10B981", hover_color="#059669",
            command=self.on_export_markdown
        )
        self.btn_export_md.pack(side="left", padx=4)

        self.btn_help = ctk.CTkButton(
            actions, text="?", width=34, height=32,
            font=("Arial", 14, "bold"),
            fg_color="#4B5563", hover_color="#374151",
            command=self.on_open_help
        )
        self.btn_help.pack(side="left", padx=(4, 0))

        # 2. Tabbed Body
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=20, pady=(4, 10))

        self.tab_overview = self.tabs.add("Overview & Funnel")
        self.tab_strategy = self.tabs.add("Strategy Matrix")
        self.tab_skills = self.tabs.add("Skills & Weaknesses")
        self.tab_pipeline = self.tabs.add("Pipeline & Companies")

        # 3. Bottom Bar (keeps self.close_btn for AnalyticsSummaryDialog lifecycle hook)
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=20, pady=(0, 14))
        self.lbl_footer_tip = ctk.CTkLabel(
            footer,
            text="Tip: Click any table column header to sort. No Ollama needed — use Copy AI Prompt + Import AI JSON with any AI chat.",
            font=("Arial", 11, "italic"),
            text_color="gray",
        )
        self.lbl_footer_tip.pack(side="left")

        self.close_btn = ctk.CTkButton(
            footer, text="Close Report", width=130,
            fg_color="gray", hover_color="#4B4B4B",
            command=self.destroy
        )
        self.close_btn.pack(side="right")

    def _clear_tab(self, tab):
        for w in tab.winfo_children():
            w.destroy()

    def _create_kpi_card(self, parent, title, value, color, subtitle=""):
        card = ctk.CTkFrame(parent, fg_color=color, corner_radius=10, height=92)
        card.pack(side="left", fill="both", expand=True, padx=5)
        card.pack_propagate(False)
        ctk.CTkLabel(card, text=title, text_color="white", font=("Arial", 12)).pack(pady=(9, 1))
        ctk.CTkLabel(card, text=str(value), text_color="white", font=("Arial", 24, "bold")).pack(pady=(0, 1))
        if subtitle:
            ctk.CTkLabel(card, text=subtitle, text_color="#E0E7FF", font=("Arial", 10)).pack(pady=(0, 6))

    def _create_treeview(self, parent, columns, rows, height=10):
        """
        Creates a fast, sortable ttk.Treeview with vertical scrollbar and zebra striping.
        columns: list of (key, heading, width, anchor)
        """
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        wrap.grid_columnconfigure(0, weight=1)
        wrap.grid_rowconfigure(0, weight=1)

        col_keys = [c[0] for c in columns]
        tree = ttk.Treeview(wrap, columns=col_keys, show="headings", height=height, style="JALM.Treeview")

        for key, heading, width, anchor in columns:
            tree.heading(key, text=heading, command=lambda k=key, t=tree: self._sort_treeview(t, k))
            tree.column(key, width=width, anchor=anchor, stretch=(anchor == "w"))

        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        try:
            tree.tag_configure("odd", background=self._alt_row_bg)
            tree.tag_configure("strong", foreground="#10B981")
            tree.tag_configure("warn", foreground="#F59E0B")
            tree.tag_configure("bad", foreground="#EF4444")
        except Exception:
            pass

        self._populate_treeview(tree, rows)
        return tree

    def _populate_treeview(self, tree, rows):
        """Populates rows where each row is either a tuple or (tuple, tag_name)."""
        try:
            existing = tree.get_children()
            if existing:
                tree.delete(*existing)
        except Exception:
            pass

        for idx, item in enumerate(rows):
            if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], (tuple, list)) and isinstance(item[1], str):
                vals, tag = item
                tags = (tag, "odd") if idx % 2 else (tag,)
            else:
                vals = item
                tags = ("odd",) if idx % 2 else ()
            tree.insert("", "end", values=vals, tags=tags)

    def _sort_treeview(self, tree, col_key):
        state_key = (id(tree), col_key)
        reverse = self._tree_sort_state.get(state_key, True)
        self._tree_sort_state[state_key] = not reverse

        items = []
        for iid in tree.get_children(""):
            raw = tree.set(iid, col_key)
            cleaned = str(raw).replace("%", "").replace(",", "").strip()
            try:
                sort_val = (0, float(cleaned))
            except ValueError:
                sort_val = (1, str(raw).lower())
            items.append((sort_val, iid))

        items.sort(key=lambda x: x[0], reverse=reverse)
        has_rank = "rank" in tuple(tree["columns"])
        for idx, (_, iid) in enumerate(items):
            tree.move(iid, "", idx)
            if has_rank:
                tree.set(iid, "rank", str(idx + 1))
            existing_tags = [t for t in tree.item(iid, "tags") if t != "odd"]
            if idx % 2:
                existing_tags.append("odd")
            tree.item(iid, tags=tuple(existing_tags))

    def render_metrics(self):
        """Renders all 4 strategic tabs from self.metrics."""
        m = self.metrics
        total = m.get("total_apps", 0)
        pace = m.get("weekly_pace", 0.0)
        unmapped = m.get("unmapped_roles_count", 0)
        uncat = m.get("uncategorised_companies_count", 0)
        jd_cov = m.get("jd_coverage", {})
        without_skills = max(0, total - jd_cov.get("with_skills", 0))
        extra = f"  •  Pace: {pace:.1f}/wk"
        extra += f"  •  Unclassified: {unmapped} roles, {uncat} companies  •  Without skills: {without_skills}/{total}"
        self.lbl_subtitle.configure(text=f"Timeframe: {self.date_range_text}{extra}")

        self._render_overview_tab()
        self._render_strategy_tab()
        self._render_skills_tab()
        self._render_pipeline_tab()

    def _render_overview_tab(self):
        tab = self.tab_overview
        self._clear_tab(tab)
        m = self.metrics
        total = m.get("total_apps", 0)
        resp_count = m.get("response_count", 0)
        resp_rate = m.get("response_rate", 0.0)
        interviewed = m.get("interviews_secured", 0)
        int_rate = m.get("interview_rate", (interviewed / total * 100) if total > 0 else 0.0)
        offers = m.get("offers_count", 0)
        offer_rate = m.get("offer_rate", (offers / total * 100) if total > 0 else 0.0)
        int_to_offer = m.get("interview_success_rate", (offers / interviewed * 100) if interviewed > 0 else 0.0)
        stale_30d = m.get("stale_applied_30d", 0)

        # 1. KPI Row
        kpi_row = ctk.CTkFrame(tab, fg_color="transparent")
        kpi_row.pack(fill="x", padx=10, pady=(10, 12))
        self._create_kpi_card(kpi_row, "Total Applications", total, "#3B8ED0", f"{m.get('weekly_pace', 0.0):.1f} apps / week")
        self._create_kpi_card(kpi_row, "Response Rate", f"{resp_rate:.1f}%", "#0891B2", f"{resp_count} of {total} (OA / HR / Int)")
        self._create_kpi_card(kpi_row, "Interview Rate", f"{int_rate:.1f}%", "#8B5CF6", f"{interviewed} of {total} ever reached")
        self._create_kpi_card(kpi_row, "Offer Rate", f"{offer_rate:.1f}%", "#10B981", f"{offers} offer(s)  •  {int_to_offer:.1f}% from Int")

        # 2. Split: Cumulative Funnel (left) + Bottleneck Diagnosis (right)
        body = ctk.CTkFrame(tab, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        funnel_card = ctk.CTkFrame(body)
        funnel_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=4)
        ctk.CTkLabel(funnel_card, text="Cumulative Funnel (Highest Stage Reached)", font=("Arial", 14, "bold")).pack(anchor="w", padx=15, pady=(12, 6))

        funnel = m.get("funnel_reached", {})
        stages = [
            ("Applied", funnel.get("Applied", total), "#3B8ED0"),
            ("Screened In (OA/HR/Int)", funnel.get("Screened In", resp_count), "#0891B2"),
            ("OA (Current/Best)", funnel.get("OA", m.get("oa_count", 0)), "#06B6D4"),
            ("HR Call (Current/Best)", funnel.get("HR Call", m.get("hr_call_count", 0)), "#DB2777"),
            ("Interviewed (Ever)", funnel.get("Interviewed", interviewed), "#8B5CF6"),
            ("Offer", funnel.get("Offer", offers), "#10B981"),
        ]
        for label, count, color in stages:
            ratio = (count / total) if total > 0 else 0.0
            row = ctk.CTkFrame(funnel_card, fg_color="transparent")
            row.pack(fill="x", padx=15, pady=5)
            top = ctk.CTkFrame(row, fg_color="transparent")
            top.pack(fill="x")
            ctk.CTkLabel(top, text=label, font=("Arial", 12, "bold")).pack(side="left")
            ctk.CTkLabel(top, text=f"{count}  ({ratio * 100:.1f}%)", font=("Arial", 12)).pack(side="right")
            bar = ctk.CTkProgressBar(row, height=12, progress_color=color)
            bar.pack(fill="x", pady=(3, 0))
            bar.set(max(0.0, min(1.0, ratio)))

        if stale_30d > 0:
            ctk.CTkButton(
                funnel_card,
                text=f"🧹 Mark {stale_30d} Stale 'Applied' (>30d) as Ghosted",
                fg_color="#D97706", hover_color="#B45309", height=32,
                command=lambda: self.on_mark_stale_ghosted(stale_30d),
            ).pack(fill="x", padx=15, pady=(14, 10))

        diag_card = ctk.CTkFrame(body)
        diag_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=4)
        ctk.CTkLabel(diag_card, text="Strategic Diagnosis & Next Steps", font=("Arial", 14, "bold")).pack(anchor="w", padx=15, pady=(12, 6))

        diag_scroll = ctk.CTkScrollableFrame(diag_card, fg_color="transparent")
        diag_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        level_colors = {"warning": "#D97706", "good": "#10B981", "info": "#3B8ED0"}
        for item in m.get("diagnosis", []):
            accent = level_colors.get(item.get("level"), "#3B8ED0")
            box = ctk.CTkFrame(diag_scroll, border_width=1, border_color=accent)
            box.pack(fill="x", pady=5, padx=4)
            ctk.CTkLabel(
                box, text=item.get("title", ""), font=("Arial", 12, "bold"),
                text_color=accent, anchor="w", justify="left", wraplength=440
            ).pack(anchor="w", padx=12, pady=(8, 2))
            ctk.CTkLabel(
                box, text=item.get("detail", ""), font=("Arial", 11),
                anchor="w", justify="left", wraplength=440
            ).pack(anchor="w", padx=12, pady=(0, 8))

    def _render_strategy_tab(self):
        tab = self.tab_strategy
        self._clear_tab(tab)
        m = self.metrics

        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 6))
        ctk.CTkLabel(top, text="View Strategy Breakdown:", font=("Arial", 13, "bold")).pack(side="left", padx=(0, 10))

        self.strategy_map = {
            "By Role Category": m.get("by_role_strategy", []),
            "By Seniority Level": m.get("by_seniority_strategy", []),
            "By Industry": m.get("by_industry_strategy", []),
            "By CV Template": m.get("by_cv_template_strategy", []),
        }
        self.strategy_seg = ctk.CTkSegmentedButton(
            top,
            values=list(self.strategy_map.keys()),
            command=self._update_strategy_table,
        )
        self.strategy_seg.set("By Role Category")
        self.strategy_seg.pack(side="left")

        self.strategy_count_lbl = ctk.CTkLabel(top, text="", font=("Arial", 12, "bold"), text_color="#3B8ED0")
        self.strategy_count_lbl.pack(side="right", padx=(10, 4))

        self.strategy_hint = ctk.CTkLabel(
            tab,
            text="Tip: Compare Response % and Interview % (not just volume) to spot where to focus your effort.",
            font=("Arial", 11, "italic"), text_color="gray", anchor="w"
        )
        self.strategy_hint.pack(fill="x", padx=12, pady=(0, 6))

        columns = [
            ("rank", "#", 40, "e"),
            ("group", "Group", 270, "w"),
            ("applied", "Applied", 76, "e"),
            ("share", "Share %", 76, "e"),
            ("responses", "Responses", 86, "e"),
            ("resp_rate", "Resp %", 76, "e"),
            ("interviews", "Interviews", 86, "e"),
            ("int_rate", "Int %", 76, "e"),
            ("offers", "Offers", 65, "e"),
            ("fit", "Fit Signal", 120, "center"),
        ]
        self.strategy_tree = self._create_treeview(tab, columns, [], height=18)
        self._update_strategy_table("By Role Category")

    def _update_strategy_table(self, choice):
        rows_data = self.strategy_map.get(choice, [])
        noun_map = {
            "By Role Category": "Role Categories",
            "By Seniority Level": "Seniority Levels",
            "By Industry": "Industries",
            "By CV Template": "CV Templates",
        }
        self.strategy_count_lbl.configure(text=f"{len(rows_data)} {noun_map.get(choice, 'Groups')}")
        if choice == "By Industry":
            self.strategy_hint.configure(
                text="Tip: Offline keywords cover obvious employers. Click 'Copy AI Prompt' → 'Import AI JSON' to classify unknown companies."
            )
        elif choice == "By CV Template":
            self.strategy_hint.configure(
                text="Tip: Shows which CV template name performs best (existing records created before tracking appear under 'Default')."
            )
        else:
            self.strategy_hint.configure(
                text="Tip: Compare Response % and Interview % (not just volume) to spot where to focus your effort."
            )

        tree_rows = []
        for rank, r in enumerate(rows_data, 1):
            fit = r["fit"]
            tag = "strong" if "Strong" in fit else ("bad" if fit == "Low ROI" else "")
            vals = (
                rank,
                r["group"],
                r["applied"],
                f"{r['share_pct']:.1f}%",
                r["responses"],
                f"{r['response_rate']:.1f}%",
                r["interviews"],
                f"{r['interview_rate']:.1f}%",
                r["offers"],
                fit,
            )
            tree_rows.append((vals, tag) if tag else vals)
        self._populate_treeview(self.strategy_tree, tree_rows)

    def _render_skills_tab(self):
        tab = self.tab_skills
        self._clear_tab(tab)
        m = self.metrics
        jd_cov = m.get("jd_coverage", {})
        with_jd = jd_cov.get("with_jd", 0)
        with_skills = jd_cov.get("with_skills", with_jd)
        total = jd_cov.get("total", m.get("total_apps", 0))

        # Coverage Banner
        banner = ctk.CTkFrame(tab)
        banner.pack(fill="x", padx=10, pady=(8, 8))
        cov_color = "#10B981" if with_jd >= 10 else "#D97706"
        ctk.CTkLabel(
            banner,
            text=f"JD Coverage: {with_jd}/{total} apps ({jd_cov.get('pct', 0.0):.1f}%)  •  Apps with Extracted/AI Skills: {with_skills}",
            font=("Arial", 12, "bold"), text_color=cov_color
        ).pack(side="left", padx=12, pady=8)

        ctk.CTkButton(
            banner, text="📂 Import JDs from Disk", width=165, height=28,
            fg_color="#374151", hover_color="#4B5563",
            command=self.on_backfill_jds
        ).pack(side="right", padx=(6, 10), pady=6)

        ctk.CTkButton(
            banner, text="📋 Copy JD Skills Prompt", width=175, height=28,
            fg_color="#8B5CF6", hover_color="#7C3AED",
            command=self.on_copy_jd_skills_prompt
        ).pack(side="right", padx=4, pady=6)

        ctk.CTkLabel(
            tab,
            text=(
                "How to extract skills with external AI:  "
                "1. Click 'Copy JD Skills Prompt'  →  2. Paste into ChatGPT / Gemini / Claude  →  "
                "3. Click 'Import AI JSON' & paste the reply."
            ),
            font=("Arial", 11, "italic"), text_color="#9CA3AF", anchor="w", wraplength=1060, justify="left"
        ).pack(fill="x", padx=12, pady=(0, 6))

        if with_jd < 5:
            ctk.CTkLabel(
                tab,
                text=(
                    "Note: Few applications have saved Job Descriptions yet. Skill-gap accuracy improves rapidly as you save JDs "
                    "and import custom AI-extracted skills (including skills not in the built-in dictionary)."
                ),
                font=("Arial", 11, "italic"), text_color="gray", anchor="w", wraplength=1040, justify="left"
            ).pack(fill="x", padx=12, pady=(0, 6))

        split = ctk.CTkFrame(tab, fg_color="transparent")
        split.pack(fill="both", expand=True, padx=10, pady=(0, 4))
        split.grid_columnconfigure(0, weight=1)
        split.grid_columnconfigure(1, weight=1)
        split.grid_rowconfigure(0, weight=1)

        # Left: High-Demand Skills by Role Category
        role_panel = ctk.CTkFrame(split)
        role_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        rhead = ctk.CTkFrame(role_panel, fg_color="transparent")
        rhead.pack(fill="x", padx=10, pady=(10, 6))
        self.role_skills_title_lbl = ctk.CTkLabel(rhead, text="High-Demand Skills by Role", font=("Arial", 13, "bold"))
        self.role_skills_title_lbl.pack(side="left")

        self._skills_by_role = m.get("skills_by_role", {})
        role_names = sorted(self._skills_by_role.keys(), key=lambda k: -sum(x["demand"] for x in self._skills_by_role[k]))
        self.role_skill_var = ctk.StringVar(value=role_names[0] if role_names else "None")
        self.role_skill_menu = ctk.CTkOptionMenu(
            rhead,
            values=role_names if role_names else ["None"],
            variable=self.role_skill_var,
            command=self._update_role_skills_tree,
            width=210,
        )
        self.role_skill_menu.pack(side="right")

        role_cols = [
            ("rank", "#", 36, "e"),
            ("skill", "Skill", 160, "w"),
            ("demand", "Roles Req.", 78, "e"),
            ("pct_role", "% Role", 68, "e"),
            ("cb_rate", "Callback %", 82, "e"),
            ("signal", "Level", 72, "center"),
        ]
        self.role_skills_tree = self._create_treeview(role_panel, role_cols, [], height=14)
        if role_names:
            self._update_role_skills_tree(role_names[0])

        # Right: Overall Skill Gaps & Proven Strengths (JD + custom AI skills)
        skill_gaps_list = m.get("skill_gaps", [])
        gap_panel = ctk.CTkFrame(split)
        gap_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        ctk.CTkLabel(
            gap_panel,
            text=f"Skill Gaps & Strengths ({len(skill_gaps_list)} Skills)",
            font=("Arial", 13, "bold")
        ).pack(anchor="w", padx=12, pady=(10, 6))
        gap_cols = [
            ("rank", "#", 36, "e"),
            ("skill", "Skill", 160, "w"),
            ("demand", "Roles Requiring", 102, "e"),
            ("callbacks", "Callbacks", 68, "e"),
            ("cb_rate", "Callback %", 80, "e"),
            ("signal", "Signal", 92, "center"),
        ]
        gap_rows = []
        for rank, s in enumerate(skill_gaps_list, 1):
            sig = s["signal"]
            tag = "strong" if sig == "Strength" else ("bad" if sig == "Potential Gap" else "")
            vals = (rank, s["skill"], s["demand"], s["callbacks"], f"{s['callback_rate']:.1f}%", sig)
            gap_rows.append((vals, tag) if tag else vals)
        self.skill_gap_tree = self._create_treeview(gap_panel, gap_cols, gap_rows, height=14)

    def _update_role_skills_tree(self, role_name):
        items = self._skills_by_role.get(role_name, [])
        self.role_skills_title_lbl.configure(text=f"High-Demand Skills ({len(items)} Skills)")
        rows = []
        for rank, s in enumerate(items, 1):
            tag = "strong" if s["signal"] == "Core" else ""
            vals = (rank, s["skill"], s["demand"], f"{s['pct_of_role']:.1f}%", f"{s['callback_rate']:.1f}%", s["signal"])
            rows.append((vals, tag) if tag else vals)
        self._populate_treeview(self.role_skills_tree, rows)

    def _render_pipeline_tab(self):
        tab = self.tab_pipeline
        self._clear_tab(tab)
        m = self.metrics

        split = ctk.CTkFrame(tab, fg_color="transparent")
        split.pack(fill="both", expand=True, padx=10, pady=8)
        split.grid_columnconfigure(0, weight=3)
        split.grid_columnconfigure(1, weight=2)
        split.grid_rowconfigure(0, weight=1)

        # Left: Progressed Pipeline (clean columns, zero "-" placeholders)
        pipe_panel = ctk.CTkFrame(split)
        pipe_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        phead = ctk.CTkFrame(pipe_panel, fg_color="transparent")
        phead.pack(fill="x", padx=10, pady=(10, 6))
        ctk.CTkLabel(phead, text="Progressed Pipeline", font=("Arial", 13, "bold")).pack(side="left")

        self._all_pipeline = m.get("pipeline_details", [])
        self.pipe_filter_var = ctk.StringVar(value="All Progressed")
        ctk.CTkOptionMenu(
            phead,
            values=["All Progressed", "Offer", "Interviewed", "HR Call", "OA"],
            variable=self.pipe_filter_var,
            command=self._filter_pipeline_tree,
            width=145,
        ).pack(side="right")

        pipe_cols = [
            ("stage", "Best Stage", 95, "center"),
            ("company", "Company", 160, "w"),
            ("role", "Role", 210, "w"),
            ("date", "Applied", 85, "center"),
            ("status", "Current", 90, "center"),
            ("notes", "Notes", 55, "e"),
        ]
        self.pipe_tree = self._create_treeview(pipe_panel, pipe_cols, [], height=16)
        self._filter_pipeline_tree("All Progressed")

        # Right: Searchable Companies Table
        comp_panel = ctk.CTkFrame(split)
        comp_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        chead = ctk.CTkFrame(comp_panel, fg_color="transparent")
        chead.pack(fill="x", padx=10, pady=(10, 6))
        ctk.CTkLabel(chead, text="Companies", font=("Arial", 13, "bold")).pack(side="left")

        self._all_companies = m.get("company_summary", [])
        self.comp_search_var = ctk.StringVar()
        comp_entry = ctk.CTkEntry(chead, placeholder_text="Search...", width=150, textvariable=self.comp_search_var)
        comp_entry.pack(side="right")
        comp_entry.bind("<KeyRelease>", lambda e: self._filter_company_tree())

        comp_cols = [
            ("company", "Company", 155, "w"),
            ("industry", "Industry", 125, "w"),
            ("apps", "Apps", 50, "e"),
            ("best", "Best Stage", 85, "center"),
            ("latest", "Latest", 85, "center"),
        ]
        self.comp_tree = self._create_treeview(comp_panel, comp_cols, [], height=16)
        self._filter_company_tree()

    def _filter_pipeline_tree(self, choice):
        rows = []
        for p in self._all_pipeline:
            if choice != "All Progressed" and p["stage"] != choice and p["status"] != choice:
                continue
            tag = "strong" if p["stage"] == "Offer" else ""
            vals = (p["stage"], p["company"], p["role"], p["date"], p["status"], p["notes_count"])
            rows.append((vals, tag) if tag else vals)
        self._populate_treeview(self.pipe_tree, rows)

    def _filter_company_tree(self):
        q = self.comp_search_var.get().strip().lower()
        rows = []
        for c in self._all_companies:
            if q and q not in c["company"].lower() and q not in c["industry"].lower():
                continue
            tag = "strong" if c["best_stage"] == "Offer" else ""
            vals = (c["company"], c["industry"], c["apps"], c["best_stage"], c["latest_date"])
            rows.append((vals, tag) if tag else vals)
        self._populate_treeview(self.comp_tree, rows)

    def refresh_report(self):
        """Re-runs fast analytics query and refreshes all 4 tabs in-place."""
        self.metrics = get_detailed_analytics(self.start_date, self.end_date, skip_llm=True)
        self.render_metrics()

    def on_mark_stale_ghosted(self, count):
        if not messagebox.askyesno(
            "Clean Up Stale Pipeline",
            f"Mark all applications stuck in 'Applied' for more than 30 days as 'Ghosted'?\n\n"
            f"(Currently {count} in this report view.)",
            parent=self
        ):
            return
        updated = mark_stale_applied_as_ghosted(days=30)
        messagebox.showinfo("Pipeline Cleaned", f"Marked {updated} stale application(s) as 'Ghosted'.", parent=self)
        self.refresh_report()

    def on_backfill_jds(self):
        imported = backfill_disk_jds()
        if imported > 0:
            messagebox.showinfo("JDs Imported", f"Imported {imported} job_description.txt file(s) from disk into the database.", parent=self)
            self.refresh_report()
        else:
            messagebox.showinfo("Up to Date", "No additional job_description.txt files found on disk.", parent=self)

    def on_copy_ai_prompt(self):
        apps = get_applications(include_jd=True)
        role_map = {r[0]: r[1] for r in get_all_role_mappings()}
        ind_map = get_all_company_industries()
        prompt_text, counts = build_ai_classification_prompt(apps, role_map, ind_map, summary_metrics=self.metrics)

        self.clipboard_clear()
        self.clipboard_append(prompt_text)
        messagebox.showinfo(
            "AI Prompt Copied",
            f"Prompt copied to clipboard!\n\n"
            f"Included:\n"
            f"• Unclassified roles: {counts['unmapped_roles']}\n"
            f"• Uncategorised companies: {counts['uncategorised_companies']}\n"
            f"• JD excerpts for skill extraction: {counts['jd_excerpts']}\n\n"
            f"Paste it into ChatGPT, Claude, Gemini, or Antigravity, then click 'Import AI JSON' to save the results.",
            parent=self,
        )

    def on_copy_jd_skills_prompt(self):
        """Copies a batched prompt targeting unextracted JDs (20/batch, fuller excerpts)."""
        apps = get_applications(include_jd=True)
        prompt_text, counts = build_jd_skills_prompt(apps, batch_size=20, max_chars=1500, include_already_extracted=False)
        if counts["total_with_jd"] == 0:
            messagebox.showinfo(
                "No Job Descriptions",
                "No applications have saved Job Descriptions yet.\n"
                "Paste JDs when adding apps or click 'Import JDs from Disk' first.",
                parent=self,
            )
            return
        if counts["batch_count"] == 0:
            if not messagebox.askyesno(
                "All JDs Already Extracted",
                f"All {counts['total_with_jd']} JD(s) already have saved skills.\n\n"
                "Copy a fresh prompt to re-extract them anyway?",
                parent=self,
            ):
                return
            prompt_text, counts = build_jd_skills_prompt(apps, batch_size=20, max_chars=1500, include_already_extracted=True)

        self.clipboard_clear()
        self.clipboard_append(prompt_text)
        messagebox.showinfo(
            "JD Skills Prompt Copied",
            f"Copied Batch: {counts['batch_count']} of {counts['total_remaining']} remaining JD(s) "
            f"({counts['total_with_jd']} total with JD).\n\n"
            "Paste into ChatGPT, Claude, Gemini, or Antigravity, then click 'Import AI JSON' to save the extracted skills.",
            parent=self,
        )

    def on_open_help(self):
        open_singleton_window(self, "report_help", lambda: ReportHelpDialog(self))

    def on_open_data_editor(self):
        from .role_mapping_dialog import RoleMappingDialog
        open_singleton_window(self, "data_editor", lambda: RoleMappingDialog(self, on_close_callback=self.refresh_report))

    def on_open_import_dialog(self):
        open_singleton_window(self, "import_ai", lambda: ImportAIJsonDialog(self, on_imported_callback=self.refresh_report))

    def on_export_markdown(self):
        default_name = f"jalm_report_{self.date_range_text.replace(' ', '_').replace('/', '-')}.md"
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Save Markdown Report",
            defaultextension=".md",
            initialfile=default_name,
            filetypes=[("Markdown Files", "*.md"), ("Text Files", "*.txt")],
        )
        if not path:
            return
        md = format_markdown_report(self.metrics, self.date_range_text)
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)
        messagebox.showinfo("Report Exported", f"Saved Markdown report to:\n{path}", parent=self)
