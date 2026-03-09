"""
Smart Money Tab — aggregate view of institutional activity across all stocks.

Two panels:
  Left  : Ranked table of shareholders sorted by net Δ% across all their holdings
  Right : Bar chart of the top N movers

Answers: "Which institutions are net accumulating or distributing the most?"
"""

import threading

import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import pandas as pd
import ttkbootstrap as tb
from ttkbootstrap.constants import *

from modules import db as db_module


TOP_N = 20  # how many shareholders to show in the bar chart


class SmartMoneyTab:
    def __init__(self, parent: tb.Frame, app):
        self.app = app
        self._fig = None
        self._build(parent)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self, parent: tb.Frame):
        ctrl = tb.Frame(parent)
        ctrl.pack(fill="x", padx=10, pady=8)

        tb.Button(
            ctrl, text="Refresh", command=self._start_load, bootstyle="primary"
        ).pack(side="left", padx=4)

        self._filter_var = tb.StringVar(value="All")
        tb.Label(ctrl, text="Filter:").pack(side="left", padx=(16, 4))
        tb.Radiobutton(
            ctrl, text="All", variable=self._filter_var, value="All",
            command=self._apply_filter, bootstyle="info-toolbutton",
        ).pack(side="left", padx=2)
        tb.Radiobutton(
            ctrl, text="Net Buyers", variable=self._filter_var, value="Buyers",
            command=self._apply_filter, bootstyle="success-toolbutton",
        ).pack(side="left", padx=2)
        tb.Radiobutton(
            ctrl, text="Net Sellers", variable=self._filter_var, value="Sellers",
            command=self._apply_filter, bootstyle="danger-toolbutton",
        ).pack(side="left", padx=2)

        self._status_lbl = tb.Label(ctrl, text="", bootstyle="secondary")
        self._status_lbl.pack(side="left", padx=12)

        tb.Separator(parent, orient="horizontal").pack(fill="x", padx=10, pady=2)

        import tkinter as tk
        pane = tk.PanedWindow(parent, orient="horizontal", sashwidth=6)
        pane.pack(fill="both", expand=True, padx=6, pady=4)

        self._table_frame = tb.Frame(pane)
        self._chart_frame = tb.Frame(pane)
        pane.add(self._table_frame, minsize=420)
        pane.add(self._chart_frame, minsize=380)

        self._full_df: pd.DataFrame = pd.DataFrame()
        self._tree = None

    # ------------------------------------------------------------------
    # Data load
    # ------------------------------------------------------------------

    def _start_load(self):
        threading.Thread(target=self._load_thread, daemon=True).start()

    def _load_thread(self):
        self._table_frame.after(0, lambda: self._status_lbl.config(text="Loading..."))
        df = db_module.get_smart_money_summary()
        self._table_frame.after(0, lambda: self._on_data_loaded(df))

    def _on_data_loaded(self, df: pd.DataFrame):
        self._full_df = df
        self._apply_filter()
        self._status_lbl.config(
            text=f"{len(df)} shareholders tracked across all reports"
        )

    def _apply_filter(self):
        if self._full_df.empty:
            self._render_table(pd.DataFrame())
            return

        df = self._full_df.copy()
        filt = self._filter_var.get()
        if filt == "Buyers":
            df = df[df["net_delta_pct"] > 0]
        elif filt == "Sellers":
            df = df[df["net_delta_pct"] < 0]

        self._render_table(df)
        self._render_chart(df)

    # ------------------------------------------------------------------
    # Table
    # ------------------------------------------------------------------

    def _render_table(self, df: pd.DataFrame):
        for w in self._table_frame.winfo_children():
            w.destroy()

        if df.empty:
            tb.Label(
                self._table_frame,
                text="No data. Fetch at least one report first.",
                bootstyle="secondary",
            ).pack(pady=40)
            return

        tb.Label(
            self._table_frame,
            text="Institutional Ownership Activity",
            bootstyle="info",
            font=("", 11, "bold"),
        ).pack(anchor="w", padx=6, pady=4)

        cols = [
            "nama_pemegang", "total_emiten", "buy_events", "sell_events",
            "net_delta_pct", "latest_activity",
        ]
        labels = {
            "nama_pemegang": "Shareholder",
            "total_emiten": "Stocks",
            "buy_events": "Buy Events",
            "sell_events": "Sell Events",
            "net_delta_pct": "Net Δ%",
            "latest_activity": "Last Active",
        }
        widths = {
            "nama_pemegang": 260, "total_emiten": 60, "buy_events": 80,
            "sell_events": 80, "net_delta_pct": 80, "latest_activity": 100,
        }

        container = tb.Frame(self._table_frame)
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

        tree.tag_configure("buyer", foreground="#1a7a1a")
        tree.tag_configure("seller", foreground="#c0392b")

        for col in cols:
            tree.heading(col, text=labels[col])
            anchor = "w" if col == "nama_pemegang" else "center"
            tree.column(col, width=widths[col], anchor=anchor)

        for _, row in df.iterrows():
            net = float(row.get("net_delta_pct", 0) or 0)
            tag = "buyer" if net > 0 else "seller" if net < 0 else ""
            vals = [
                str(row.get("nama_pemegang", "")),
                str(int(row.get("total_emiten", 0))),
                str(int(row.get("buy_events", 0))),
                str(int(row.get("sell_events", 0))),
                f"{net:+.4f}%",
                str(row.get("latest_activity", "")),
            ]
            tree.insert("", "end", values=vals, tags=(tag,))

        self._tree = tree

        # Click → load holder history
        def on_click(event):
            item = tree.identify_row(event.y)
            if not item:
                return
            vals = tree.item(item, "values")
            if vals:
                self.app.open_holder_history(vals[0])

        tree.bind("<Double-1>", on_click)

    # ------------------------------------------------------------------
    # Bar chart
    # ------------------------------------------------------------------

    def _render_chart(self, df: pd.DataFrame):
        for w in self._chart_frame.winfo_children():
            w.destroy()
        if self._fig:
            plt.close(self._fig)

        if df.empty:
            return

        top = df.nlargest(TOP_N, "net_delta_pct") if len(df) > TOP_N else df.copy()
        top = top.sort_values("net_delta_pct")

        names = [str(n)[:28] for n in top["nama_pemegang"]]
        values = top["net_delta_pct"].tolist()
        colors = ["#1a7a1a" if v > 0 else "#c0392b" for v in values]

        self._fig, ax = plt.subplots(figsize=(5, 7), tight_layout=True)
        bars = ax.barh(names, values, color=colors, edgecolor="white")
        ax.axvline(0, color="black", linewidth=0.8)
        ax.set_xlabel("Net Δ Ownership %")
        ax.set_title(f"Top {TOP_N} Shareholders by Net Δ%", fontsize=10)
        ax.tick_params(axis="y", labelsize=7)
        ax.grid(True, axis="x", alpha=0.3)

        canvas = FigureCanvasTkAgg(self._fig, master=self._chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # External
    # ------------------------------------------------------------------

    def refresh(self):
        self._start_load()
