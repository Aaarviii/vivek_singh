"""Analytics measures, greedy acquisition budgeting, and narrative interpretation."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from src.db import DEFAULT_DB_PATH, query_df


def format_inr(amount: float | int | None, decimals: int = 0) -> str:
    """Format a numeric amount as Rs with Indian digit grouping (e.g. Rs 1,23,456)."""
    if amount is None or pd.isna(amount):
        return "Rs 0"
    value = float(amount)
    negative = value < 0
    value = abs(value)

    if decimals > 0:
        formatted = f"{value:.{decimals}f}"
        int_part, dec_part = formatted.split(".")
    else:
        int_part = str(int(round(value)))
        dec_part = ""

    if len(int_part) > 3:
        last_three = int_part[-3:]
        rest = int_part[:-3]
        groups: List[str] = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        grouped = ",".join(groups) + "," + last_three
    else:
        grouped = int_part

    prefix = "-Rs " if negative else "Rs "
    return f"{prefix}{grouped}.{dec_part}" if dec_part else f"{prefix}{grouped}"


def _placeholders(items: Sequence[str]) -> str:
    """Return SQLite parameter placeholders for an IN clause."""
    return ", ".join(["?"] * len(items))


def get_filter_options(db_path: Path | str | None = None) -> Dict[str, Any]:
    """Read available branches, categories, and min/max dates from SQLite."""
    branches = query_df(
        "SELECT DISTINCT branch FROM catalogue_records ORDER BY branch", db_path=db_path
    )["branch"].tolist()
    categories = query_df(
        "SELECT DISTINCT category FROM master_catalogue ORDER BY category", db_path=db_path
    )["category"].tolist()
    date_bounds = query_df(
        """
        SELECT
            MIN(d) AS min_date,
            MAX(d) AS max_date
        FROM (
            SELECT MIN(loan_date) AS d FROM loans
            UNION ALL SELECT MAX(loan_date) FROM loans
            UNION ALL SELECT MIN(invoice_date) FROM invoices
            UNION ALL SELECT MAX(invoice_date) FROM invoices
        )
        """,
        db_path=db_path,
    ).iloc[0]
    return {
        "branches": branches,
        "categories": categories,
        "min_date": date.fromisoformat(str(date_bounds["min_date"])),
        "max_date": date.fromisoformat(str(date_bounds["max_date"])),
    }


def _is_default_scope(
    branches: Sequence[str],
    categories: Sequence[str],
    start_date: str,
    end_date: str,
    all_branches: Sequence[str],
    all_categories: Sequence[str],
    min_date: str,
    max_date: str,
) -> bool:
    """Return True when sidebar filters match the unfiltered full dataset."""
    return (
        set(branches) == set(all_branches)
        and set(categories) == set(all_categories)
        and start_date <= min_date
        and end_date >= max_date
    )


def get_demand_vs_copies(
    branches: Sequence[str],
    categories: Sequence[str],
    start_date: str,
    end_date: str,
    shortage_threshold: float = 12.0,
    surplus_threshold: float = 4.0,
    db_path: Path | str | None = None,
) -> pd.DataFrame:
    """Compute demand vs copies per title from SQLite and classify Shortage/Balanced/Surplus."""
    if not branches or not categories:
        return pd.DataFrame(
            columns=[
                "master_id",
                "isbn13",
                "title",
                "author",
                "category",
                "branches",
                "total_copies",
                "total_loans",
                "recent_3m_loans",
                "prev_3m_loans",
                "open_requests",
                "loans_per_copy",
                "demand_pressure",
                "status_label",
            ]
        )

    opts = get_filter_options(db_path=db_path)
    use_view = _is_default_scope(
        branches,
        categories,
        start_date,
        end_date,
        opts["branches"],
        opts["categories"],
        opts["min_date"].isoformat(),
        opts["max_date"].isoformat(),
    )

    if use_view:
        df = query_df("SELECT * FROM v_demand_vs_copies", db_path=db_path)
    else:
        end_dt = date.fromisoformat(end_date)
        recent_start = (end_dt - timedelta(days=90)).isoformat()
        prev_start = (end_dt - timedelta(days=180)).isoformat()
        prev_end = (end_dt - timedelta(days=91)).isoformat()

        b_ph = _placeholders(branches)
        c_ph = _placeholders(categories)
        sql = f"""
        WITH branch_copies AS (
            SELECT
                master_id,
                SUM(copies) AS total_copies,
                GROUP_CONCAT(DISTINCT branch) AS branches
            FROM catalogue_records
            WHERE branch IN ({b_ph})
            GROUP BY master_id
        ),
        loan_agg AS (
            SELECT
                master_id,
                COUNT(*) AS total_loans,
                SUM(CASE WHEN loan_date >= ? AND loan_date <= ? THEN 1 ELSE 0 END) AS recent_3m_loans,
                SUM(CASE WHEN loan_date >= ? AND loan_date <= ? THEN 1 ELSE 0 END) AS prev_3m_loans
            FROM loans
            WHERE master_id IS NOT NULL
              AND branch IN ({b_ph})
              AND loan_date >= ? AND loan_date <= ?
            GROUP BY master_id
        ),
        req_agg AS (
            SELECT
                master_id,
                COUNT(*) AS open_requests
            FROM requests
            WHERE master_id IS NOT NULL
              AND status = 'Open'
              AND branch IN ({b_ph})
              AND request_date >= ? AND request_date <= ?
            GROUP BY master_id
        )
        SELECT
            m.master_id,
            m.isbn13,
            m.title,
            m.author,
            m.category,
            bc.branches,
            bc.total_copies,
            COALESCE(l.total_loans, 0) AS total_loans,
            COALESCE(l.recent_3m_loans, 0) AS recent_3m_loans,
            COALESCE(l.prev_3m_loans, 0) AS prev_3m_loans,
            COALESCE(r.open_requests, 0) AS open_requests,
            ROUND(CAST(COALESCE(l.total_loans, 0) AS REAL) / NULLIF(bc.total_copies, 0), 2) AS loans_per_copy,
            ROUND(
                (CAST(COALESCE(l.total_loans, 0) AS REAL) / NULLIF(bc.total_copies, 0))
                + COALESCE(r.open_requests, 0),
                2
            ) AS demand_pressure
        FROM master_catalogue m
        INNER JOIN branch_copies bc ON m.master_id = bc.master_id
        LEFT JOIN loan_agg l ON m.master_id = l.master_id
        LEFT JOIN req_agg r ON m.master_id = r.master_id
        WHERE m.category IN ({c_ph})
        """
        params = (
            tuple(branches)
            + (recent_start, end_date, prev_start, prev_end)
            + tuple(branches)
            + (start_date, end_date)
            + tuple(branches)
            + (start_date, end_date)
            + tuple(categories)
        )
        df = query_df(sql, params=params, db_path=db_path)

    if df.empty:
        df["status_label"] = pd.Series(dtype=str)
        return df

    df["loans_per_copy"] = df["loans_per_copy"].fillna(0.0)
    df["demand_pressure"] = df["demand_pressure"].fillna(0.0)

    def _classify(ratio: float) -> str:
        if ratio >= shortage_threshold:
            return "Shortage"
        if ratio <= surplus_threshold:
            return "Surplus"
        return "Balanced"

    df["status_label"] = df["loans_per_copy"].apply(_classify)
    return df.sort_values("demand_pressure", ascending=False).reset_index(drop=True)


def get_spend_by_category(
    categories: Sequence[str],
    start_date: str,
    end_date: str,
    budget_scale_pct: float = 100.0,
    db_path: Path | str | None = None,
) -> pd.DataFrame:
    """Return category spending, budget utilisation %, remaining budget, and overspend flag."""
    if not categories:
        return pd.DataFrame(
            columns=[
                "category",
                "fiscal_year",
                "allocated_amount",
                "invoice_count",
                "total_qty",
                "total_spend",
                "avg_unit_price",
                "budget_utilisation_pct",
                "remaining_budget",
                "overspend_flag",
            ]
        )

    opts = get_filter_options(db_path=db_path)
    full_dates = start_date <= opts["min_date"].isoformat() and end_date >= opts["max_date"].isoformat()
    c_ph = _placeholders(categories)

    if full_dates and set(categories) == set(opts["categories"]):
        df = query_df("SELECT * FROM v_spend_by_category", db_path=db_path)
    else:
        sql = f"""
        WITH valid_inv AS (
            SELECT
                category,
                COUNT(*) AS invoice_count,
                SUM(qty) AS total_qty,
                ROUND(SUM(amount), 2) AS total_spend,
                ROUND(AVG(unit_price), 2) AS avg_unit_price
            FROM invoices
            WHERE needs_review = 0
              AND category IN ({c_ph})
              AND invoice_date >= ? AND invoice_date <= ?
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
            0.0 AS budget_utilisation_pct,
            0.0 AS remaining_budget,
            0 AS overspend_flag
        FROM budgets b
        LEFT JOIN valid_inv v ON b.category = v.category
        WHERE b.category IN ({c_ph})
        """
        df = query_df(
            sql,
            params=tuple(categories) + (start_date, end_date) + tuple(categories),
            db_path=db_path,
        )

    if df.empty:
        return df

    scale = budget_scale_pct / 100.0
    df["allocated_amount"] = (df["allocated_amount"] * scale).round(2)
    df["budget_utilisation_pct"] = df.apply(
        lambda r: round((r["total_spend"] / r["allocated_amount"]) * 100.0, 2)
        if r["allocated_amount"] > 0
        else (100.0 if r["total_spend"] > 0 else 0.0),
        axis=1,
    )
    df["remaining_budget"] = (df["allocated_amount"] - df["total_spend"]).round(2)
    df["overspend_flag"] = (df["total_spend"] > df["allocated_amount"]).astype(int)
    return df.sort_values("budget_utilisation_pct", ascending=False).reset_index(drop=True)


def get_spend_by_vendor(
    categories: Sequence[str],
    start_date: str,
    end_date: str,
    db_path: Path | str | None = None,
) -> pd.DataFrame:
    """Return vendor spend totals, spend share %, and average unit price."""
    if not categories:
        return pd.DataFrame(
            columns=["vendor", "invoice_count", "total_qty", "total_spend", "avg_unit_price", "spend_share_pct"]
        )

    opts = get_filter_options(db_path=db_path)
    full_dates = start_date <= opts["min_date"].isoformat() and end_date >= opts["max_date"].isoformat()

    if full_dates and set(categories) == set(opts["categories"]):
        return query_df("SELECT * FROM v_spend_by_vendor", db_path=db_path)

    c_ph = _placeholders(categories)
    sql = f"""
    WITH filtered AS (
        SELECT *
        FROM invoices
        WHERE needs_review = 0
          AND category IN ({c_ph})
          AND invoice_date >= ? AND invoice_date <= ?
    ),
    totals AS (
        SELECT COALESCE(SUM(amount), 0.0) AS grand_total FROM filtered
    )
    SELECT
        f.vendor,
        COUNT(*) AS invoice_count,
        SUM(f.qty) AS total_qty,
        ROUND(SUM(f.amount), 2) AS total_spend,
        ROUND(AVG(f.unit_price), 2) AS avg_unit_price,
        ROUND(
            CASE WHEN t.grand_total > 0 THEN (SUM(f.amount) / t.grand_total) * 100.0 ELSE 0.0 END,
            2
        ) AS spend_share_pct
    FROM filtered f
    CROSS JOIN totals t
    GROUP BY f.vendor, t.grand_total
    ORDER BY total_spend DESC
    """
    return query_df(sql, params=tuple(categories) + (start_date, end_date), db_path=db_path)


def get_duplicate_summary(
    branches: Sequence[str],
    categories: Sequence[str],
    db_path: Path | str | None = None,
) -> Dict[str, Any]:
    """Compute duplicate rate and return duplicate review table filtered by category/branch."""
    if not branches or not categories:
        return {
            "duplicate_review": pd.DataFrame(),
            "total_records": 0,
            "distinct_titles": 0,
            "duplicate_records": 0,
            "duplicate_groups": 0,
            "duplicate_rate_pct": 0.0,
        }

    b_ph = _placeholders(branches)
    c_ph = _placeholders(categories)

    cat_recs = query_df(
        f"""
        SELECT record_id, master_id, clean_category, duplicate_group_id
        FROM catalogue_records
        WHERE branch IN ({b_ph}) AND clean_category IN ({c_ph})
        """,
        params=tuple(branches) + tuple(categories),
        db_path=db_path,
    )
    total_records = len(cat_recs)
    distinct_titles = int(cat_recs["master_id"].nunique()) if total_records else 0
    duplicate_records = max(0, total_records - distinct_titles)
    duplicate_rate_pct = round((duplicate_records / total_records) * 100.0, 2) if total_records else 0.0

    # Show duplicate review groups where the master title belongs to selected categories and has a record in selected branches
    master_ids = tuple(cat_recs["master_id"].unique().tolist())
    if master_ids:
        m_ph = _placeholders(master_ids)
        dup_df = query_df(
            f"SELECT * FROM duplicate_review WHERE master_id IN ({m_ph}) ORDER BY number_of_records DESC",
            params=master_ids,
            db_path=db_path,
        )
    else:
        dup_df = pd.DataFrame()

    return {
        "duplicate_review": dup_df,
        "total_records": total_records,
        "distinct_titles": distinct_titles,
        "duplicate_records": duplicate_records,
        "duplicate_groups": len(dup_df),
        "duplicate_rate_pct": duplicate_rate_pct,
    }


def get_monthly_loans_trend(
    branches: Sequence[str],
    categories: Sequence[str],
    start_date: str,
    end_date: str,
    db_path: Path | str | None = None,
) -> pd.DataFrame:
    """Return monthly loan counts from SQLite."""
    if not branches or not categories:
        return pd.DataFrame(columns=["month", "loan_count"])
    b_ph = _placeholders(branches)
    c_ph = _placeholders(categories)
    sql = f"""
    SELECT
        SUBSTR(loan_date, 1, 7) AS month,
        COUNT(*) AS loan_count
    FROM loans
    WHERE branch IN ({b_ph})
      AND category IN ({c_ph})
      AND loan_date >= ? AND loan_date <= ?
    GROUP BY SUBSTR(loan_date, 1, 7)
    ORDER BY month
    """
    return query_df(
        sql,
        params=tuple(branches) + tuple(categories) + (start_date, end_date),
        db_path=db_path,
    )


def get_acquisition_candidates(
    branches: Sequence[str],
    categories: Sequence[str],
    start_date: str,
    end_date: str,
    shortage_threshold: float = 12.0,
    budget_scale_pct: float = 100.0,
    db_path: Path | str | None = None,
) -> pd.DataFrame:
    """Score acquisition candidates, estimate cost, greedy-fund by category budget, and build evidence."""
    empty_cols = [
        "candidate_id",
        "isbn13",
        "title",
        "author",
        "category",
        "is_held",
        "total_copies",
        "total_loans",
        "loans_per_copy",
        "open_requests",
        "recent_3m_loans",
        "prev_3m_loans",
        "trend_ratio",
        "candidate_score",
        "suggested_copies",
        "est_unit_price",
        "estimated_cost",
        "category_remaining_budget",
        "decision",
        "evidence",
    ]
    if not branches or not categories:
        return pd.DataFrame(columns=empty_cols)

    opts = get_filter_options(db_path=db_path)
    use_view = _is_default_scope(
        branches,
        categories,
        start_date,
        end_date,
        opts["branches"],
        opts["categories"],
        opts["min_date"].isoformat(),
        opts["max_date"].isoformat(),
    )

    cat_spend = get_spend_by_category(
        categories, start_date, end_date, budget_scale_pct=budget_scale_pct, db_path=db_path
    )
    remaining_by_cat = cat_spend.set_index("category")["remaining_budget"].to_dict()

    if use_view:
        cand_df = query_df("SELECT * FROM v_acquisition_candidates", db_path=db_path)
    else:
        demand_df = get_demand_vs_copies(
            branches, categories, start_date, end_date, shortage_threshold=shortage_threshold, db_path=db_path
        )
        title_prices = query_df(
            """
            SELECT master_id, ROUND(AVG(unit_price), 2) AS title_avg_price
            FROM invoices
            WHERE needs_review = 0 AND master_id IS NOT NULL AND unit_price IS NOT NULL
            GROUP BY master_id
            """,
            db_path=db_path,
        ).set_index("master_id")["title_avg_price"].to_dict()

        cat_prices = query_df(
            """
            SELECT category, ROUND(AVG(unit_price), 2) AS cat_avg_price
            FROM invoices
            WHERE needs_review = 0 AND unit_price IS NOT NULL
            GROUP BY category
            """,
            db_path=db_path,
        ).set_index("category")["cat_avg_price"].to_dict()

        held_sub = demand_df[
            (demand_df["loans_per_copy"] >= max(8.0, shortage_threshold * 0.65))
            | (demand_df["open_requests"] > 0)
        ].copy()

        rows: List[Dict[str, Any]] = []
        for _, r in held_sub.iterrows():
            prev_3m = int(r["prev_3m_loans"])
            rec_3m = int(r["recent_3m_loans"])
            trend_ratio = (rec_3m - prev_3m) / prev_3m if prev_3m > 0 else (1.0 if rec_3m > 0 else 0.0)
            clamped_trend = min(max(trend_ratio, -0.5), 2.0)
            score = round(
                0.50 * float(r["loans_per_copy"])
                + 3.0 * int(r["open_requests"])
                + 15.0 * clamped_trend,
                2,
            )
            unit_p = title_prices.get(r["master_id"], cat_prices.get(r["category"], 500.0))
            rows.append(
                {
                    "candidate_id": r["master_id"],
                    "isbn13": r["isbn13"],
                    "title": r["title"],
                    "author": r["author"],
                    "category": r["category"],
                    "is_held": 1,
                    "total_copies": int(r["total_copies"]),
                    "total_loans": int(r["total_loans"]),
                    "loans_per_copy": float(r["loans_per_copy"]),
                    "open_requests": int(r["open_requests"]),
                    "recent_3m_loans": rec_3m,
                    "prev_3m_loans": prev_3m,
                    "trend_ratio": round(trend_ratio, 4),
                    "est_unit_price": float(unit_p),
                    "candidate_score": score,
                }
            )

        b_ph = _placeholders(branches)
        c_ph = _placeholders(categories)
        unheld_sql = f"""
        SELECT
            'NEW-' || COALESCE(clean_isbn, REPLACE(UPPER(title), ' ', '_')) AS candidate_id,
            MAX(clean_isbn) AS isbn13,
            MAX(title) AS title,
            'Requested New Title' AS author,
            category,
            SUM(CASE WHEN status = 'Open' THEN 1 ELSE 0 END) AS open_requests,
            ROUND(COALESCE(AVG(NULLIF(est_price, 0)), 500.0), 2) AS est_unit_price
        FROM requests
        WHERE is_held_in_catalogue = 0
          AND branch IN ({b_ph})
          AND category IN ({c_ph})
          AND request_date >= ? AND request_date <= ?
        GROUP BY COALESCE(clean_isbn, REPLACE(UPPER(title), ' ', '_')), category
        HAVING SUM(CASE WHEN status = 'Open' THEN 1 ELSE 0 END) > 0
        """
        unheld_df = query_df(
            unheld_sql,
            params=tuple(branches) + tuple(categories) + (start_date, end_date),
            db_path=db_path,
        )
        for _, r in unheld_df.iterrows():
            open_req = int(r["open_requests"])
            rows.append(
                {
                    "candidate_id": r["candidate_id"],
                    "isbn13": r["isbn13"],
                    "title": r["title"],
                    "author": r["author"],
                    "category": r["category"],
                    "is_held": 0,
                    "total_copies": 0,
                    "total_loans": 0,
                    "loans_per_copy": 0.0,
                    "open_requests": open_req,
                    "recent_3m_loans": 0,
                    "prev_3m_loans": 0,
                    "trend_ratio": 0.0,
                    "est_unit_price": float(r["est_unit_price"]),
                    "candidate_score": round(12.0 + 8.0 * open_req, 2),
                }
            )
        cand_df = pd.DataFrame(rows)

    if cand_df.empty:
        return pd.DataFrame(columns=empty_cols)

    cand_df = cand_df.sort_values("candidate_score", ascending=False).reset_index(drop=True)

    # Compute suggested copies, estimated cost, greedy funding per category, and plain-English evidence
    running_budget = {cat: max(0.0, float(rem)) for cat, rem in remaining_by_cat.items()}
    initial_budget = {cat: float(rem) for cat, rem in remaining_by_cat.items()}

    suggested_list: List[int] = []
    est_costs: List[float] = []
    decisions: List[str] = []
    evidences: List[str] = []
    cat_rem_list: List[float] = []

    safe_shortage = max(1.0, float(shortage_threshold))
    for _, row in cand_df.iterrows():
        cat = str(row["category"])
        is_held = int(row["is_held"]) == 1
        loans_per_copy = float(row["loans_per_copy"])
        open_req = int(row["open_requests"])
        unit_price = float(row["est_unit_price"])

        if is_held:
            sugg = max(1, min(4, int(round((loans_per_copy / safe_shortage) * 0.6 + 0.4 * open_req))))
        else:
            sugg = max(1, min(3, open_req))

        est_cost = round(sugg * unit_price, 2)
        avail = running_budget.get(cat, 0.0)
        cat_rem_before = initial_budget.get(cat, 0.0)

        if avail >= est_cost and avail > 0:
            decision = "Fund"
            running_budget[cat] = round(avail - est_cost, 2)
        else:
            decision = "Defer (over budget)"

        trend_pct = int(round(float(row["trend_ratio"]) * 100))
        trend_word = f"up {trend_pct}%" if trend_pct >= 0 else f"down {abs(trend_pct)}%"
        rem_str = format_inr(cat_rem_before)

        copy_word = "copy" if int(row["total_copies"]) == 1 else "copies"
        req_word = "open request" if open_req == 1 else "open requests"

        if is_held:
            evidence = (
                f"{int(row['total_loans'])} loans on {int(row['total_copies'])} {copy_word} "
                f"({loans_per_copy:.1f} per copy), {open_req} {req_word}, "
                f"loans {trend_word} in the last 3 months, category budget remaining {rem_str}"
            )
        else:
            evidence = (
                f"Not in catalogue (0 copies), {open_req} {req_word}, "
                f"est. unit price {format_inr(unit_price)}, category budget remaining {rem_str}"
            )

        suggested_list.append(sugg)
        est_costs.append(est_cost)
        decisions.append(decision)
        evidences.append(evidence)
        cat_rem_list.append(round(cat_rem_before, 2))

    cand_df["suggested_copies"] = suggested_list
    cand_df["estimated_cost"] = est_costs
    cand_df["category_remaining_budget"] = cat_rem_list
    cand_df["decision"] = decisions
    cand_df["evidence"] = evidences

    return cand_df[empty_cols]


def get_candidate_supporting_records(
    candidate_id: str,
    is_held: int,
    isbn13: Optional[str] = None,
    title: Optional[str] = None,
    db_path: Path | str | None = None,
) -> Dict[str, pd.DataFrame]:
    """Fetch traceability records (catalogue, monthly loans, requests, invoices) for a candidate."""
    if is_held == 1:
        cat_recs = query_df(
            """
            SELECT record_id, branch, raw_isbn, clean_isbn, raw_title, clean_category, copies, publication_year
            FROM catalogue_records
            WHERE master_id = ?
            """,
            params=(candidate_id,),
            db_path=db_path,
        )
        loans_monthly = query_df(
            """
            SELECT SUBSTR(loan_date, 1, 7) AS month, COUNT(*) AS loans
            FROM loans
            WHERE master_id = ?
            GROUP BY SUBSTR(loan_date, 1, 7)
            ORDER BY month
            """,
            params=(candidate_id,),
            db_path=db_path,
        )
        reqs = query_df(
            """
            SELECT request_id, branch, request_date, status, est_price, raw_isbn
            FROM requests
            WHERE master_id = ?
            ORDER BY request_date DESC
            """,
            params=(candidate_id,),
            db_path=db_path,
        )
        invs = query_df(
            """
            SELECT invoice_no, vendor, qty, unit_price, amount, invoice_date, needs_review
            FROM invoices
            WHERE master_id = ?
            ORDER BY invoice_date DESC
            """,
            params=(candidate_id,),
            db_path=db_path,
        )
    else:
        cat_recs = pd.DataFrame()
        loans_monthly = pd.DataFrame(columns=["month", "loans"])
        if isbn13:
            reqs = query_df(
                """
                SELECT request_id, branch, request_date, status, est_price, raw_isbn, title
                FROM requests
                WHERE is_held_in_catalogue = 0 AND clean_isbn = ?
                ORDER BY request_date DESC
                """,
                params=(isbn13,),
                db_path=db_path,
            )
            invs = query_df(
                """
                SELECT invoice_no, vendor, qty, unit_price, amount, invoice_date, needs_review
                FROM invoices
                WHERE clean_isbn = ?
                ORDER BY invoice_date DESC
                """,
                params=(isbn13,),
                db_path=db_path,
            )
        else:
            reqs = query_df(
                """
                SELECT request_id, branch, request_date, status, est_price, raw_isbn, title
                FROM requests
                WHERE is_held_in_catalogue = 0 AND title = ?
                ORDER BY request_date DESC
                """,
                params=(title or "",),
                db_path=db_path,
            )
            invs = pd.DataFrame()

    return {
        "catalogue_records": cat_recs,
        "loans_by_month": loans_monthly,
        "requests": reqs,
        "invoices": invs,
    }


def generate_interpretation(
    demand_df: pd.DataFrame,
    cat_spend_df: pd.DataFrame,
    vendor_spend_df: pd.DataFrame,
    dup_summary: Dict[str, Any],
    candidates_df: pd.DataFrame,
) -> Tuple[str, List[str]]:
    """Generate a 4-5 sentence automated findings narrative and actionable recommendations."""
    if demand_df.empty and cat_spend_df.empty:
        return (
            "No records match the current filter selection. Try widening the branch, category, or date range filters.",
            ["Reset sidebar filters to inspect full network activity."],
        )

    total_titles = len(demand_df)
    total_loans = int(demand_df["total_loans"].sum()) if not demand_df.empty else 0
    shortage_cnt = int((demand_df["status_label"] == "Shortage").sum()) if not demand_df.empty else 0
    surplus_cnt = int((demand_df["status_label"] == "Surplus").sum()) if not demand_df.empty else 0

    total_spend = float(cat_spend_df["total_spend"].sum()) if not cat_spend_df.empty else 0.0
    total_alloc = float(cat_spend_df["allocated_amount"].sum()) if not cat_spend_df.empty else 0.0
    util_pct = round((total_spend / total_alloc) * 100.0, 1) if total_alloc > 0 else 0.0
    overspent_cats = (
        cat_spend_df[cat_spend_df["overspend_flag"] == 1]["category"].tolist()
        if not cat_spend_df.empty
        else []
    )

    top_vendor_line = ""
    if not vendor_spend_df.empty:
        tv = vendor_spend_df.iloc[0]
        top_vendor_line = (
            f"Procurement is concentrated with **{tv['vendor']}**, which accounts for "
            f"**{tv['spend_share_pct']:.1f}%** ({format_inr(tv['total_spend'])}) of valid spend."
        )

    dup_groups = dup_summary.get("duplicate_groups", 0)
    dup_rate = dup_summary.get("duplicate_rate_pct", 0.0)

    fund_cnt = int((candidates_df["decision"] == "Fund").sum()) if not candidates_df.empty else 0
    fund_cost = (
        float(candidates_df.loc[candidates_df["decision"] == "Fund", "estimated_cost"].sum())
        if not candidates_df.empty
        else 0.0
    )
    defer_cnt = int((candidates_df["decision"] != "Fund").sum()) if not candidates_df.empty else 0

    overspend_sentence = (
        f"Category budgets are overall **{util_pct:.1f}%** utilised ({format_inr(total_spend)} of {format_inr(total_alloc)}), "
        f"with overspend alerts in **{', '.join(overspent_cats)}**."
        if overspent_cats
        else f"Category budgets are **{util_pct:.1f}%** utilised ({format_inr(total_spend)} of {format_inr(total_alloc)}), with all selected categories within allocation."
    )

    narrative = (
        f"Across **{total_titles}** distinct titles and **{total_loans:,}** recorded loans, "
        f"**{shortage_cnt}** titles show a copy shortage while **{surplus_cnt}** titles are in surplus. "
        f"Catalogue cleaning flagged **{dup_groups}** duplicate groups (a **{dup_rate:.1f}%** duplicate record rate) caused by ISBN-10/hyphenation variants and blank-ISBN entries. "
        f"{overspend_sentence} "
        f"{top_vendor_line} "
        f"Based on demand pressure and category headroom, **{fund_cnt}** acquisition candidates can be funded immediately for **{format_inr(fund_cost)}**, while **{defer_cnt}** are deferred due to category budget limits."
    )

    recommendations: List[str] = []
    if dup_groups > 0:
        recommendations.append(
            f"Merge the {dup_groups} duplicate catalogue groups into canonical ISBN-13 master records to stop split demand tracking."
        )
    if shortage_cnt > 0 and fund_cnt > 0:
        recommendations.append(
            f"Approve the {fund_cnt} 'Fund' acquisition candidates ({format_inr(fund_cost)}) in categories with remaining budget."
        )
    if surplus_cnt > 0:
        recommendations.append(
            f"Rebalance or weed the {surplus_cnt} low-circulation surplus titles across Central, North, and East branches before buying extra copies."
        )
    if overspent_cats:
        recommendations.append(
            f"Freeze discretionary purchases in {', '.join(overspent_cats)} and resolve flagged needs_review invoices before closing fiscal reconciliation."
        )
    else:
        recommendations.append(
            "Audit the flagged needs_review invoices (missing amounts/unit prices or non-positive quantities) with vendors."
        )

    return narrative, recommendations
