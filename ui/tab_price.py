"""
Price Tab — OHLCV candlestick chart for an IDX stock with ownership
change events overlaid as vertical markers.

Green markers  = ACCUMULATION or NEW_ENTRY
Red markers    = DISTRIBUTION or EXIT

Requires mplfinance for candlestick rendering.
"""

import threading
import tkinter as tk
from datetime import datetime, timedelta

import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import mplfinance as mpf
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import pandas as pd
import ttkbootstrap as tb
from ttkbootstrap.constants import *
from ttkbootstrap.dialogs import Messagebox
from ttkbootstrap.tooltip import ToolTip

from modules import db as db_module
from modules.price_fetcher import (
    get_price_history, get_current_price, format_idr,
    get_ownership_change_dates,
)


PERIOD_OPTIONS = ["1mo", "3mo", "6mo", "1y", "2y"]


class PriceTab:
    def __init__(self, parent: tb.Frame, app):
        self.app = app
        self._current_ticker = ""
        self._canvas = None
        self._fig = None
        self._build(parent)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self, parent: tb.Frame):
        ctrl = tb.Frame(parent)
        ctrl.pack(fill="x", padx=10, pady=8)

        tb.Label(ctrl, text="Ticker:").pack(side="left", padx=(0, 4))
        self._ticker_var = tb.StringVar()
        self._ticker_combo = tb.Combobox(
            ctrl, textvariable=self._ticker_var, width=12, bootstyle="info"
        )
        self._ticker_combo.pack(side="left", padx=4)

        tb.Label(ctrl, text="Period:").pack(side="left", padx=(10, 4))
        self._period_var = tb.StringVar(value="6mo")
        tb.Combobox(
            ctrl, textvariable=self._period_var,
            values=PERIOD_OPTIONS, width=6, bootstyle="info", state="readonly",
        ).pack(side="left", padx=4)

        tb.Button(
            ctrl, text="Load Chart", command=self._start_load,
            bootstyle="primary",
        ).pack(side="left", padx=8)

        self._status_lbl = tb.Label(ctrl, text="", bootstyle="secondary")
        self._status_lbl.pack(side="left", padx=8)

        tb.Separator(parent, orient="horizontal").pack(fill="x", padx=10, pady=2)

        # Info bar
        self._info_frame = tb.Frame(parent)
        self._info_frame.pack(fill="x", padx=10, pady=4)
        self._price_lbl = tb.Label(
            self._info_frame, text="", font=("", 11, "bold"), bootstyle="success"
        )
        self._price_lbl.pack(side="left", padx=6)

        # Chart area
        self._chart_frame = tb.Frame(parent)
        self._chart_frame.pack(fill="both", expand=True, padx=10, pady=4)

        # Legend below chart
        self._legend_frame = tb.Frame(parent)
        self._legend_frame.pack(fill="x", padx=10, pady=(0, 6))
        tb.Label(
            self._legend_frame,
            text="  ▲ Green line = Accumulation / New Entry    ▼ Red line = Distribution / Exit",
            bootstyle="secondary",
            font=("", 9),
        ).pack(side="left")

        self._build_empty_chart()

    def _build_empty_chart(self):
        for w in self._chart_frame.winfo_children():
            w.destroy()
        tb.Label(
            self._chart_frame,
            text="Select a ticker and click 'Load Chart'.",
            bootstyle="secondary",
        ).pack(pady=60)

    # ------------------------------------------------------------------
    # Load pipeline
    # ------------------------------------------------------------------

    def _start_load(self):
        ticker = self._ticker_var.get().strip().upper()
        if not ticker:
            return
        self._current_ticker = ticker
        threading.Thread(target=self._load_thread, args=(ticker,), daemon=True).start()

    def _set_status(self, msg: str):
        self._chart_frame.after(0, lambda: self._status_lbl.config(text=msg))

    def _load_thread(self, ticker: str):
        self._set_status("Fetching price data...")

        period = self._period_var.get()
        price_df = get_price_history(ticker, period=period)
        change_dates = get_ownership_change_dates(ticker)
        changes_df = db_module.get_changes_for_emiten(ticker)
        current_price = get_current_price(ticker)

        self._chart_frame.after(
            0,
            lambda: self._render_chart(
                ticker, price_df, change_dates, changes_df, current_price
            ),
        )

    def _render_chart(
        self,
        ticker: str,
        price_df: pd.DataFrame,
        change_dates: list[str],
        changes_df: pd.DataFrame,
        current_price: float | None,
    ):
        self._set_status("")

        for w in self._chart_frame.winfo_children():
            w.destroy()
        if self._fig:
            plt.close(self._fig)

        # Price info bar
        for w in self._info_frame.winfo_children():
            w.destroy()
        if current_price:
            tb.Label(
                self._info_frame,
                text=f"{ticker}  |  Current: {format_idr(current_price)}",
                font=("", 11, "bold"),
                bootstyle="success",
            ).pack(side="left", padx=6)

        if price_df.empty:
            tb.Label(
                self._chart_frame,
                text=f"No price data for {ticker}.JK.\nCheck the ticker or try again later.",
                bootstyle="warning",
            ).pack(pady=40)
            return

        # Build vertical line data for ownership events
        acc_dates, dist_dates = [], []
        for d_str in change_dates:
            # Convert YYYYMMDD → datetime
            try:
                dt = datetime.strptime(d_str, "%Y%m%d")
            except ValueError:
                continue
            if not changes_df.empty:
                row_types = changes_df[changes_df["report_date"] == d_str]["change_type"].tolist()
                is_acc = any(t in ("ACCUMULATION", "NEW_ENTRY") for t in row_types)
                is_dist = any(t in ("DISTRIBUTION", "EXIT") for t in row_types)
                if is_acc:
                    acc_dates.append(dt)
                if is_dist:
                    dist_dates.append(dt)

        # Align dates to price index
        price_idx = set(price_df.index.date)

        def nearest_trading_day(dt):
            for offset in range(5):
                candidate = (dt + timedelta(days=offset)).date()
                if candidate in price_idx:
                    return pd.Timestamp(candidate)
            return None

        acc_vlines = [nearest_trading_day(d) for d in acc_dates if nearest_trading_day(d)]
        dist_vlines = [nearest_trading_day(d) for d in dist_dates if nearest_trading_day(d)]

        # Build addplot vlines
        vlines_config = []
        if acc_vlines:
            vlines_config.append(
                dict(vlines=acc_vlines, linewidths=1.5, colors="#1a7a1a", alpha=0.7)
            )
        if dist_vlines:
            vlines_config.append(
                dict(vlines=dist_vlines, linewidths=1.5, colors="#c0392b", alpha=0.7)
            )

        # mplfinance style
        mc = mpf.make_marketcolors(up="#1a7a1a", down="#c0392b", inherit=True)
        style = mpf.make_mpf_style(
            marketcolors=mc,
            gridstyle="--",
            gridcolor="#dddddd",
            facecolor="#fafafa",
        )

        self._fig, axlist = mpf.plot(
            price_df,
            type="candle",
            volume=True,
            style=style,
            title=f"\n{ticker}.JK — Price & Ownership Changes",
            ylabel="Price (IDR)",
            ylabel_lower="Volume",
            returnfig=True,
            figsize=(10, 6),
            vlines=(vlines_config if vlines_config else None),
            tight_layout=True,
        )

        # Manual legend
        ax = axlist[0]
        handles = [
            mpatches.Patch(color="#1a7a1a", label="Accumulation / New Entry"),
            mpatches.Patch(color="#c0392b", label="Distribution / Exit"),
        ]
        ax.legend(handles=handles, loc="upper left", fontsize=8)

        canvas = FigureCanvasTkAgg(self._fig, master=self._chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self._canvas = canvas

        self._set_status(
            f"{len(price_df)} trading days loaded | "
            f"{len(acc_dates)} accumulation events | {len(dist_dates)} distribution events"
        )

    # ------------------------------------------------------------------
    # External entry point (called from Overview double-click)
    # ------------------------------------------------------------------

    def load_ticker(self, ticker: str):
        tickers = db_module.get_all_tickers()
        self._ticker_combo["values"] = tickers
        self._ticker_var.set(ticker)
        self._start_load()

    def refresh_tickers(self):
        tickers = db_module.get_all_tickers()
        self._ticker_combo["values"] = tickers
