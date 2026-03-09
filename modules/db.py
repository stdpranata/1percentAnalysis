"""
SQLite database layer for storing and querying historical IDX shareholder data.

Schema
------
reports(id, report_date TEXT UNIQUE, pdf_path TEXT, loaded_at TEXT)
    One row per PDF report ingested.

snapshots(id, report_date TEXT, kode_efek TEXT, nama_emiten TEXT,
          nama_pemegang TEXT, jumlah_saham REAL, saham_gabungan REAL,
          persentase REAL)
    One row per shareholder per report date (the CURRENT period data).
    The 'previous period' columns from the PDF are stored as a separate
    snapshot row for that prior date when the prior date has been loaded.

changes(id, report_date TEXT, kode_efek TEXT, nama_emiten TEXT,
        nama_pemegang TEXT,
        prev_date TEXT, prev_saham REAL, prev_persentase REAL,
        curr_date TEXT, curr_saham REAL, curr_persentase REAL,
        delta_saham REAL, delta_persentase REAL, change_type TEXT)
    Derived table: computed by change_engine, one row per detected change.
"""

import os
import sqlite3
from datetime import datetime

import pandas as pd

DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "data", "db.sqlite"
)


def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tables if they don't exist."""
    conn = _get_conn()
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS reports (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                report_date TEXT    UNIQUE NOT NULL,
                pdf_path    TEXT,
                loaded_at   TEXT    NOT NULL
            );

            CREATE TABLE IF NOT EXISTS snapshots (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                report_date     TEXT    NOT NULL,
                kode_efek       TEXT    NOT NULL,
                nama_emiten     TEXT,
                nama_pemegang   TEXT    NOT NULL,
                jumlah_saham    REAL    DEFAULT 0,
                saham_gabungan  REAL    DEFAULT 0,
                persentase      REAL    DEFAULT 0,
                UNIQUE(report_date, kode_efek, nama_pemegang)
            );

            CREATE INDEX IF NOT EXISTS idx_snap_emiten
                ON snapshots(kode_efek);
            CREATE INDEX IF NOT EXISTS idx_snap_pemegang
                ON snapshots(nama_pemegang);
            CREATE INDEX IF NOT EXISTS idx_snap_date
                ON snapshots(report_date);

            CREATE TABLE IF NOT EXISTS changes (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                report_date       TEXT    NOT NULL,
                kode_efek         TEXT    NOT NULL,
                nama_emiten       TEXT,
                nama_pemegang     TEXT    NOT NULL,
                prev_date         TEXT,
                prev_saham        REAL    DEFAULT 0,
                prev_persentase   REAL    DEFAULT 0,
                curr_date         TEXT,
                curr_saham        REAL    DEFAULT 0,
                curr_persentase   REAL    DEFAULT 0,
                delta_saham       REAL    DEFAULT 0,
                delta_persentase  REAL    DEFAULT 0,
                change_type       TEXT,
                UNIQUE(report_date, kode_efek, nama_pemegang)
            );

            CREATE INDEX IF NOT EXISTS idx_chg_emiten
                ON changes(kode_efek);
            CREATE INDEX IF NOT EXISTS idx_chg_pemegang
                ON changes(nama_pemegang);
            CREATE INDEX IF NOT EXISTS idx_chg_date
                ON changes(report_date);
        """)
    conn.close()


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def is_report_loaded(report_date: str) -> bool:
    """Return True if this report_date has already been ingested."""
    conn = _get_conn()
    row = conn.execute(
        "SELECT id FROM reports WHERE report_date = ?", (report_date,)
    ).fetchone()
    conn.close()
    return row is not None


def register_report(report_date: str, pdf_path: str):
    """Mark a report as loaded."""
    conn = _get_conn()
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO reports(report_date, pdf_path, loaded_at) "
            "VALUES(?, ?, ?)",
            (report_date, pdf_path, datetime.utcnow().isoformat()),
        )
    conn.close()


def list_reports() -> pd.DataFrame:
    """Return all ingested reports as a DataFrame."""
    conn = _get_conn()
    df = pd.read_sql_query(
        "SELECT report_date, pdf_path, loaded_at FROM reports ORDER BY report_date DESC",
        conn,
    )
    conn.close()
    return df


# ---------------------------------------------------------------------------
# Snapshots
# ---------------------------------------------------------------------------

def insert_snapshots(report_date: str, rows: list[dict]):
    """
    Bulk-insert snapshot rows for a given report_date.
    Each dict must have keys: kode_efek, nama_emiten, nama_pemegang,
    jumlah_saham, saham_gabungan, persentase.
    Duplicate (report_date, kode_efek, nama_pemegang) rows are ignored.
    """
    conn = _get_conn()
    with conn:
        conn.executemany(
            """
            INSERT OR IGNORE INTO snapshots
                (report_date, kode_efek, nama_emiten, nama_pemegang,
                 jumlah_saham, saham_gabungan, persentase)
            VALUES
                (:report_date, :kode_efek, :nama_emiten, :nama_pemegang,
                 :jumlah_saham, :saham_gabungan, :persentase)
            """,
            [{**r, "report_date": report_date} for r in rows],
        )
    conn.close()


def get_snapshots_for_date(report_date: str) -> pd.DataFrame:
    conn = _get_conn()
    df = pd.read_sql_query(
        "SELECT * FROM snapshots WHERE report_date = ? ORDER BY kode_efek, nama_pemegang",
        conn,
        params=(report_date,),
    )
    conn.close()
    return df


def get_history_for_emiten(kode_efek: str) -> pd.DataFrame:
    """Return all snapshots for a given stock ticker, ordered by date."""
    conn = _get_conn()
    df = pd.read_sql_query(
        """
        SELECT report_date, nama_pemegang, jumlah_saham, saham_gabungan, persentase
        FROM snapshots
        WHERE kode_efek = ?
        ORDER BY report_date, nama_pemegang
        """,
        conn,
        params=(kode_efek,),
    )
    conn.close()
    return df


def get_history_for_shareholder(nama_pemegang: str) -> pd.DataFrame:
    """Return all snapshots for a specific shareholder across all emitens."""
    conn = _get_conn()
    df = pd.read_sql_query(
        """
        SELECT report_date, kode_efek, nama_emiten, jumlah_saham, saham_gabungan, persentase
        FROM snapshots
        WHERE nama_pemegang LIKE ?
        ORDER BY report_date, kode_efek
        """,
        conn,
        params=(f"%{nama_pemegang}%",),
    )
    conn.close()
    return df


def get_all_tickers() -> list[str]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT DISTINCT kode_efek FROM snapshots ORDER BY kode_efek"
    ).fetchall()
    conn.close()
    return [r["kode_efek"] for r in rows]


def get_all_shareholders() -> list[str]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT DISTINCT nama_pemegang FROM snapshots ORDER BY nama_pemegang"
    ).fetchall()
    conn.close()
    return [r["nama_pemegang"] for r in rows]


# ---------------------------------------------------------------------------
# Changes
# ---------------------------------------------------------------------------

def insert_changes(rows: list[dict]):
    """
    Bulk-insert detected change rows.
    Each dict must match the changes table columns.
    """
    conn = _get_conn()
    with conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO changes
                (report_date, kode_efek, nama_emiten, nama_pemegang,
                 prev_date, prev_saham, prev_persentase,
                 curr_date, curr_saham, curr_persentase,
                 delta_saham, delta_persentase, change_type)
            VALUES
                (:report_date, :kode_efek, :nama_emiten, :nama_pemegang,
                 :prev_date, :prev_saham, :prev_persentase,
                 :curr_date, :curr_saham, :curr_persentase,
                 :delta_saham, :delta_persentase, :change_type)
            """,
            rows,
        )
    conn.close()


