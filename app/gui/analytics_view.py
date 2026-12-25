import customtkinter as ctk
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from tkinter import messagebox
from ..core.database import get_analytics_data, get_daily_status_counts, get_interviews_secured_count
from ..core.config_mgr import is_ai_enabled
from .calendar_dialog import CalendarDialog
from ..utils.window_mgr import open_singleton_window


class AnalyticsDashboard(ctk.CTkToplevel):
    """
    Interactive charts dashboard with:
    - Date filtering & custom calendar picker
    - Theme-aware Matplotlib pie & auto-bucketed stacked bar charts (Day / Week / Month)
    - Working hover tooltips recreated cleanly after every ax.clear()
    """
    def __init__(self, parent, start_date=None, end_date=None):
        super().__init__(parent)
        self.title("Application Analytics")
        self.geometry("1200x800")

        self.setup_ui()
        if start_date is not None or end_date is not None:
            self.start_date_var.set(start_date or "")
            self.end_date_var.set(end_date or "")
        self.refresh_charts()

    def setup_ui(self):
        # 1. Toolbar for Filters
        self.toolbar = ctk.CTkFrame(self)
        self.toolbar.pack(fill="x", padx=10, pady=10)

        ctk.CTkLabel(self.toolbar, text="From:").pack(side="left", padx=5)
        self.start_date_var = ctk.StringVar()
        self.start_entry = ctk.CTkEntry(self.toolbar, placeholder_text="YYYY-MM-DD", width=100, textvariable=self.start_date_var)
        self.start_entry.pack(side="left", padx=5)

        self.btn_cal_start = ctk.CTkButton(self.toolbar, text="📅", width=30, command=lambda: self.open_cal(self.start_date_var, "Select Start Date"))
        self.btn_cal_start.pack(side="left", padx=(0, 5))

        ctk.CTkLabel(self.toolbar, text="To:").pack(side="left", padx=5)
        self.end_date_var = ctk.StringVar()
        self.end_entry = ctk.CTkEntry(self.toolbar, placeholder_text="YYYY-MM-DD", width=100, textvariable=self.end_date_var)
        self.end_entry.pack(side="left", padx=5)

        self.btn_cal_end = ctk.CTkButton(self.toolbar, text="📅", width=30, command=lambda: self.open_cal(self.end_date_var, "Select End Date"))
        self.btn_cal_end.pack(side="left", padx=(0, 5))

        self.apply_btn = ctk.CTkButton(self.toolbar, text="Apply Filter", width=100, command=self.refresh_charts)
        self.apply_btn.pack(side="left", padx=10)

        self.last_7_btn = ctk.CTkButton(self.toolbar, text="Last 7 Days", width=80, fg_color="gray", command=self.set_last_7_days)
        self.last_7_btn.pack(side="left", padx=5)

        self.last_14_btn = ctk.CTkButton(self.toolbar, text="Last 14 Days", width=80, fg_color="gray", command=self.set_last_14_days)
        self.last_14_btn.pack(side="left", padx=5)

        self.last_30_btn = ctk.CTkButton(self.toolbar, text="Last 30 Days", width=90, fg_color="gray", command=self.set_last_30_days)
        self.last_30_btn.pack(side="left", padx=5)

        self.ytd_btn = ctk.CTkButton(self.toolbar, text="YTD", width=50, fg_color="gray", command=self.set_ytd)
        self.ytd_btn.pack(side="left", padx=5)

        self.clear_btn = ctk.CTkButton(self.toolbar, text="All Time", width=80, fg_color="gray", command=self.clear_dates)
        self.clear_btn.pack(side="left", padx=5)

        # Report button & AI flag
        self.report_btn = ctk.CTkButton(self.toolbar, text="📄 View Report", width=105, command=self.open_summary_report)
        self.report_btn.pack(side="right", padx=(5, 10))
        ai_on = is_ai_enabled()
        self.skip_llm_var = ctk.BooleanVar(value=not ai_on)
        self.skip_llm_chk = ctk.CTkCheckBox(self.toolbar, text="Skip AI", variable=self.skip_llm_var, width=80)
        if ai_on:
            self.skip_llm_chk.pack(side="right", padx=(0, 5))

        # 1.5 KPI Summary Strip
        self.kpi_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.kpi_frame.pack(fill="x", padx=10, pady=(0, 5))

        self.kpi_total_lbl = self._create_kpi_card(self.kpi_frame, "Total Apps", "0", "#3B8ED0")
        self.kpi_interviewed_lbl = self._create_kpi_card(self.kpi_frame, "Interviews Secured", "0", "#8B5CF6")
        self.kpi_offers_lbl = self._create_kpi_card(self.kpi_frame, "Offers", "0", "#10B981")
        self.kpi_offer_rate_lbl = self._create_kpi_card(self.kpi_frame, "Offer Rate", "0.0%", "#10B981")
        self.kpi_interview_rate_lbl = self._create_kpi_card(self.kpi_frame, "Interview Rate", "0.0%", "#8B5CF6")

        # 2. Charts Area
        self.charts_frame = ctk.CTkFrame(self)
        self.charts_frame.pack(fill="both", expand=True, padx=10, pady=10)
        self.charts_frame.grid_columnconfigure(0, weight=1)
        self.charts_frame.grid_columnconfigure(1, weight=1)
        self.charts_frame.grid_rowconfigure(0, weight=1)

        self.fig = plt.figure(figsize=(10, 5), dpi=100)
        self.ax1 = self.fig.add_subplot(121)
        self.ax2 = self.fig.add_subplot(122)

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.charts_frame)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.fig.canvas.mpl_connect("motion_notify_event", self.on_hover)

        self.annot = None
        self.annot2 = None

        # 3. Footer
        self.footer_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.footer_frame.pack(side="bottom", fill="x", padx=10, pady=10)

        self.footer_label = ctk.CTkLabel(self.footer_frame, text="", font=("Arial", 12))
        self.footer_label.pack(side="left", padx=10)

        self.settings_btn = ctk.CTkButton(self.footer_frame, text="⚙️ LLM Config", width=110, fg_color="gray", command=self.open_llm_settings)
        if ai_on:
            self.settings_btn.pack(side="right", padx=10)

        self.classifications_btn = ctk.CTkButton(self.footer_frame, text="📋 Edit Classifications", width=150, fg_color="gray", command=self.open_classifications_dialog)
        self.classifications_btn.pack(side="right", padx=10)

        self.set_ytd(refresh=False)

    def _init_tooltips(self, is_dark):
        """Recreates hover annotation artists after ax.clear() so tooltips always stay alive."""
        box_fc = "#1F2937" if is_dark else "#FFFFFF"
        txt_c = "#F9FAFB" if is_dark else "#111827"
        edge_c = "#4B5563" if is_dark else "#9CA3AF"
        self.annot = self.ax1.annotate(
            "", xy=(0, 0), xytext=(18, 18), textcoords="offset points",
            bbox=dict(boxstyle="round,pad=0.35", fc=box_fc, ec=edge_c),
            color=txt_c, arrowprops=dict(arrowstyle="->", color=edge_c), zorder=10
        )
        self.annot.set_visible(False)

        self.annot2 = self.ax2.annotate(
            "", xy=(0, 0), xytext=(18, 18), textcoords="offset points",
            bbox=dict(boxstyle="round,pad=0.35", fc=box_fc, ec=edge_c),
            color=txt_c, arrowprops=dict(arrowstyle="->", color=edge_c), zorder=10
        )
        self.annot2.set_visible(False)

    def _create_kpi_card(self, parent, title, initial_val, color):
        card = ctk.CTkFrame(parent, fg_color=color, corner_radius=8, height=52)
        card.pack(side="left", fill="both", expand=True, padx=4)
        card.pack_propagate(False)
        ctk.CTkLabel(card, text=title, text_color="white", font=("Arial", 11)).pack(pady=(4, 0))
        val_lbl = ctk.CTkLabel(card, text=initial_val, text_color="white", font=("Arial", 18, "bold"))
        val_lbl.pack(pady=(0, 4))
        return val_lbl

    def open_cal(self, variable, title="Select Date"):
        open_singleton_window(
            self, "calendar",
            lambda: CalendarDialog(self, lambda date: variable.set(date), variable.get(), title=title),
            replace_if_tag_differs=title,
        )

    def set_last_7_days(self):
        end = datetime.now()
        start = end - timedelta(days=7)
        self.start_date_var.set(start.strftime("%Y-%m-%d"))
        self.end_date_var.set(end.strftime("%Y-%m-%d"))
        self.refresh_charts()

    def set_last_14_days(self):
        end = datetime.now()
        start = end - timedelta(days=14)
        self.start_date_var.set(start.strftime("%Y-%m-%d"))
        self.end_date_var.set(end.strftime("%Y-%m-%d"))
        self.refresh_charts()

    def set_last_30_days(self):
        end = datetime.now()
        start = end - timedelta(days=30)
        self.start_date_var.set(start.strftime("%Y-%m-%d"))
        self.end_date_var.set(end.strftime("%Y-%m-%d"))
        self.refresh_charts()

    def set_ytd(self, refresh=True):
        end = datetime.now()
        start = datetime(end.year, 1, 1)
        self.start_date_var.set(start.strftime("%Y-%m-%d"))
        self.end_date_var.set(end.strftime("%Y-%m-%d"))
        if refresh:
            self.refresh_charts()

    def clear_dates(self):
        self.start_date_var.set("")
        self.end_date_var.set("")
        self.refresh_charts()

    def _bucket_timeline(self, daily_breakdown):
        """Auto-buckets timeline into Day (<=45d), Week (46-180d), or Month (>180d) for clarity & speed."""
        if not daily_breakdown:
            return [], {}, set(), "Day"

        raw_dates = sorted({d for d, _, _ in daily_breakdown if d})
        if not raw_dates:
            return [], {}, set(), "Day"

        start_dt = datetime.strptime(raw_dates[0], "%Y-%m-%d")
        end_dt = datetime.strptime(raw_dates[-1], "%Y-%m-%d")
        span_days = (end_dt - start_dt).days + 1

        if span_days <= 45:
            bucket_mode = "Day"
            def key_fn(dt): return dt.strftime("%Y-%m-%d")
            def label_fn(k): return k[5:]  # MM-DD
            labels_ordered = []
            cur = start_dt
            while cur <= end_dt:
                labels_ordered.append(key_fn(cur))
                cur += timedelta(days=1)
        elif span_days <= 180:
            bucket_mode = "Week"
            def key_fn(dt):
                monday = dt - timedelta(days=dt.weekday())
                return monday.strftime("%Y-%m-%d")
            def label_fn(k): return k[5:]
            cur = start_dt - timedelta(days=start_dt.weekday())
            labels_ordered = []
            while cur <= end_dt:
                labels_ordered.append(cur.strftime("%Y-%m-%d"))
                cur += timedelta(days=7)
        else:
            bucket_mode = "Month"
            def key_fn(dt): return dt.strftime("%Y-%m")
            def label_fn(k): return k
            labels_ordered = []
            y, m = start_dt.year, start_dt.month
            while (y, m) <= (end_dt.year, end_dt.month):
                labels_ordered.append(f"{y:04d}-{m:02d}")
                m += 1
                if m > 12:
                    m = 1
                    y += 1

        data_map = {k: {} for k in labels_ordered}
        all_statuses = set()
        for day, status, count in daily_breakdown:
            if not day:
                continue
            k = key_fn(datetime.strptime(day, "%Y-%m-%d"))
            data_map.setdefault(k, {})
            data_map[k][status] = data_map[k].get(status, 0) + count
            all_statuses.add(status)

        x_labels = [label_fn(k) for k in labels_ordered]
        return (labels_ordered, x_labels), data_map, all_statuses, bucket_mode

    def refresh_charts(self):
        start = self.start_date_var.get().strip()
        end = self.end_date_var.get().strip()

        if start and not self.validate_date(start):
            messagebox.showerror("Error", "Invalid Start Date. Use YYYY-MM-DD")
            return
        if end and not self.validate_date(end):
            messagebox.showerror("Error", "Invalid End Date. Use YYYY-MM-DD")
            return
        if start and end and end < start:
            start, end = end, start
            self.start_date_var.set(start)
            self.end_date_var.set(end)

        status_counts, _ = get_analytics_data(start if start else None, end if end else None)
        daily_breakdown = get_daily_status_counts(start if start else None, end if end else None)

        # Theme-aware Matplotlib colours
        try:
            mode = ctk.get_appearance_mode()
        except Exception:
            mode = "Dark"
        is_dark = (str(mode).lower() == "dark")
        bg_color = "#1F2937" if is_dark else "#FFFFFF"
        fg_color = "#F3F4F6" if is_dark else "#111827"
        grid_color = "#374151" if is_dark else "#E5E7EB"

        self.fig.patch.set_facecolor(bg_color)
        self.ax1.clear()
        self.ax2.clear()
        self.ax1.set_facecolor(bg_color)
        self.ax2.set_facecolor(bg_color)

        color_map = {
            "Applied": "#3B8ED0",
            "OA": "#0891B2",
            "HR Call": "#DB2777",
            "Interviewed": "#8B5CF6",
            "Rejected": "#EF4444",
            "Offer": "#10B981",
            "Ghosted": "#F59E0B"
        }

        # 1. Status Distribution (Pie Chart)
        if status_counts:
            labels = list(status_counts.keys())
            values = list(status_counts.values())
            colors = [color_map.get(l, "#6B7280") for l in labels]
            wedges, texts, autotexts = self.ax1.pie(
                values, labels=labels, autopct='%1.1f%%', colors=colors, startangle=90,
                textprops={"color": fg_color, "fontsize": 9}
            )
            for i, wedge in enumerate(wedges):
                wedge.my_label = labels[i]
                wedge.my_value = values[i]
            self.ax1.set_title("Application Status", color=fg_color, fontweight="bold")
        else:
            self.ax1.text(0.5, 0.5, "No Data", ha='center', color=fg_color)

        # 2. Timeline (Auto-Bucketed Stacked Bar Chart)
        if daily_breakdown:
            keys_tuple, data_map, all_statuses, bucket_mode = self._bucket_timeline(daily_breakdown)
            raw_keys, x_labels = keys_tuple
            x_pos = list(range(len(raw_keys)))
            bottoms = [0] * len(raw_keys)

            for status in sorted(all_statuses):
                counts = [data_map[k].get(status, 0) for k in raw_keys]
                color = color_map.get(status, "#6B7280")
                bars = self.ax2.bar(x_pos, counts, bottom=bottoms, label=status, color=color, width=0.75)
                for bar, lbl in zip(bars, x_labels):
                    bar._label_status = status
                    bar._bucket_label = lbl
                bottoms = [b + c for b, c in zip(bottoms, counts)]

            step = max(1, len(x_labels) // 12)
            self.ax2.set_xticks(x_pos[::step])
            self.ax2.set_xticklabels(x_labels[::step], rotation=45, ha="right", color=fg_color, fontsize=8)
            self.ax2.tick_params(axis='y', colors=fg_color)
            self.ax2.grid(axis='y', color=grid_color, linestyle='--', linewidth=0.5, alpha=0.7)
            for spine in ("top", "right"):
                self.ax2.spines[spine].set_visible(False)
            for spine in ("bottom", "left"):
                self.ax2.spines[spine].set_color(grid_color)
            self.ax2.set_title(f"Applications Added (by {bucket_mode})", color=fg_color, fontweight="bold")
            leg = self.ax2.legend(loc='upper right', fontsize='small', facecolor=bg_color, edgecolor=grid_color)
            if leg:
                for text in leg.get_texts():
                    text.set_color(fg_color)
        else:
            self.ax2.text(0.5, 0.5, "No Data", ha='center', color=fg_color)

        # Recreate hover tooltips AFTER ax.clear() so they stay visible and responsive
        self._init_tooltips(is_dark)
        self.fig.tight_layout(pad=2.5)

        # Update KPI Strip & Footer
        total = sum(status_counts.values()) if status_counts else 0
        offers = status_counts.get("Offer", 0) if status_counts else 0
        interviewed = get_interviews_secured_count(start if start else None, end if end else None)
        interview_rate = (interviewed / total * 100) if total > 0 else 0.0
        offer_rate = (offers / total * 100) if total > 0 else 0.0

        if hasattr(self, "kpi_total_lbl"):
            self.kpi_total_lbl.configure(text=str(total))
            self.kpi_interviewed_lbl.configure(text=str(interviewed))
            self.kpi_offers_lbl.configure(text=str(offers))
            self.kpi_offer_rate_lbl.configure(text=f"{offer_rate:.1f}%")
            self.kpi_interview_rate_lbl.configure(text=f"{interview_rate:.1f}%")

        summary_text = (
            f"Total: {total} | Interviews: {interviewed} ({interview_rate:.1f}%) | "
            f"Offers: {offers} ({offer_rate:.1f}%)"
        )
        if status_counts:
            breakdown = " | ".join([f"{s}: {c}" for s, c in status_counts.items()])
            summary_text += f"   [{breakdown}]"
        self.footer_label.configure(text=summary_text)

        self.canvas.draw()

    def update_tooltip(self, annot, text, event):
        if annot is None:
            return
        annot.xy = (event.xdata, event.ydata)
        annot.set_text(text)
        annot.get_bbox_patch().set_alpha(0.95)
        annot.set_visible(True)
        self.fig.canvas.draw_idle()

    def on_hover(self, event):
        self.handle_hover(event)

    def handle_hover(self, event):
        if self.annot is None or self.annot2 is None:
            return
        is_hovering = False
        hover_text = ""
        annot_to_use = None

        if event.inaxes == self.ax1:
            for wedge in self.ax1.patches:
                cont, _ = wedge.contains(event)
                if cont:
                    label = getattr(wedge, 'my_label', '')
                    val = getattr(wedge, 'my_value', '')
                    if label:
                        hover_text = f"{label}: {val}"
                        annot_to_use = self.annot
                        is_hovering = True
                    break
        elif event.inaxes == self.ax2:
            for bar in self.ax2.patches:
                cont, _ = bar.contains(event)
                if cont:
                    status = getattr(bar, '_label_status', 'Unknown')
                    blbl = getattr(bar, '_bucket_label', '')
                    height = bar.get_height()
                    if height > 0:
                        prefix = f"{blbl} — " if blbl else ""
                        hover_text = f"{prefix}{status}: {int(height)}"
                        annot_to_use = self.annot2
                        is_hovering = True
                    break

        if is_hovering and annot_to_use:
            self.update_tooltip(annot_to_use, hover_text, event)
            other_annot = self.annot2 if annot_to_use == self.annot else self.annot
            if other_annot.get_visible():
                other_annot.set_visible(False)
        else:
            needs_redraw = False
            if self.annot.get_visible():
                self.annot.set_visible(False)
                needs_redraw = True
            if self.annot2.get_visible():
                self.annot2.set_visible(False)
                needs_redraw = True
            if needs_redraw:
                self.fig.canvas.draw_idle()

    def open_summary_report(self):
        if getattr(self, "_loading_report", False):
            return
        self._loading_report = True
        from ..core.llm_service import reset_llm_status
        reset_llm_status()

        start = self.start_date_var.get().strip()
        end = self.end_date_var.get().strip()
        range_text = f"{start} to {end}" if (start and end) else "All Time"

        loading = ctk.CTkToplevel(self)
        loading.title("Loading...")
        loading.geometry("450x240")
        loading.update_idletasks()
        try:
            x = max(0, self.winfo_rootx() + (self.winfo_width() // 2) - 225)
            y = max(0, self.winfo_rooty() + (self.winfo_height() // 2) - 100)
            loading.geometry(f"+{x}+{y}")
        except Exception:
            pass
        loading.attributes("-topmost", True)

        ctk.CTkLabel(loading, text="Generating Report...", font=("Arial", 16, "bold")).pack(pady=(15, 5))
        ctk.CTkLabel(loading, text="Building strategic analytics...").pack(pady=(0, 15))

        progress_bar = ctk.CTkProgressBar(loading, mode="determinate")
        progress_bar.pack(pady=(0, 10), padx=30, fill="x")
        progress_bar.set(0)

        status_label = ctk.CTkLabel(loading, text="Initializing data...", text_color="gray", font=("Arial", 12))
        status_label.pack()

        import threading
        skip_event = threading.Event()
        if (hasattr(self, 'skip_llm_var') and self.skip_llm_var.get()) or not is_ai_enabled():
            skip_event.set()

        def trigger_skip():
            skip_event.set()
            btn_skip.configure(state="disabled", text="Skipping AI...")
            status_label.configure(text="AI skipped — finalizing report...")

        btn_skip = ctk.CTkButton(
            loading, text="⏩ Skip AI for Remaining", width=180, height=28,
            fg_color="#D97706", hover_color="#B45309", command=trigger_skip
        )
        if not skip_event.is_set():
            btn_skip.pack(pady=(12, 0))

        loading.update()

        def update_progress(current, total, role_name):
            try:
                if loading.winfo_exists():
                    if total > 0:
                        progress_bar.set(current / total)
                    status_label.configure(text=f"Classifying: {role_name} ({current}/{total})")
                    loading.update_idletasks()
            except Exception:
                pass

        def safe_progress_callback(c, t, r):
            try:
                if self.winfo_exists():
                    self.after(0, update_progress, c, t, r)
            except Exception:
                pass

        def fetch_data():
            from ..core.database import get_detailed_analytics
            try:
                metrics = get_detailed_analytics(
                    start if start else None,
                    end if end else None,
                    progress_callback=safe_progress_callback,
                    skip_llm=skip_event.is_set(),
                    check_skip_fn=skip_event.is_set
                )
                if self.winfo_exists():
                    self.after(0, self._show_report_dialog, metrics, range_text, loading, start or None, end or None)
            except Exception as e:
                print(f"Error generating report: {e}")
                self._loading_report = False
                if self.winfo_exists():
                    try:
                        self.after(0, loading.destroy)
                    except Exception:
                        pass

        threading.Thread(target=fetch_data, daemon=True).start()

    def _show_report_dialog(self, metrics, range_text, loading_dialog, start_date=None, end_date=None):
        self._loading_report = False
        try:
            loading_dialog.destroy()
        except Exception:
            pass
        from .report_dialog import ReportDialog
        open_singleton_window(
            self, "full_report",
            lambda: ReportDialog(self, metrics, range_text, start_date=start_date, end_date=end_date),
            set_transient=False,
        )

    def open_llm_settings(self):
        from ..core.config_mgr import load_config, save_config
        from ..core.llm_service import get_available_models

        def _build():
            config = load_config()
            current_model = config.get("ollama_model", "llama3.2")
            available_models = get_available_models()
            if current_model not in available_models:
                available_models.append(current_model)

            dialog = ctk.CTkToplevel(self)
            dialog.title("LLM Settings")
            dialog.geometry("350x200")
            dialog.update_idletasks()
            try:
                x = max(0, self.winfo_rootx() + (self.winfo_width() // 2) - 175)
                y = max(0, self.winfo_rooty() + (self.winfo_height() // 2) - 100)
                dialog.geometry(f"+{x}+{y}")
            except Exception:
                pass
            dialog.attributes("-topmost", True)
            dialog.transient(self)
            dialog.grab_set()

            ctk.CTkLabel(dialog, text="Select Ollama Model:", font=("Arial", 16, "bold")).pack(pady=(20, 10))
            selected_model = ctk.StringVar(value=current_model)
            ctk.CTkOptionMenu(dialog, variable=selected_model, values=available_models, width=200).pack(pady=10)

            def save_and_close():
                model_name = selected_model.get().strip()
                if model_name:
                    config["ollama_model"] = model_name
                    save_config(config)
                    messagebox.showinfo("Success", f"Ollama model changed to '{model_name}'.\nIt will be used for new unseen roles.", parent=dialog)
                dialog.destroy()

            ctk.CTkButton(dialog, text="Save", width=120, command=save_and_close).pack(pady=(15, 0))
            return dialog

        open_singleton_window(self, "llm_settings", _build)

    def open_classifications_dialog(self):
        from .role_mapping_dialog import RoleMappingDialog
        open_singleton_window(self, "classifications", lambda: RoleMappingDialog(self, on_close_callback=self.refresh_charts))

    def validate_date(self, date_text):
        try:
            datetime.strptime(date_text, '%Y-%m-%d')
            return True
        except ValueError:
            return False
