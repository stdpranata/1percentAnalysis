"""
Change detection engine.

Processes a parsed PDF DataFrame, extracts CURRENT and PREVIOUS period data,
classifies each shareholder record into one of four change types, and
returns structured rows ready for DB insertion.

Change types
------------
ACCUMULATION : shareholder increased their stake (both periods present, prev < curr)
DISTRIBUTION : shareholder decreased their stake (both periods present, prev > curr)
NEW_ENTRY    : shareholder appears with 0% previous (crossed 5% threshold)
EXIT         : shareholder drops to 0% current (fell below 5% threshold)
NO_CHANGE    : identical percentages in both periods (still included for completeness)
"""

import re
import pandas as pd

from modules import db as db_module
from modules.pdf_parser import get_report_dates


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_date_col(col_name: str) -> str:
    """Extract 'DD-MON-YYYY' string from a column name."""
    m = re.search(r"Per (.+?) -", col_name)
    return m.group(1) if m else ""


def _classify(prev_pct: float, curr_pct: float) -> str:
    if prev_pct == 0 and curr_pct > 0:
        return "NEW_ENTRY"
    if prev_pct > 0 and curr_pct == 0:
        return "EXIT"
    if curr_pct > prev_pct:
        return "ACCUMULATION"
    if curr_pct < prev_pct:
        return "DISTRIBUTION"
    return "NO_CHANGE"


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def process_pdf_dataframe(
    df: pd.DataFrame,
    report_date: str,
    pdf_path: str,
    log_callback=None,
) -> dict:
    """
    Full pipeline: parse → store snapshots → compute changes → store changes.

    Parameters
    ----------
    df : pd.DataFrame
        Output of pdf_parser.parse_pdf_to_dataframe()
    report_date : str
        'YYYYMMDD' string for the report being processed.
    pdf_path : str
        Path to the source PDF (stored in reports table).
    log_callback : callable | None

    Returns
    -------
    dict:
        {
            'report_date': str,
            'snapshot_count': int,
            'change_count': int,
            'changes_df': pd.DataFrame   ← for immediate display
        }
    """

    def log(msg: str):
        if log_callback:
            log_callback(msg)
        print(msg)

    if df.empty:
        log("No data in DataFrame, aborting.")
        return {
            "report_date": report_date,
            "snapshot_count": 0,
            "change_count": 0,
            "changes_df": pd.DataFrame(),
        }

    # --- Identify column groups ---
    perc_cols = [c for c in df.columns if "Persentase" in c]
    saham_cols = [c for c in df.columns if "Jumlah Saham" in c]
    gabungan_cols = [c for c in df.columns if "Saham Gabungan" in c]

    if len(perc_cols) < 2:
        log("Could not find two 'Persentase' columns. Aborting.")
        return {
            "report_date": report_date,
            "snapshot_count": 0,
            "change_count": 0,
            "changes_df": pd.DataFrame(),
        }

    prev_perc_col, curr_perc_col = perc_cols[-2], perc_cols[-1]
    prev_saham_col = saham_cols[-2] if len(saham_cols) >= 2 else saham_cols[-1]
    curr_saham_col = saham_cols[-1]
    prev_gab_col = gabungan_cols[-2] if len(gabungan_cols) >= 2 else gabungan_cols[-1]
    curr_gab_col = gabungan_cols[-1]

    prev_date = _parse_date_col(prev_perc_col)
    curr_date = _parse_date_col(curr_perc_col)
    log(f"Report periods: {prev_date} → {curr_date}")

    # --- Build CURRENT snapshot rows ---
    snap_rows = []
    for _, row in df.iterrows():
        kode = str(row.get("Kode Efek", "")).strip()
        if not kode or kode.lower() in ("nan", "none"):
            continue
        snap_rows.append({
            "kode_efek": kode,
            "nama_emiten": str(row.get("Nama Emiten", "")).strip(),
            "nama_pemegang": str(row.get("Nama Pemegang Rekening Efek", "")).strip(),
            "jumlah_saham": float(row.get(curr_saham_col, 0) or 0),
            "saham_gabungan": float(row.get(curr_gab_col, 0) or 0),
            "persentase": float(row.get(curr_perc_col, 0) or 0),
        })

    log(f"Inserting {len(snap_rows)} snapshot rows for {report_date}...")
    db_module.insert_snapshots(report_date, snap_rows)
    db_module.register_report(report_date, pdf_path)

    # --- Compute changes ---
    change_rows = []
    for _, row in df.iterrows():
        kode = str(row.get("Kode Efek", "")).strip()
        if not kode or kode.lower() in ("nan", "none"):
            continue

        prev_pct = float(row.get(prev_perc_col, 0) or 0)
        curr_pct = float(row.get(curr_perc_col, 0) or 0)
        prev_shr = float(row.get(prev_saham_col, 0) or 0)
        curr_shr = float(row.get(curr_saham_col, 0) or 0)

        change_type = _classify(prev_pct, curr_pct)

        change_rows.append({
            "report_date": report_date,
            "kode_efek": kode,
            "nama_emiten": str(row.get("Nama Emiten", "")).strip(),
            "nama_pemegang": str(row.get("Nama Pemegang Rekening Efek", "")).strip(),
            "prev_date": prev_date,
            "prev_saham": prev_shr,
            "prev_persentase": prev_pct,
            "curr_date": curr_date,
            "curr_saham": curr_shr,
            "curr_persentase": curr_pct,
            "delta_saham": curr_shr - prev_shr,
            "delta_persentase": round(curr_pct - prev_pct, 4),
            "change_type": change_type,
        })

    # Filter only actual changes for the changes table
    actual_changes = [r for r in change_rows if r["change_type"] != "NO_CHANGE"]
    log(f"Detected {len(actual_changes)} ownership changes.")
    db_module.insert_changes(actual_changes)

    changes_df = pd.DataFrame(actual_changes)
    return {
        "report_date": report_date,
        "snapshot_count": len(snap_rows),
        "change_count": len(actual_changes),
        "changes_df": changes_df,
    }


def get_changes_display_df(report_date: str) -> pd.DataFrame:
    """
    Retrieve changes for a report date formatted for the Overview tab.
    Adds a human-readable 'Direction' label and sorts by magnitude.
    """
    df = db_module.get_changes_for_date(report_date)
    if df.empty:
        return df

    label_map = {
        "ACCUMULATION": "▲ Accumulation",
        "DISTRIBUTION": "▼ Distribution",
        "NEW_ENTRY":    "★ New Entry",
        "EXIT":         "✕ Exit",
    }
    df["Direction"] = df["change_type"].map(label_map).fillna(df["change_type"])
    df["delta_persentase"] = df["delta_persentase"].round(4)

    display_cols = [
        "kode_efek", "nama_emiten", "nama_pemegang",
        "prev_persentase", "curr_persentase", "delta_persentase",
        "Direction", "prev_date", "curr_date",
    ]
    return df[[c for c in display_cols if c in df.columns]]
