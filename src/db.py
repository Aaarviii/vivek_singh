"""SQLite schema creation, CSV loading, SQL views, and read-only query helpers."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Optional

import pandas as pd

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "db" / "library.db"
DEFAULT_PROCESSED_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"

SCHEMA_SQL = """
DROP VIEW IF EXISTS v_acquisition_candidates;
DROP VIEW IF EXISTS v_spend_by_vendor;
DROP VIEW IF EXISTS v_spend_by_category;
DROP VIEW IF EXISTS v_demand_vs_copies;

DROP TABLE IF EXISTS data_quality_log;
DROP TABLE IF EXISTS duplicate_review;
DROP TABLE IF EXISTS budgets;
DROP TABLE IF EXISTS invoices;
DROP TABLE IF EXISTS requests;
DROP TABLE IF EXISTS loans;
DROP TABLE IF EXISTS catalogue_records;
DROP TABLE IF EXISTS master_catalogue;

CREATE TABLE master_catalogue (
    master_id TEXT PRIMARY KEY,
    isbn13 TEXT,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    category TEXT NOT NULL,
    total_copies INTEGER NOT NULL,
    publication_year INTEGER,
    record_count INTEGER NOT NULL,
    branches TEXT,
    title_author_key TEXT
);

CREATE TABLE catalogue_records (
    record_id TEXT PRIMARY KEY,
    master_id TEXT NOT NULL,
    raw_isbn TEXT,
    clean_isbn TEXT,
    raw_title TEXT,
    clean_title TEXT,
    author TEXT,
    clean_author TEXT,
    raw_category TEXT,
    clean_category TEXT,
    branch TEXT NOT NULL,
    copies INTEGER NOT NULL,
    publication_year INTEGER,
    title_author_key TEXT,
    is_duplicate_record INTEGER NOT NULL,
    duplicate_group_id TEXT,
    FOREIGN KEY (master_id) REFERENCES master_catalogue(master_id)
);

CREATE TABLE loans (
    loan_id TEXT PRIMARY KEY,
    record_id TEXT NOT NULL,
    master_id TEXT,
    clean_isbn TEXT,
    category TEXT,
    branch TEXT NOT NULL,
    loan_date TEXT NOT NULL,
    FOREIGN KEY (record_id) REFERENCES catalogue_records(record_id),
    FOREIGN KEY (master_id) REFERENCES master_catalogue(master_id)
);

CREATE TABLE requests (
    request_id TEXT PRIMARY KEY,
    master_id TEXT,
    is_held_in_catalogue INTEGER NOT NULL,
    raw_isbn TEXT,
    clean_isbn TEXT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    raw_category TEXT,
    branch TEXT NOT NULL,
    request_date TEXT NOT NULL,
    status TEXT NOT NULL,
    est_price REAL,
    FOREIGN KEY (master_id) REFERENCES master_catalogue(master_id)
);

CREATE TABLE invoices (
    invoice_no TEXT PRIMARY KEY,
    vendor TEXT NOT NULL,
    raw_vendor TEXT,
    master_id TEXT,
    raw_isbn TEXT,
    clean_isbn TEXT,
    title TEXT NOT NULL,
    qty INTEGER NOT NULL,
    unit_price REAL,
    amount REAL,
    category TEXT NOT NULL,
    raw_category TEXT,
    invoice_date TEXT NOT NULL,
    needs_review INTEGER NOT NULL,
    review_reason TEXT,
    FOREIGN KEY (master_id) REFERENCES master_catalogue(master_id)
);

CREATE TABLE budgets (
    category TEXT NOT NULL,
    fiscal_year TEXT NOT NULL,
    allocated_amount REAL NOT NULL,
    PRIMARY KEY (category, fiscal_year)
);

CREATE TABLE duplicate_review (
    group_id TEXT PRIMARY KEY,
    master_id TEXT NOT NULL,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    number_of_records INTEGER NOT NULL,
    raw_isbns TEXT,
    reason_for_match TEXT,
    combined_copies INTEGER NOT NULL,
    categories_seen TEXT,
    FOREIGN KEY (master_id) REFERENCES master_catalogue(master_id)
);

