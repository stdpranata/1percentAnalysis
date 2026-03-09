"""
History Tab — browse ownership trends over time.

Two sub-views:
  1. By Stock  : select a ticker → see all 5%+ shareholders and their % over time
  2. By Shareholder : search a shareholder name → see all stocks they hold over time

Charts rendered with matplotlib embedded in Tkinter.
"""

import threading
import tkinter as tk

import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import pandas as pd
import ttkbootstrap as tb
from ttkbootstrap.constants import *

from modules import db as db_module


class HistoryTab:
    def __init__(self, parent: tb.Frame, app):
        self.app = app
        self._build(parent)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self, parent: tb.Frame):
        # Sub-mode notebook
        self._nb = tb.Notebook(parent, bootstyle="info")
        self._nb.pack(fill="both", expand=True, padx=6, pady=6)

        stock_frame = tb.Frame(self._nb)
        holder_frame = tb.Frame(self._nb)
        self._nb.add(stock_frame, text="  By Stock  ")
        self._nb.add(holder_frame, text="  By Shareholder  ")

        self._build_stock_view(stock_frame)
        self._build_holder_view(holder_frame)

    # ------------------------------------------------------------------
    # By Stock sub-view
    # ------------------------------------------------------------------

    def _build_stock_view(self, parent: tb.Frame):
        ctrl = tb.Frame(parent)
        ctrl.pack(fill="x", padx=8, pady=6)

        tb.Label(ctrl, text="Ticker:").pack(side="left", padx=(0, 4))
        self._stock_var = tb.StringVar()
        self._stock_combo = tb.Combobox(
            ctrl, textvariable=self._stock_var, width=12, bootstyle="info"
        )
        self._stock_combo.pack(side="left", padx=4)

        tb.Button(
            ctrl, text="Load", command=self._load_stock_history,
            bootstyle="primary",
        ).pack(side="left", padx=6)

        self._stock_status = tb.Label(ctrl, text="", bootstyle="secondary")
        self._stock_status.pack(side="left", padx=8)

        tb.Separator(parent, orient="horizontal").pack(fill="x", padx=8, pady=2)

        # Split: table left, chart right
        pane = tk.PanedWindow(parent, orient="horizontal", sashwidth=6)
        pane.pack(fill="both", expand=True, padx=6, pady=4)

        self._stock_table_frame = tb.Frame(pane)
        self._stock_chart_frame = tb.Frame(pane)
        pane.add(self._stock_table_frame, minsize=300)
        pane.add(self._stock_chart_frame, minsize=400)

        self._stock_canvas = None

    def _load_stock_history(self):
        ticker = self._stock_var.get().strip().upper()
        if not ticker:
            return
        threading.Thread(target=self._stock_thread, args=(ticker,), daemon=True).start()

    def _stock_thread(self, ticker: str):
        self._stock_status.after(0, lambda: self._stock_status.config(text="Loading..."))
        df = db_module.get_history_for_emiten(ticker)
        changes_df = db_module.get_changes_for_emiten(ticker)
        self._stock_status.after(0, lambda: self._render_stock_view(ticker, df, changes_df))

    def _render_stock_view(self, ticker: str, df: pd.DataFrame, changes_df: pd.DataFrame):
        self._stock_status.config(text="")

        # --- Table ---
        for w in self._stock_table_frame.winfo_children():
            w.destroy()

        if df.empty:
            tb.Label(
                self._stock_table_frame,
                text=f"No data for {ticker}.\nFetch a report first.",
                bootstyle="secondary",
            ).pack(pady=30)
            return

        tb.Label(
            self._stock_table_frame,
            text=f"{ticker} — Shareholder History",
            bootstyle="info",
            font=("", 11, "bold"),
        ).pack(anchor="w", padx=6, pady=4)

        cols = ["report_date", "nama_pemegang", "persentase"]
        container = tb.Frame(self._stock_table_frame)
        container.pack(fill="both", expand=True)

        vs = tb.Scrollbar(container, orient="vertical")
        vs.pack(side="right", fill="y")
        hs = tb.Scrollbar(container, orient="horizontal")
        hs.pack(side="bottom", fill="x")

        tree = tb.Treeview(
            container, columns=cols, show="headings",
            yscrollcommand=vs.set, xscrollcommand=hs.set, bootstyle="info",
        )
        tree.pack(fill="both", expand=True)
        vs.config(command=tree.yview)
        hs.config(command=tree.xview)

        labels = {"report_date": "Date", "nama_pemegang": "Shareholder", "persentase": "%"}
        widths = {"report_date": 100, "nama_pemegang": 260, "persentase": 80}
        for col in cols:
            tree.heading(col, text=labels[col])
            tree.column(col, width=widths[col], anchor="w" if col == "nama_pemegang" else "center")

        for _, row in df.iterrows():
            pct = f"{float(row['persentase']):.4f}%"
            tree.insert("", "end", values=[row["report_date"], row["nama_pemegang"], pct])

        # --- Chart ---
        for w in self._stock_chart_frame.winfo_children():
            w.destroy()

        fig, ax = plt.subplots(figsize=(6, 4), tight_layout=True)
        pivot = df.pivot_table(
            index="report_date", columns="nama_pemegang", values="persentase"
        )
        for holder in pivot.columns:
            ax.plot(pivot.index, pivot[holder], marker="o", label=holder[:30])

        ax.set_title(f"{ticker} — Ownership % Over Time", fontsize=10)
        ax.set_xlabel("Report Date")
        ax.set_ylabel("Ownership %")
        ax.legend(fontsize=7, loc="best")
        ax.tick_params(axis="x", rotation=45, labelsize=7)
        ax.grid(True, alpha=0.3)

        canvas = FigureCanvasTkAgg(fig, master=self._stock_chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self._stock_canvas = canvas

        self._stock_status.config(
            text=f"{len(df)} records | {df['report_date'].nunique()} reports"
        )

    # ------------------------------------------------------------------
    # By Shareholder sub-view
    # ------------------------------------------------------------------

    def _build_holder_view(self, parent: tb.Frame):
        ctrl = tb.Frame(parent)
        ctrl.pack(fill="x", padx=8, pady=6)

        tb.Label(ctrl, text="Shareholder (partial name):").pack(side="left", padx=(0, 4))
        self._holder_var = tb.StringVar()
        self._holder_combo = tb.Combobox(
            ctrl, textvariable=self._holder_var, width=30, bootstyle="info"
        )
        self._holder_combo.pack(side="left", padx=4)

        tb.Button(
            ctrl, text="Search", command=self._load_holder_history,
            bootstyle="primary",
        ).pack(side="left", padx=6)

        self._holder_status = tb.Label(ctrl, text="", bootstyle="secondary")
        self._holder_status.pack(side="left", padx=8)

        tb.Separator(parent, orient="horizontal").pack(fill="x", padx=8, pady=2)

        pane = tk.PanedWindow(parent, orient="horizontal", sashwidth=6)
        pane.pack(fill="both", expand=True, padx=6, pady=4)

        self._holder_table_frame = tb.Frame(pane)
        self._holder_chart_frame = tb.Frame(pane)
        pane.add(self._holder_table_frame, minsize=320)
        pane.add(self._holder_chart_frame, minsize=400)

    def _load_holder_history(self):
        name = self._holder_var.get().strip()
        if not name:
            return
        threading.Thread(target=self._holder_thread, args=(name,), daemon=True).start()

    def _holder_thread(self, name: str):
        self._holder_status.after(0, lambda: self._holder_status.config(text="Loading..."))
        df = db_module.get_history_for_shareholder(name)
        self._holder_status.after(0, lambda: self._render_holder_view(name, df))

    def _render_holder_view(self, name: str, df: pd.DataFrame):
        self._holder_status.config(text="")

        for w in self._holder_table_frame.winfo_children():
            w.destroy()

        if df.empty:
            tb.Label(
                self._holder_table_frame,
                text=f"No data found for '{name}'.",
                bootstyle="secondary",
            ).pack(pady=30)
            return

        tb.Label(
            self._holder_table_frame,
            text=f"Portfolio: {name[:40]}",
            bootstyle="info",
            font=("", 11, "bold"),
        ).pack(anchor="w", padx=6, pady=4)

        cols = ["report_date", "kode_efek", "nama_emiten", "persentase"]
        container = tb.Frame(self._holder_table_frame)
        container.pack(fill="both", expand=True)

        vs = tb.Scrollbar(container, orient="vertical")
        vs.pack(side="right", fill="y")
        hs = tb.Scrollbar(container, orient="horizontal")
        hs.pack(side="bottom", fill="x")

        tree = tb.Treeview(
            container, columns=cols, show="headings",
            yscrollcommand=vs.set, xscrollcommand=hs.set, bootstyle="info",
        )
        tree.pack(fill="both", expand=True)
        vs.config(command=tree.yview)
        hs.config(command=tree.xview)

        labels = {
            "report_date": "Date", "kode_efek": "Ticker",
            "nama_emiten": "Emiten", "persentase": "%",
        }
        widths = {"report_date": 100, "kode_efek": 80, "nama_emiten": 200, "persentase": 80}
        for col in cols:
            tree.heading(col, text=labels[col])
            tree.column(
                col, width=widths[col],
                anchor="w" if col == "nama_emiten" else "center",
            )

        for _, row in df.iterrows():
            pct = f"{float(row['persentase']):.4f}%"
            tree.insert(
                "", "end",
                values=[row["report_date"], row["kode_efek"], row["nama_emiten"], pct],
            )

        # Chart: % per stock over time
        for w in self._holder_chart_frame.winfo_children():
            w.destroy()

        fig, ax = plt.subplots(figsize=(6, 4), tight_layout=True)
        pivot = df.pivot_table(
            index="report_date", columns="kode_efek", values="persentase"
        )
        for ticker in pivot.columns:
            ax.plot(pivot.index, pivot[ticker], marker="o", label=ticker)

        ax.set_title(f"Holdings Over Time — {name[:30]}", fontsize=10)
        ax.set_xlabel("Report Date")
        ax.set_ylabel("Ownership %")
        ax.legend(fontsize=8, loc="best")
        ax.tick_params(axis="x", rotation=45, labelsize=7)
        ax.grid(True, alpha=0.3)

        canvas = FigureCanvasTkAgg(fig, master=self._holder_chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

        self._holder_status.config(
            text=f"{len(df)} records | {df['kode_efek'].nunique()} stocks"
        )

    # ------------------------------------------------------------------
    # Refresh dropdowns from DB (called on tab switch)
    # ------------------------------------------------------------------

    def refresh_dropdowns(self):
        tickers = db_module.get_all_tickers()
        self._stock_combo["values"] = tickers

        holders = db_module.get_all_shareholders()
        self._holder_combo["values"] = holders

    def load_ticker(self, ticker: str):
        """Programmatically load a stock (called from Overview double-click)."""
        self._nb.select(0)
        self._stock_var.set(ticker)
        self._load_stock_history()

    def load_ticker_or_holder(self, name: str):
        """
        Decide whether name looks like a ticker (short, uppercase) or a
        shareholder name, and open the appropriate sub-tab.
        Called from Smart Money double-click.
        """
        tickers = db_module.get_all_tickers()
        if name.upper() in [t.upper() for t in tickers]:
            self._nb.select(0)
            self._stock_var.set(name.upper())
            self._load_stock_history()
        else:
            self._nb.select(1)
            self._holder_var.set(name)
            self._load_holder_history()
