"""
Application entry point.

Builds the main window with four tabs:
  1. Overview     — fetch & analyse the latest IDX 5%+ report
  2. History      — ownership trends over time (by stock or by shareholder)
  3. Price Chart  — candlestick chart + ownership change markers
  4. Smart Money  — aggregate institutional activity dashboard
"""

import sys
import os

# Ensure workspace root is on the path when running from ui/ or root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ttkbootstrap as tb
from ttkbootstrap.constants import *

from modules import db as db_module
from ui.tab_overview import OverviewTab
from ui.tab_history import HistoryTab
from ui.tab_price import PriceTab
from ui.tab_smartmoney import SmartMoneyTab


class App:
    def __init__(self):
        db_module.init_db()

        self.root = tb.Window(themename="litera")
        self.root.title("IDX 1% Ownership Analyser")
        self.root.geometry("1200x750")
        self.root.minsize(900, 600)

        self._build_header()
        self._build_tabs()
        self._bind_tab_switch()

        # Pre-populate from existing DB on startup
        self._overview.refresh_report_list()

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------

    def _build_header(self):
        header = tb.Frame(self.root, bootstyle="dark")
        header.pack(fill="x")
        tb.Label(
            header,
            text="  IDX 5%+ Shareholder Ownership Analyser",
            bootstyle="inverse-dark",
            font=("", 13, "bold"),
            padding=(0, 8),
        ).pack(side="left")
        tb.Label(
            header,
            text="Indonesia Stock Exchange — Major Ownership Tracker  ",
            bootstyle="inverse-dark",
            font=("", 9),
            padding=(0, 8),
        ).pack(side="right")

    # ------------------------------------------------------------------
    # Tabs
    # ------------------------------------------------------------------

    def _build_tabs(self):
        self._nb = tb.Notebook(self.root, bootstyle="dark")
        self._nb.pack(fill="both", expand=True, padx=0, pady=0)

        overview_frame = tb.Frame(self._nb)
        history_frame = tb.Frame(self._nb)
        price_frame = tb.Frame(self._nb)
        smart_frame = tb.Frame(self._nb)

        self._nb.add(overview_frame, text="  Overview  ")
        self._nb.add(history_frame, text="  History  ")
        self._nb.add(price_frame, text="  Price Chart  ")
        self._nb.add(smart_frame, text="  Smart Money  ")

        self._overview = OverviewTab(overview_frame, self)
        self._history = HistoryTab(history_frame, self)
        self._price = PriceTab(price_frame, self)
        self._smart = SmartMoneyTab(smart_frame, self)

    def _bind_tab_switch(self):
        self._nb.bind("<<NotebookTabChanged>>", self._on_tab_change)

    def _on_tab_change(self, event):
        tab_idx = self._nb.index("current")
        if tab_idx == 1:   # History
            self._history.refresh_dropdowns()
        elif tab_idx == 2:  # Price
            self._price.refresh_tickers()
        elif tab_idx == 3:  # Smart Money
            self._smart.refresh()

    # ------------------------------------------------------------------
    # Cross-tab navigation helpers
    # ------------------------------------------------------------------

    def open_price_tab(self, ticker: str):
        """Switch to Price tab and load a specific ticker."""
        self._nb.select(2)
        self._price.load_ticker(ticker)

    def open_holder_history(self, holder_name: str):
        """Switch to History tab and search for a specific shareholder."""
        self._nb.select(1)
        self._history.load_ticker_or_holder(holder_name)

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------

    def run(self):
        self.root.mainloop()


def main():
    app = App()
    app.run()


if __name__ == "__main__":
    main()
