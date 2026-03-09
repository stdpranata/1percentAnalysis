"""
Parse IDX 'Pemegang Saham di atas 5%' PDF files into structured DataFrames.
Outputs normalized rows suitable for insertion into the SQLite database.
"""

import os
import re
import numpy as np
import pandas as pd
import pdfplumber

RESULTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "results")
os.makedirs(RESULTS_DIR, exist_ok=True)


def _extract_date_from_header(header_text: str) -> str:
    """Extract 'DD-MON-YYYY' date string from a column header."""
    match = re.search(r"(\d{1,2}-[A-Z]{3}-\d{4})", header_text)
    return match.group(1) if match else ""


def _build_final_header(raw_header: list) -> list[str]:
    """
    Convert raw merged table header into a flat list of column names.
    Handles the 3-column span for 'Kepemilikan Per DATE' groups.
    """
    final_header = []
    i = 0
    while i < len(raw_header):
        h = (raw_header[i] or "").strip()
        if "kepemilikan per" in h.lower():
            date_str = _extract_date_from_header(h)
            final_header.extend([
                f"Kepemilikan Per {date_str} - Jumlah Saham",
                f"Kepemilikan Per {date_str} - Saham Gabungan Per Investor",
                f"Kepemilikan Per {date_str} - Persentase",
            ])
            i += 3
        else:
            if h:
                final_header.append(h)
            i += 1
    return final_header


def parse_pdf_to_dataframe(pdf_path: str, log_callback=None) -> pd.DataFrame:
    """
    Parse an IDX shareholder PDF and return a clean, normalized DataFrame.

    Each row represents one shareholder for one emiten with columns:
        Kode Efek, Nama Emiten, Nama Pemegang Rekening Efek,
        Kepemilikan Per {DATE-1} - Jumlah Saham,
        Kepemilikan Per {DATE-1} - Saham Gabungan Per Investor,
        Kepemilikan Per {DATE-1} - Persentase,
        Kepemilikan Per {DATE-2} - Jumlah Saham,
        Kepemilikan Per {DATE-2} - Saham Gabungan Per Investor,
        Kepemilikan Per {DATE-2} - Persentase,

    Parameters
    ----------
    pdf_path : str
        Path to the PDF file.
    log_callback : callable | None
        Optional function(str) for progress messages.

    Returns
    -------
    pd.DataFrame of all rows (not yet filtered by change).
    """

    def log(msg: str):
        if log_callback:
            log_callback(msg)
        print(msg)

    all_rows = []
    final_header = []

    with pdfplumber.open(pdf_path) as pdf:
        total_pages = len(pdf.pages)
        log(f"PDF has {total_pages} pages.")

        for page_idx, page in enumerate(pdf.pages[1:], start=2):
            log(f"Parsing page {page_idx - 1} of {total_pages - 1}...")
            table = page.extract_table()
            if not table:
                log(f"  No table found on page {page_idx}, skipping.")
                continue

            raw_header = table[0] if len(table) > 0 else []
            data_rows = table[2:] if len(table) > 2 else []

            if not final_header and raw_header:
                final_header = _build_final_header(raw_header)

            all_rows.extend(data_rows)

    if not all_rows:
        return pd.DataFrame()

    # Pad or trim rows to match header length
    n_cols = len(final_header)
    normalized_rows = []
    for row in all_rows:
        if len(row) < n_cols:
            row = row + [None] * (n_cols - len(row))
        elif len(row) > n_cols:
            row = row[:n_cols]
        normalized_rows.append(row)

    df = pd.DataFrame(normalized_rows, columns=final_header)

    # Drop address/domicile columns if present
    drop_cols = ["Alamat", "Alamat (Lanjutan)", "Domisili"]
    df = df.drop(columns=[c for c in drop_cols if c in df.columns])

    # Normalize string values
    for col in df.columns:
        df[col] = (
            df[col]
            .astype(str)
            .str.strip()
            .replace(["None", "none", ""], np.nan)
            .str.replace(",", "", regex=False)
            .str.replace("%", "", regex=False)
        )

    # Convert numeric columns (all 'Kepemilikan' columns are numeric)
    numeric_cols = [c for c in df.columns if "Kepemilikan Per" in c]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    # Drop rows that have no Kode Efek (header repetitions, blank rows)
    if "Kode Efek" in df.columns:
        df = df[df["Kode Efek"].notna() & (df["Kode Efek"].str.strip() != "")]
        df = df[~df["Kode Efek"].str.lower().isin(["kode efek", "none"])]

    df = df.reset_index(drop=True)
    log(f"Parsed {len(df)} shareholder rows.")
    return df


def get_report_dates(df: pd.DataFrame) -> tuple[str, str]:
    """
    Extract the two report date strings from the column names.
    Returns (prev_date_str, curr_date_str) e.g. ('29-OCT-2025', '05-NOV-2025').
    """
    perc_cols = sorted([c for c in df.columns if "Persentase" in c])
    if len(perc_cols) < 2:
        return ("", "")
    prev = re.search(r"Per (.+?) -", perc_cols[-2])
    curr = re.search(r"Per (.+?) -", perc_cols[-1])
    return (
        prev.group(1) if prev else "",
        curr.group(1) if curr else "",
    )