CREATE TABLE data_quality_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_type TEXT NOT NULL,
    dataset TEXT NOT NULL,
    total_checked INTEGER NOT NULL,
    count_fixed INTEGER NOT NULL,
    count_unresolved INTEGER NOT NULL,
    details TEXT
);

CREATE INDEX idx_cat_records_master ON catalogue_records(master_id);
CREATE INDEX idx_cat_records_branch ON catalogue_records(branch);
CREATE INDEX idx_cat_records_dup ON catalogue_records(duplicate_group_id);
CREATE INDEX idx_loans_master ON loans(master_id);
CREATE INDEX idx_loans_date ON loans(loan_date);
CREATE INDEX idx_loans_branch ON loans(branch);
CREATE INDEX idx_requests_master ON requests(master_id);
CREATE INDEX idx_requests_status ON requests(status);
CREATE INDEX idx_invoices_vendor ON invoices(vendor);
CREATE INDEX idx_invoices_category ON invoices(category);
CREATE INDEX idx_invoices_review ON invoices(needs_review);
CREATE INDEX idx_invoices_date ON invoices(invoice_date);
"""

VIEWS_SQL = """
CREATE VIEW v_demand_vs_copies AS
WITH loan_agg AS (
    SELECT
        master_id,
        COUNT(*) AS total_loans,
        SUM(CASE WHEN loan_date >= '2026-04-01' AND loan_date <= '2026-06-30' THEN 1 ELSE 0 END) AS recent_3m_loans,
        SUM(CASE WHEN loan_date >= '2026-01-01' AND loan_date <= '2026-03-31' THEN 1 ELSE 0 END) AS prev_3m_loans
    FROM loans
    WHERE master_id IS NOT NULL
    GROUP BY master_id
),
req_agg AS (
    SELECT
        master_id,
        COUNT(*) AS open_requests
    FROM requests
    WHERE master_id IS NOT NULL AND status = 'Open'
    GROUP BY master_id
)
SELECT
    m.master_id,
    m.isbn13,
    m.title,
    m.author,
    m.category,
    m.branches,
    m.total_copies,
    COALESCE(l.total_loans, 0) AS total_loans,
    COALESCE(l.recent_3m_loans, 0) AS recent_3m_loans,
    COALESCE(l.prev_3m_loans, 0) AS prev_3m_loans,
    COALESCE(r.open_requests, 0) AS open_requests,
    ROUND(CAST(COALESCE(l.total_loans, 0) AS REAL) / NULLIF(m.total_copies, 0), 2) AS loans_per_copy,
    ROUND(
        (CAST(COALESCE(l.total_loans, 0) AS REAL) / NULLIF(m.total_copies, 0))
        + COALESCE(r.open_requests, 0),
        2
    ) AS demand_pressure
FROM master_catalogue m
LEFT JOIN loan_agg l ON m.master_id = l.master_id
LEFT JOIN req_agg r ON m.master_id = r.master_id;

CREATE VIEW v_spend_by_category AS
WITH valid_inv AS (
    SELECT
        category,
        COUNT(*) AS invoice_count,
        SUM(qty) AS total_qty,
        ROUND(SUM(amount), 2) AS total_spend,
        ROUND(AVG(unit_price), 2) AS avg_unit_price
    FROM invoices
    WHERE needs_review = 0
    GROUP BY category
)
SELECT
    b.category,
    b.fiscal_year,
    ROUND(b.allocated_amount, 2) AS allocated_amount,
    COALESCE(v.invoice_count, 0) AS invoice_count,
    COALESCE(v.total_qty, 0) AS total_qty,
    COALESCE(v.total_spend, 0.0) AS total_spend,
    COALESCE(v.avg_unit_price, 0.0) AS avg_unit_price,
    ROUND(CASE WHEN b.allocated_amount > 0 THEN (COALESCE(v.total_spend, 0.0) / b.allocated_amount) * 100.0 ELSE 0.0 END, 2) AS budget_utilisation_pct,
    ROUND(b.allocated_amount - COALESCE(v.total_spend, 0.0), 2) AS remaining_budget,
    CASE WHEN COALESCE(v.total_spend, 0.0) > b.allocated_amount THEN 1 ELSE 0 END AS overspend_flag
