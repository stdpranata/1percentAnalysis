# IDX 1% Ownership Analyser

A desktop application for tracking and analysing major (5%+) shareholder ownership changes on the Indonesia Stock Exchange (IDX).

Fetches official IDX disclosures ("Pemegang Saham di atas 5%"), parses them, stores history locally, and surfaces actionable insights through four analytical views.

---

## Features

| Tab | What it does |
|---|---|
| **Overview** | Fetch the latest (or a specific date) IDX report, detect ownership changes, display them colour-coded by type |
| **History** | Track ownership % trends over time — by stock ticker or by shareholder name |
| **Price Chart** | Candlestick chart for any IDX stock with vertical markers showing when accumulation/distribution events occurred |
| **Smart Money** | Aggregate view of which institutions are net buying or selling across all stocks |

### Change Classification

Every shareholder record is classified as one of:

- `▲ Accumulation` — shareholder increased stake
- `▼ Distribution` — shareholder decreased stake
- `★ New Entry` — shareholder crossed the 5% threshold (was not in previous report)
- `✕ Exit` — shareholder fell below 5%

---

## Requirements

- Python 3.11+
- Windows (desktop GUI via Tkinter/ttkbootstrap)

## Installation

```bash
pip install -r requirements.txt
```

## Running

```bash
python run.py
```

---

## Project Structure

```
1percentAnalysis/
├── run.py                    # Entry point
├── requirements.txt
├── data/
│   ├── downloads/            # Downloaded IDX PDFs (git-ignored)
│   └── db.sqlite             # Local history database (git-ignored)
├── results/                  # Exported CSVs (git-ignored)
├── modules/
│   ├── idx_fetcher.py        # IDX API → download PDF
│   ├── pdf_parser.py         # Parse PDF → DataFrame
│   ├── db.py                 # SQLite read/write layer
│   ├── change_engine.py      # Detect & classify ownership changes
│   └── price_fetcher.py      # yfinance integration for IDX stocks
└── ui/
    ├── main.py               # App window & tab wiring
    ├── tab_overview.py       # Overview tab
    ├── tab_history.py        # History tab
    ├── tab_price.py          # Price Chart tab
    └── tab_smartmoney.py     # Smart Money tab
```

---

## Data Source

IDX official disclosure API:
`https://www.idx.co.id/primary/ListedCompany/GetAnnouncement`

Filtered by keyword: `Pemegang Saham di atas 5%`

Price data sourced from Yahoo Finance via `yfinance` (`.JK` suffix for IDX stocks).

---

## Workflow

1. Open app → **Overview** tab → click **Fetch & Analyse**
2. App downloads the latest PDF, parses it, stores it in SQLite
3. Changes table shows all detected accumulation/distribution events
4. Double-click any row → jumps to **Price Chart** for that stock
5. Repeat daily/weekly to build historical data
6. After multiple reports, **History** and **Smart Money** tabs become useful

---

## Credits

PDF fetching approach adapted from [araafario/idx-5percent-shareholders-scraper](https://github.com/araafario/idx-5percent-shareholders-scraper).
Original credits: Hengky Adinata and Remora Trader.