def get_changes_for_date(report_date: str) -> pd.DataFrame:
    conn = _get_conn()
    df = pd.read_sql_query(
        """
        SELECT * FROM changes
        WHERE report_date = ?
        ORDER BY kode_efek, delta_persentase DESC
        """,
        conn,
        params=(report_date,),
    )
    conn.close()
    return df


def get_changes_for_emiten(kode_efek: str) -> pd.DataFrame:
    conn = _get_conn()
    df = pd.read_sql_query(
        """
        SELECT * FROM changes
        WHERE kode_efek = ?
        ORDER BY report_date DESC, delta_persentase DESC
        """,
        conn,
        params=(kode_efek,),
    )
    conn.close()
    return df


def get_all_changes(limit: int = 500) -> pd.DataFrame:
    conn = _get_conn()
    df = pd.read_sql_query(
        """
        SELECT * FROM changes
        ORDER BY report_date DESC, ABS(delta_persentase) DESC
        LIMIT ?
        """,
        conn,
        params=(limit,),
    )
    conn.close()
    return df


def get_smart_money_summary() -> pd.DataFrame:
    """
    Aggregate all changes by shareholder: net delta % across all stocks.
    Used for the Smart Money tab.
    """
    conn = _get_conn()
    df = pd.read_sql_query(
        """
        SELECT
            nama_pemegang,
            COUNT(DISTINCT kode_efek)               AS total_emiten,
            SUM(CASE WHEN change_type IN ('ACCUMULATION','NEW_ENTRY') THEN 1 ELSE 0 END) AS buy_events,
            SUM(CASE WHEN change_type IN ('DISTRIBUTION','EXIT')      THEN 1 ELSE 0 END) AS sell_events,
            ROUND(SUM(delta_persentase), 4)          AS net_delta_pct,
            ROUND(SUM(delta_saham), 0)               AS net_delta_saham,
            MAX(report_date)                         AS latest_activity
        FROM changes
        GROUP BY nama_pemegang
        ORDER BY ABS(net_delta_pct) DESC
        """,
        conn,
    )
    conn.close()
    return df


def get_latest_report_date() -> str | None:
    """Return the most recent report_date in the database, or None."""
    conn = _get_conn()
    row = conn.execute(
        "SELECT report_date FROM reports ORDER BY report_date DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return row["report_date"] if row else None