FROM budgets b
LEFT JOIN valid_inv v ON b.category = v.category;

CREATE VIEW v_spend_by_vendor AS
WITH totals AS (
    SELECT COALESCE(SUM(amount), 0.0) AS grand_total
    FROM invoices
    WHERE needs_review = 0
)
SELECT
    i.vendor,
    COUNT(*) AS invoice_count,
    SUM(i.qty) AS total_qty,
    ROUND(SUM(i.amount), 2) AS total_spend,
    ROUND(AVG(i.unit_price), 2) AS avg_unit_price,
    ROUND(
        CASE WHEN t.grand_total > 0 THEN (SUM(i.amount) / t.grand_total) * 100.0 ELSE 0.0 END,
        2
    ) AS spend_share_pct
FROM invoices i
CROSS JOIN totals t
WHERE i.needs_review = 0
GROUP BY i.vendor, t.grand_total
ORDER BY total_spend DESC;

CREATE VIEW v_acquisition_candidates AS
WITH title_prices AS (
    SELECT
        master_id,
        ROUND(AVG(unit_price), 2) AS title_avg_price
    FROM invoices
    WHERE needs_review = 0 AND master_id IS NOT NULL AND unit_price IS NOT NULL
    GROUP BY master_id
),
cat_prices AS (
    SELECT
        category,
        ROUND(AVG(unit_price), 2) AS cat_avg_price
    FROM invoices
    WHERE needs_review = 0 AND unit_price IS NOT NULL
    GROUP BY category
),
held_candidates AS (
    SELECT
        d.master_id AS candidate_id,
        d.isbn13,
        d.title,
        d.author,
        d.category,
        1 AS is_held,
        d.total_copies,
        d.total_loans,
        d.loans_per_copy,
        d.open_requests,
        d.recent_3m_loans,
        d.prev_3m_loans,
        ROUND(
            CASE
                WHEN d.prev_3m_loans > 0 THEN ((CAST(d.recent_3m_loans AS REAL) - d.prev_3m_loans) / d.prev_3m_loans)
                WHEN d.recent_3m_loans > 0 THEN 1.0
                ELSE 0.0
            END,
            4
        ) AS trend_ratio,
        COALESCE(tp.title_avg_price, cp.cat_avg_price, 500.0) AS est_unit_price,
        COALESCE(sc.remaining_budget, 0.0) AS category_remaining_budget
    FROM v_demand_vs_copies d
    LEFT JOIN title_prices tp ON d.master_id = tp.master_id
    LEFT JOIN cat_prices cp ON d.category = cp.category
    LEFT JOIN v_spend_by_category sc ON d.category = sc.category
    WHERE d.loans_per_copy >= 8.0 OR d.open_requests > 0
),
unheld_requests AS (
    SELECT
        'NEW-' || COALESCE(r.clean_isbn, REPLACE(UPPER(r.title), ' ', '_')) AS candidate_id,
        MAX(r.clean_isbn) AS isbn13,
        MAX(r.title) AS title,
        'Requested New Title' AS author,
        r.category,
        0 AS is_held,
        0 AS total_copies,
        0 AS total_loans,
        0.0 AS loans_per_copy,
        SUM(CASE WHEN r.status = 'Open' THEN 1 ELSE 0 END) AS open_requests,
        0 AS recent_3m_loans,
        0 AS prev_3m_loans,
        0.0 AS trend_ratio,
        ROUND(COALESCE(AVG(NULLIF(r.est_price, 0)), cp.cat_avg_price, 500.0), 2) AS est_unit_price,
        COALESCE(sc.remaining_budget, 0.0) AS category_remaining_budget
    FROM requests r
    LEFT JOIN cat_prices cp ON r.category = cp.category
    LEFT JOIN v_spend_by_category sc ON r.category = sc.category
    WHERE r.is_held_in_catalogue = 0
    GROUP BY COALESCE(r.clean_isbn, REPLACE(UPPER(r.title), ' ', '_')), r.category
    HAVING SUM(CASE WHEN r.status = 'Open' THEN 1 ELSE 0 END) > 0
)
SELECT
    candidate_id,
    isbn13,
    title,
    author,
    category,
    is_held,
    total_copies,
    total_loans,
    loans_per_copy,
    open_requests,
    recent_3m_loans,
    prev_3m_loans,
    trend_ratio,
    est_unit_price,
    category_remaining_budget,
    ROUND(
        CASE
            WHEN is_held = 1 THEN
                (0.50 * loans_per_copy)
                + (3.0 * open_requests)
                + (15.0 * MIN(MAX(trend_ratio, -0.5), 2.0))
            ELSE
                12.0 + (8.0 * open_requests)
        END,
        2
    ) AS candidate_score
