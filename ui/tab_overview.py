"""
Overview Tab — fetch a new PDF report, process it, and display changes in a table.

Features
--------
- Fetch latest or a specific date report from IDX
- Color-coded change type (green = accumulation/entry, red = distribution/exit)
- Simple / Detailed view toggle
- Export current view to CSV
- Click a row to jump to the Price tab for that stock
"""

import threading
from datetime import datetime
import tkinter as tk

import pandas as pd
import ttkbootstrap as tb
from ttkbootstrap.constants import *
from ttkbootstrap.dialogs import Messagebox
from ttkbootstrap.tooltip import ToolTip

from modules import db as db_module
from modules.idx_fetcher import fetch_idx_pdf
from modules.pdf_parser import parse_pdf_to_dataframe
from modules.change_engine import process_pdf_dataframe, get_changes_display_df
from modules import price_fetcher


# Column display configuration
SIMPLE_COLS = [
    "kode_efek", "nama_emiten", "nama_pemegang",
    "prev_persentase", "curr_persentase", "delta_persentase", "Direction",
]
DETAIL_COLS = [
    "kode_efek", "nama_emiten", "nama_pemegang",
    "prev_date", "prev_persentase",
    "curr_date", "curr_persentase",
    "delta_persentase", "Direction",
    "delta_saham", "curr_price", "est_value",
]
COL_LABELS = {
    "kode_efek":        "Ticker",
    "nama_emiten":      "Emiten",
    "nama_pemegang":    "Shareholder",
    "prev_date":        "Prev Date",
    "prev_persentase":  "Prev %",
    "curr_date":        "Curr Date",
    "curr_persentase":  "Curr %",
    "delta_persentase": "Δ %",
    "Direction":        "Direction",
    "delta_saham":      "Δ Shares",
    "curr_price":       "Price (IDR)",
    "est_value":        "Est. Value",
}
COL_WIDTHS = {
    "kode_efek": 80, "nama_emiten": 200, "nama_pemegang": 240,
    "prev_date": 110, "prev_persentase": 80, "curr_date": 110,
    "curr_persentase": 80, "delta_persentase": 70, "Direction": 130,
    "delta_saham": 120, "curr_price": 100, "est_value": 120,
}
CHANGE_COLORS = {
    "ACCUMULATION": "success",
    "NEW_ENTRY":    "success",
    "DISTRIBUTION": "danger",
    "EXIT":         "danger",
}


class OverviewTab:
    def __init__(self, parent: tb.Frame, app):
        self.app = app
        self._df: pd.DataFrame = pd.DataFrame()
        self._current_report_date: str = ""

        self._build(parent)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self, parent: tb.Frame):
        # Controls row
        ctrl = tb.Frame(parent)
        ctrl.pack(fill="x", padx=10, pady=8)

        # Mode selector
        self._mode_var = tb.StringVar(value="latest")
        tb.Label(ctrl, text="Fetch Mode:").pack(side="left", padx=(0, 4))
        tb.Radiobutton(
            ctrl, text="Latest", variable=self._mode_var, value="latest",
            command=self._toggle_date, bootstyle="info-toolbutton",
        ).pack(side="left", padx=2)
        tb.Radiobutton(
            ctrl, text="Pick Date", variable=self._mode_var, value="exact",
            command=self._toggle_date, bootstyle="info-toolbutton",
        ).pack(side="left", padx=2)

        tb.Separator(ctrl, orient="vertical").pack(side="left", fill="y", padx=8, pady=2)

        self._date_entry = tb.Entry(ctrl, width=12)
        self._date_entry.insert(0, datetime.today().strftime("%Y-%m-%d"))
        self._date_entry.config(state=DISABLED)
        self._date_entry.pack(side="left", padx=2)
        ToolTip(self._date_entry, text="YYYY-MM-DD", bootstyle=(INFO, INVERSE))

        tb.Separator(ctrl, orient="vertical").pack(side="left", fill="y", padx=8, pady=2)

        self._fetch_btn = tb.Button(
            ctrl, text="Fetch & Analyse", command=self._start_fetch,
            bootstyle="primary",
        )
        self._fetch_btn.pack(side="left", padx=4)

        self._simple_var = tb.BooleanVar(value=True)
        tb.Checkbutton(
            ctrl, text="Simple View", variable=self._simple_var,
            command=self._refresh_table, bootstyle="success-roundtoggle",
        ).pack(side="left", padx=10)

        tb.Button(
            ctrl, text="Export CSV", command=self._export_csv,
            bootstyle="secondary-outline",
        ).pack(side="left", padx=4)

        self._status_lbl = tb.Label(ctrl, text="", bootstyle="info")
        self._status_lbl.pack(side="left", padx=10)

        # Report info row
        info_row = tb.Frame(parent)
        info_row.pack(fill="x", padx=10, pady=(0, 4))
        self._report_lbl = tb.Label(
            info_row, text="No report loaded.", bootstyle="secondary",
        )
        self._report_lbl.pack(side="left")

        tb.Separator(parent, orient="horizontal").pack(fill="x", padx=10, pady=2)

        # Table
        self._table_frame = tb.Frame(parent)
        self._table_frame.pack(fill="both", expand=True, padx=10, pady=6)
        self._build_empty_table()

    def _build_empty_table(self):
        for w in self._table_frame.winfo_children():
            w.destroy()
        tb.Label(
            self._table_frame, text="Fetch a report to see ownership changes.",
            bootstyle="secondary",
        ).pack(pady=40)

    # ------------------------------------------------------------------
    # Fetch / process pipeline
    # ------------------------------------------------------------------

    def _toggle_date(self):
        state = NORMAL if self._mode_var.get() == "exact" else DISABLED
        self._date_entry.config(state=state)

    def _set_ui_busy(self, busy: bool):
        state = DISABLED if busy else NORMAL
        self._fetch_btn.config(state=state)

    def _log(self, msg: str):
        self._table_frame.after(0, lambda: self._status_lbl.config(text=msg))

    def _start_fetch(self):
        threading.Thread(target=self._fetch_thread, daemon=True).start()

    def _fetch_thread(self):
        self._table_frame.after(0, lambda: self._set_ui_busy(True))
        self._log("Fetching PDF from IDX...")

        exact_date = None
        if self._mode_var.get() == "exact":
            raw = self._date_entry.get().strip()
            try:
                exact_date = datetime.strptime(raw, "%Y-%m-%d").strftime("%Y%m%d")
            except ValueError:
                self._table_frame.after(
                    0,
                    lambda: Messagebox.show_error(
                        "Date must be YYYY-MM-DD", "Invalid Date"
                    ),
                )
                self._table_frame.after(0, lambda: self._set_ui_busy(False))
                return

        try:
            result = fetch_idx_pdf(exact_date=exact_date, log_callback=self._log)
            report_date = result["reportDate"]
            self._current_report_date = report_date

            if db_module.is_report_loaded(report_date):
                self._log(f"Report {report_date} already in DB. Loading from cache.")
                df = get_changes_display_df(report_date)
            else:
                self._log("Parsing PDF...")
                raw_df = parse_pdf_to_dataframe(
                    result["savedPath"], log_callback=self._log
                )
                self._log("Running change detection...")
                outcome = process_pdf_dataframe(
                    raw_df, report_date, result["savedPath"],
                    log_callback=self._log,
                )
                df = outcome["changes_df"]
                df = self._enrich_with_display_cols(df)

            self._df = df
            self._table_frame.after(0, lambda: self._on_fetch_done(result, df))

        except Exception as exc:
            self._table_frame.after(
                0,
                lambda: Messagebox.show_error(str(exc), "Fetch Error"),
            )
        finally:
            self._table_frame.after(0, lambda: self._set_ui_busy(False))
            self._table_frame.after(0, lambda: self._log(""))

    def _enrich_with_display_cols(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add Direction label. Price columns added lazily on demand."""
        if df.empty:
            return df
        label_map = {
            "ACCUMULATION": "▲ Accumulation",
            "DISTRIBUTION": "▼ Distribution",
            "NEW_ENTRY":    "★ New Entry",
            "EXIT":         "✕ Exit",
        }
        if "change_type" in df.columns:
            df = df.copy()
            df["Direction"] = df["change_type"].map(label_map).fillna(df["change_type"])
        return df

    def _on_fetch_done(self, result: dict, df: pd.DataFrame):
        date_str = result.get("announcementDate", "")[:10]
        n = len(df) if not df.empty else 0
        self._report_lbl.config(
            text=f"Report: {date_str}  |  {n} ownership changes detected"
        )
        self._refresh_table()

    # ------------------------------------------------------------------
    # Table rendering
    # ------------------------------------------------------------------

    def _refresh_table(self):
        if self._df.empty:
            self._build_empty_table()
            return
        self._render_table(self._df)

    def _render_table(self, df: pd.DataFrame):
        for w in self._table_frame.winfo_children():
            w.destroy()

        cols = SIMPLE_COLS if self._simple_var.get() else DETAIL_COLS
        visible = [c for c in cols if c in df.columns]

        container = tb.Frame(self._table_frame)
        container.pack(fill="both", expand=True)

        vscroll = tb.Scrollbar(container, orient="vertical")
        vscroll.pack(side="right", fill="y")
        hscroll = tb.Scrollbar(container, orient="horizontal")
        hscroll.pack(side="bottom", fill="x")

        tree = tb.Treeview(
            container,
            columns=visible,
            show="headings",
            yscrollcommand=vscroll.set,
            xscrollcommand=hscroll.set,
            bootstyle="info",
        )
        tree.pack(fill="both", expand=True)
        vscroll.config(command=tree.yview)
        hscroll.config(command=tree.xview)

        for col in visible:
            label = COL_LABELS.get(col, col)
            width = COL_WIDTHS.get(col, 120)
            anchor = "e" if col in ("prev_persentase", "curr_persentase",
                                    "delta_persentase", "delta_saham",
                                    "curr_price", "est_value") else "w"
            tree.heading(col, text=label)
            tree.column(col, width=width, anchor=anchor, stretch=True)

        # Tags for color coding
        tree.tag_configure("acc",  foreground="#1a7a1a")
        tree.tag_configure("dist", foreground="#c0392b")
        tree.tag_configure("sep",  foreground="#aaaaaa")

        prev_ticker = None
        for _, row in df.iterrows():
            ticker = str(row.get("kode_efek", ""))
            if prev_ticker is not None and ticker != prev_ticker:
                tree.insert("", "end", values=["─" * 12] * len(visible), tags=("sep",))

            change_type = str(row.get("change_type", ""))
            tag = (
                "acc" if change_type in ("ACCUMULATION", "NEW_ENTRY")
                else "dist" if change_type in ("DISTRIBUTION", "EXIT")
                else ""
            )

            vals = []
            for col in visible:
                val = row.get(col, "")
                if pd.isna(val) or val is None:
                    val = ""
                elif col in ("prev_persentase", "curr_persentase", "delta_persentase"):
                    try:
                        val = f"{float(val):+.4f}%" if col == "delta_persentase" else f"{float(val):.4f}%"
                    except (ValueError, TypeError):
                        val = str(val)
                elif col in ("delta_saham",):
                    try:
                        val = f"{int(float(val)):,}"
                    except (ValueError, TypeError):
                        val = str(val)
                elif col in ("curr_price",):
                    try:
                        val = f"{float(val):,.2f}" if val != "" else "—"
                    except (ValueError, TypeError):
                        val = "—"
                else:
                    val = str(val)
                vals.append(val)

            tree.insert("", "end", values=vals, tags=(tag,))
            prev_ticker = ticker

        # Double-click → open Price tab
        def on_double_click(event):
            item = tree.identify_row(event.y)
            if not item:
                return
            values = tree.item(item, "values")
            if values and values[0] and "─" not in values[0]:
                ticker = values[0]
                self.app.open_price_tab(ticker)

        tree.bind("<Double-1>", on_double_click)

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def _export_csv(self):
        if self._df.empty:
            Messagebox.show_info("No data to export.", "Export")
            return
        import os
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"changes_{self._current_report_date}.csv",
        )
        if path:
            self._df.to_csv(path, index=False)
            Messagebox.show_info(f"Exported to:\n{path}", "Export Done")

    # ------------------------------------------------------------------
    # External refresh (called from main when switching tabs)
    # ------------------------------------------------------------------

    def refresh_report_list(self):
        """Update the report label from DB without re-fetching."""
        latest = db_module.get_latest_report_date()
        if latest and not self._current_report_date:
            self._current_report_date = latest
            df = get_changes_display_df(latest)
            self._df = self._enrich_with_display_cols(df)
            self._report_lbl.config(
                text=f"Report: {latest}  |  {len(df)} changes  (loaded from DB)"
            )
            self._refresh_table()