FROM (
    SELECT * FROM held_candidates
    UNION ALL
    SELECT * FROM unheld_requests
)
ORDER BY candidate_score DESC;
"""

_FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX|TRUNCATE)\b",
    flags=re.IGNORECASE,
)


def build_database(
    processed_dir: Path | str | None = None,
    db_path: Path | str | None = None,
) -> Path:
    """Create the SQLite database, load all processed CSVs, and build SQL views."""
    proc = Path(processed_dir) if processed_dir else DEFAULT_PROCESSED_DIR
    target_db = Path(db_path) if db_path else DEFAULT_DB_PATH
    target_db.parent.mkdir(parents=True, exist_ok=True)

    if target_db.exists():
        target_db.unlink()

    conn = sqlite3.connect(target_db)
    try:
        conn.executescript(SCHEMA_SQL)

        tables = [
            "master_catalogue",
            "catalogue_records",
            "loans",
            "requests",
            "invoices",
            "budgets",
            "duplicate_review",
            "data_quality_log",
        ]
        for table in tables:
            csv_file = proc / f"{table}.csv"
            df = pd.read_csv(csv_file)
            df.to_sql(table, conn, if_exists="append", index=False)

        conn.executescript(VIEWS_SQL)
        conn.commit()
    finally:
        conn.close()

    return target_db


def query_df(
    sql: str,
    params: tuple = (),
    db_path: Path | str | None = None,
) -> pd.DataFrame:
    """Execute a parameterized read-only SQL query and return a DataFrame."""
    target_db = Path(db_path) if db_path else DEFAULT_DB_PATH
    conn = sqlite3.connect(f"file:{target_db}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def _strip_sql_comments(sql: str) -> str:
    """Remove SQL line and block comments for safe read-only validation."""
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    no_line = re.sub(r"--[^\n]*", " ", no_block)
    return no_line.strip()


def execute_user_select(
    sql: str,
    db_path: Path | str | None = None,
    max_rows: int = 500,
) -> pd.DataFrame:
    """Validate and execute a user-supplied read-only SELECT/WITH SQL query."""
    cleaned = _strip_sql_comments(sql).rstrip(";").strip()
    if not cleaned:
        raise ValueError("Please enter a SELECT SQL query.")

    # Disallow multiple statements separated by semicolons
    if ";" in cleaned:
        raise ValueError("Multiple SQL statements are not permitted. Run one SELECT query at a time.")

    upper = cleaned.upper()
    if not (upper.startswith("SELECT") or upper.startswith("WITH")):
        raise ValueError("Only read-only SELECT (or WITH ... SELECT) queries are permitted.")

    match = _FORBIDDEN_SQL_RE.search(cleaned)
    if match:
        raise ValueError(f"Blocked non-read-only keyword '{match.group(1).upper()}'. Only SELECT queries are allowed.")

    df = query_df(cleaned, db_path=db_path)
    if len(df) > max_rows:
        return df.head(max_rows)
    return df


if __name__ == "__main__":
    out_db = build_database()
    print(f"SQLite database built at: {out_db}")
    for view_name in [
        "v_demand_vs_copies",
        "v_spend_by_category",
        "v_spend_by_vendor",
        "v_acquisition_candidates",
    ]:
        count = query_df(f"SELECT COUNT(*) AS n FROM {view_name}", db_path=out_db)["n"].iloc[0]
        print(f"  View {view_name}: {count} rows")
