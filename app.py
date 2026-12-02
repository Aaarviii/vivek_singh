"""Streamlit dashboard for Public Library Acquisition and Budget Planning."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics import (
    format_inr,
    generate_interpretation,
    get_acquisition_candidates,
    get_candidate_supporting_records,
    get_demand_vs_copies,
    get_duplicate_summary,
    get_filter_options,
    get_monthly_loans_trend,
    get_spend_by_category,
    get_spend_by_vendor,
)
from src.db import DEFAULT_DB_PATH, execute_user_select, query_df

RAW_DIR = Path(__file__).resolve().parent / "data" / "raw"

PALETTE = {
    "teal": "#0F766E",
    "teal_light": "#14B8A6",
    "indigo": "#2563EB",
    "amber": "#D97706",
    "crimson": "#DC2626",
    "emerald": "#059669",
    "plum": "#7C3AED",
    "slate": "#334155",
}

st.set_page_config(
    page_title="Public Library Acquisition & Budget Planning",
    page_icon="📚",
    layout="wide",
)


def inject_custom_styles() -> None:
    """Inject offline-safe typography, color tokens, card surfaces, and pill tabs."""
    st.markdown(
        """
        <style>
        /* Offline-safe modern typography */
        html, body, [class*="css"] {
            font-family: "Avenir Next", "SF Pro Display", "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif;
            color: #0F172A;
        }
        code, pre, textarea {
            font-family: "SF Mono", "Menlo", "Monaco", "Consolas", monospace !important;
        }

        /* Main canvas spacing */
        .block-container {
            padding-top: 3.1rem;
            padding-bottom: 2.5rem;
        }

        /* Sidebar polish */
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #ECF2F7 0%, #F8FAFC 100%);
            border-right: 1px solid #DCE4EE;
        }
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3 {
            color: #0F3D3E;
            font-weight: 700;
            letter-spacing: -0.01em;
        }

        /* Hero Banner */
        .hero-banner {
            background: linear-gradient(135deg, #0B3B3C 0%, #0F766E 52%, #1E40AF 100%);
            border-radius: 16px;
            padding: 1.5rem 1.85rem;
            margin-bottom: 1.25rem;
            color: #FFFFFF;
            box-shadow: 0 10px 26px rgba(15, 61, 62, 0.18);
            border: 1px solid rgba(255, 255, 255, 0.12);
        }
        .hero-kicker {
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            color: #99F6E4;
            margin-bottom: 0.35rem;
        }
        .hero-title {
            font-size: 1.85rem;
            font-weight: 800;
            letter-spacing: -0.025em;
            line-height: 1.2;
            margin: 0 0 0.45rem 0;
            color: #FFFFFF;
        }
        .hero-sub {
            font-size: 0.96rem;
            color: #E2E8F0;
            margin: 0 0 0.85rem 0;
        }
        .hero-pills {
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
        }
        .hero-pill {
            display: inline-block;
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.24);
            color: #F8FAFC;
            font-size: 0.78rem;
            font-weight: 600;
            padding: 0.24rem 0.72rem;
            border-radius: 999px;
        }

        /* Metric KPI Cards */
        div[data-testid="stMetric"] {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 5px solid #0F766E;
            border-radius: 14px;
            padding: 0.95rem 1.15rem;
            box-shadow: 0 3px 12px rgba(15, 23, 42, 0.05);
            transition: transform 0.15s ease, box-shadow 0.15s ease;
        }
        div[data-testid="stMetric"]:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);
        }
        div[data-testid="stMetricLabel"] {
            font-size: 0.78rem !important;
            font-weight: 700 !important;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #475569 !important;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.75rem !important;
            font-weight: 800 !important;
            letter-spacing: -0.02em;
            font-variant-numeric: tabular-nums;
            color: #0F172A !important;
        }
        div[data-testid="stMetricDelta"] {
            font-size: 0.82rem !important;
            font-weight: 600 !important;
            color: #0F766E !important;
        }

        /* Accent variation across horizontal metric columns */
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(2) div[data-testid="stMetric"] {
            border-left-color: #2563EB;
        }
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(3) div[data-testid="stMetric"] {
            border-left-color: #D97706;
        }
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(4) div[data-testid="stMetric"] {
            border-left-color: #7C3AED;
        }

        /* Pill-style Tabs (compatible with Streamlit 1.68+ div[data-testid="stTab"] DOM) */
        div[data-testid="stTabs"] [role="tablist"],
        .stTabs [role="tablist"] {
            border-bottom: none !important;
            padding-bottom: 0.65rem;
            gap: 0.4rem;
            flex-wrap: wrap;
        }
        div[data-testid="stTabs"] [role="tab"],
        div[data-testid="stTab"] {
            border-radius: 10px !important;
            padding: 0.45rem 0.95rem !important;
            font-weight: 600 !important;
            color: #475569 !important;
            background-color: #E8EEF5 !important;
            border: 1px solid #DCE4EE !important;
            transition: all 0.15s ease;
        }
        div[data-testid="stTabs"] [role="tab"]:hover,
        div[data-testid="stTab"]:hover {
            background-color: #DCE6F2 !important;
            color: #0F172A !important;
        }
        div[data-testid="stTabs"] [role="tab"][aria-selected="true"],
        div[data-testid="stTab"][aria-selected="true"] {
            background: linear-gradient(135deg, #0F766E 0%, #0D9488 100%) !important;
            color: #FFFFFF !important;
            border-color: #0F766E !important;
            box-shadow: 0 3px 10px rgba(15, 118, 110, 0.25);
        }
        div[data-testid="stTabs"] [role="tab"][aria-selected="true"] *,
        div[data-testid="stTab"][aria-selected="true"] * {
            color: #FFFFFF !important;
        }
        div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
        div[data-testid="stTabs"] [data-baseweb="tab-border"],
        div[data-testid="stTabs"] [role="tablist"] > div:last-child:not([role="tab"]) {
            display: none !important;
        }

        /* Subheaders */
        h2, h3 {
            color: #0F292E !important;
            font-weight: 750 !important;
            letter-spacing: -0.015em;
        }

        /* Narrative & Recommendation Cards */
        .narrative-card {
            background: linear-gradient(135deg, #F0FDFA 0%, #EFF6FF 100%);
            border: 1px solid #99F6E4;
            border-left: 6px solid #0F766E;
            border-radius: 14px;
            padding: 1.15rem 1.35rem;
            font-size: 0.98rem;
            line-height: 1.6;
            color: #0F172A;
            box-shadow: 0 3px 10px rgba(15, 118, 110, 0.06);
            margin-bottom: 1rem;
        }
        .rec-item {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 4px solid #2563EB;
            border-radius: 10px;
            padding: 0.65rem 0.95rem;
            margin-bottom: 0.5rem;
            font-size: 0.93rem;
            color: #1E293B;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
        }
        .sidebar-badge {
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-left: 4px solid #0F766E;
            border-radius: 10px;
            padding: 0.7rem 0.85rem;
            font-size: 0.82rem;
            color: #334155;
            margin-top: 0.75rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _style_plotly_fig(fig: go.Figure, height: int = 380) -> go.Figure:
    """Apply consistent typography, clean gridlines, and card aesthetics to Plotly charts."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        font=dict(
            family="Avenir Next, SF Pro Display, Segoe UI, sans-serif",
            size=12,
            color="#1E293B",
        ),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        margin=dict(l=24, r=20, t=36, b=24),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            bgcolor="rgba(255,255,255,0.8)",
        ),
    )
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1")
    fig.update_yaxes(gridcolor="#EEF2F6", zerolinecolor="#CBD5E1")
    return fig


def _style_demand_status(val: str) -> str:
    """Return CSS style for demand status cells."""
    if val == "Shortage":
        return "background-color: #FEE2E2; color: #991B1B; font-weight: 700;"
    if val == "Surplus":
        return "background-color: #FEF3C7; color: #92400E; font-weight: 700;"
    return "background-color: #DCFCE7; color: #166534; font-weight: 600;"


def _style_decision(val: str) -> str:
    """Return CSS style for acquisition decision cells."""
    if val == "Fund":
        return "background-color: #CCFBF1; color: #115E59; font-weight: 700;"
    return "background-color: #FEE2E2; color: #991B1B; font-weight: 600;"


def _style_overspend(val: str) -> str:
    """Return CSS style for budget overspend flags."""
    if val == "YES":
        return "background-color: #FEE2E2; color: #991B1B; font-weight: 700;"
    return "background-color: #DCFCE7; color: #166534; font-weight: 600;"


def _db_mtime() -> float:
    """Return database modification timestamp for cache invalidation."""
    return DEFAULT_DB_PATH.stat().st_mtime if DEFAULT_DB_PATH.exists() else 0.0


@st.cache_data(show_spinner=False)
def cached_filter_options(mtime: float) -> Dict:
    """Cached sidebar filter metadata loaded from SQLite."""
    _ = mtime
    return get_filter_options(db_path=DEFAULT_DB_PATH)


@st.cache_data(show_spinner=False)
def cached_demand_vs_copies(
    branches: Tuple[str, ...],
    categories: Tuple[str, ...],
    start_date: str,
    end_date: str,
    shortage_threshold: float,
    surplus_threshold: float,
    mtime: float,
) -> pd.DataFrame:
    """Cached demand vs copies query."""
    _ = mtime
    return get_demand_vs_copies(
        branches=branches,
        categories=categories,
        start_date=start_date,
        end_date=end_date,
        shortage_threshold=shortage_threshold,
        surplus_threshold=surplus_threshold,
        db_path=DEFAULT_DB_PATH,
    )


@st.cache_data(show_spinner=False)
def cached_spend_by_category(
    categories: Tuple[str, ...],
    start_date: str,
    end_date: str,
    budget_scale_pct: float,
    mtime: float,
) -> pd.DataFrame:
    """Cached category spend and budget utilisation query."""
    _ = mtime
    return get_spend_by_category(
        categories=categories,
        start_date=start_date,
        end_date=end_date,
        budget_scale_pct=budget_scale_pct,
        db_path=DEFAULT_DB_PATH,
    )


@st.cache_data(show_spinner=False)
def cached_spend_by_vendor(
    categories: Tuple[str, ...],
    start_date: str,
    end_date: str,
    mtime: float,
) -> pd.DataFrame:
    """Cached vendor spend query."""
    _ = mtime
    return get_spend_by_vendor(
        categories=categories,
        start_date=start_date,
        end_date=end_date,
        db_path=DEFAULT_DB_PATH,
    )


@st.cache_data(show_spinner=False)
def cached_duplicate_summary(
    branches: Tuple[str, ...],
    categories: Tuple[str, ...],
    mtime: float,
) -> Dict:
    """Cached duplicate group summary."""
    _ = mtime
    return get_duplicate_summary(branches=branches, categories=categories, db_path=DEFAULT_DB_PATH)


@st.cache_data(show_spinner=False)
def cached_monthly_loans(
    branches: Tuple[str, ...],
    categories: Tuple[str, ...],
    start_date: str,
    end_date: str,
    mtime: float,
) -> pd.DataFrame:
    """Cached monthly loans trend query."""
    _ = mtime
    return get_monthly_loans_trend(
        branches=branches,
        categories=categories,
        start_date=start_date,
        end_date=end_date,
        db_path=DEFAULT_DB_PATH,
    )


@st.cache_data(show_spinner=False)
def cached_acquisition_candidates(
    branches: Tuple[str, ...],
    categories: Tuple[str, ...],
    start_date: str,
    end_date: str,
    shortage_threshold: float,
    budget_scale_pct: float,
    mtime: float,
) -> pd.DataFrame:
    """Cached acquisition candidate scoring and greedy budget allocation."""
    _ = mtime
    return get_acquisition_candidates(
        branches=branches,
        categories=categories,
        start_date=start_date,
        end_date=end_date,
        shortage_threshold=shortage_threshold,
        budget_scale_pct=budget_scale_pct,
        db_path=DEFAULT_DB_PATH,
    )


@st.cache_data(show_spinner=False)
def cached_sql_query(sql: str, params: Tuple, mtime: float) -> pd.DataFrame:
    """Cached read-only SQL helper for table views."""
    _ = mtime
    return query_df(sql, params=params, db_path=DEFAULT_DB_PATH)


def render_overview_tab(
    demand_df: pd.DataFrame,
    cat_spend_df: pd.DataFrame,
    vendor_spend_df: pd.DataFrame,
    dup_summary: Dict,
    monthly_df: pd.DataFrame,
    candidates_df: pd.DataFrame,
) -> None:
    """Render Tab 1: Executive KPIs, core charts, and automated findings narrative."""
    distinct_titles = len(demand_df)
    total_loans = int(demand_df["total_loans"].sum()) if not demand_df.empty else 0
    dup_groups = dup_summary["duplicate_groups"]
    dup_rate = dup_summary["duplicate_rate_pct"]
    total_spend = float(cat_spend_df["total_spend"].sum()) if not cat_spend_df.empty else 0.0
    total_alloc = float(cat_spend_df["allocated_amount"].sum()) if not cat_spend_df.empty else 0.0
    budget_util = (total_spend / total_alloc) * 100.0 if total_alloc > 0 else 0.0
    shortage_count = int((demand_df["status_label"] == "Shortage").sum()) if not demand_df.empty else 0

    r1c1, r1c2, r1c3 = st.columns(3)
    r1c1.metric("Distinct Titles", f"{distinct_titles:,}")
    r1c2.metric("Total Loans", f"{total_loans:,}")
    r1c3.metric("Duplicate Groups", f"{dup_groups:,}", delta=f"{dup_rate:.1f}% dup rate", delta_color="off")

    r2c1, r2c2, r2c3 = st.columns(3)
    r2c1.metric("Total Spend", format_inr(total_spend))
    r2c2.metric("Budget Utilisation", f"{budget_util:.1f}%", delta=f"of {format_inr(total_alloc)}", delta_color="off")
    r2c3.metric("Shortage Titles", f"{shortage_count:,}")

    st.divider()

    col_left, col_right = st.columns([3, 2])
    with col_left:
        st.subheader("Budget vs Spend by Category (INR)")
        if cat_spend_df.empty:
            st.info("No category budget records match the selected filters.")
        else:
            melted = cat_spend_df.melt(
                id_vars=["category"],
                value_vars=["allocated_amount", "total_spend"],
                var_name="Metric",
                value_name="Amount (Rs)",
            )
            melted["Metric"] = melted["Metric"].map(
                {"allocated_amount": "Allocated Budget", "total_spend": "Actual Spend"}
            )
            fig_cat = px.bar(
                melted,
                x="category",
                y="Amount (Rs)",
                color="Metric",
                barmode="group",
                color_discrete_map={
                    "Allocated Budget": PALETTE["indigo"],
                    "Actual Spend": PALETTE["teal"],
                },
            )
            fig_cat.update_layout(xaxis_title="", yaxis_title="Amount (Rs)", legend_title="")
            st.plotly_chart(_style_plotly_fig(fig_cat), width="stretch")

    with col_right:
        st.subheader("Spend Share by Vendor")
        if vendor_spend_df.empty:
            st.info("No vendor spend records match the selected filters.")
        else:
            fig_vendor = px.pie(
                vendor_spend_df,
                names="vendor",
                values="total_spend",
                hole=0.50,
                color_discrete_sequence=[
                    PALETTE["teal"],
                    PALETTE["indigo"],
                    PALETTE["amber"],
                    PALETTE["plum"],
                ],
            )
            fig_vendor.update_traces(textposition="inside", textinfo="percent+label")
            fig_vendor = _style_plotly_fig(fig_vendor)
            fig_vendor.update_layout(showlegend=False)
            st.plotly_chart(fig_vendor, width="stretch")

    st.subheader("Monthly Borrowing Trend")
    if monthly_df.empty:
        st.info("No loan transactions found in the selected branch/category/date scope.")
    else:
        fig_trend = px.area(
            monthly_df,
            x="month",
            y="loan_count",
            markers=True,
            labels={"month": "Month", "loan_count": "Loans"},
        )
        fig_trend.update_traces(
            line_color=PALETTE["teal"],
            line_width=3,
            fillcolor="rgba(15, 118, 110, 0.14)",
            marker=dict(size=7, color=PALETTE["indigo"]),
        )
        st.plotly_chart(_style_plotly_fig(fig_trend, height=340), width="stretch")

    st.divider()
    st.subheader("Automated Findings & Interpretation")
    narrative, recommendations = generate_interpretation(
        demand_df=demand_df,
        cat_spend_df=cat_spend_df,
        vendor_spend_df=vendor_spend_df,
        dup_summary=dup_summary,
        candidates_df=candidates_df,
    )
    parts = narrative.split("**")
    formatted_parts = [
        f"<strong>{part}</strong>" if idx % 2 == 1 else part
        for idx, part in enumerate(parts)
    ]
    narrative_html = "".join(formatted_parts)

    st.markdown(f'<div class="narrative-card">{narrative_html}</div>', unsafe_allow_html=True)
    st.markdown("**Recommended Actions**")
    for rec in recommendations:
        st.markdown(f'<div class="rec-item">→ {rec}</div>', unsafe_allow_html=True)


def render_duplicates_tab(dup_summary: Dict, mtime: float) -> None:
    """Render Tab 2: Catalogue duplicate groups, side-by-side records, and CSV export."""
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Raw Catalogue Records", f"{dup_summary['total_records']:,}")
    c2.metric("Distinct Master Titles", f"{dup_summary['distinct_titles']:,}")
    c3.metric("Duplicate Groups", f"{dup_summary['duplicate_groups']:,}")
    c4.metric("Duplicate Rate", f"{dup_summary['duplicate_rate_pct']:.1f}%")

    dup_df = dup_summary["duplicate_review"]
    if dup_df.empty:
        st.info("No duplicate groups match the current branch/category filters.")
        return

    st.subheader("Duplicate Groups for Review")
    display_cols = [
        "group_id",
        "title",
        "author",
        "number_of_records",
        "raw_isbns",
        "reason_for_match",
        "combined_copies",
        "categories_seen",
    ]
    st.dataframe(dup_df[display_cols], width="stretch", hide_index=True)

    st.download_button(
        label="Download Duplicate Review CSV",
        data=dup_df.to_csv(index=False).encode("utf-8"),
        file_name="duplicate_review.csv",
        mime="text/csv",
    )

    st.divider()
    st.subheader("Inspect Raw Records vs Proposed Merged Record")
    group_options = [
        f"{r['group_id']} | {r['title']} ({r['number_of_records']} records)"
        for _, r in dup_df.iterrows()
    ]
    selected_label = st.selectbox("Select a duplicate group to inspect", group_options)
    selected_gid = selected_label.split(" | ")[0]
    selected_master_id = dup_df.loc[dup_df["group_id"] == selected_gid, "master_id"].iloc[0]

    raw_records = cached_sql_query(
        """
        SELECT record_id, branch, raw_isbn, clean_isbn, raw_title, author, raw_category, clean_category, copies, publication_year
        FROM catalogue_records
        WHERE duplicate_group_id = ?
        ORDER BY record_id
        """,
        (selected_gid,),
        mtime,
    )
    merged_record = cached_sql_query(
        """
        SELECT master_id, isbn13, title, author, category, total_copies, publication_year, record_count, branches
        FROM master_catalogue
        WHERE master_id = ?
        """,
        (selected_master_id,),
        mtime,
    )

    col_raw, col_merged = st.columns([3, 2])
    with col_raw:
        st.markdown("**Raw Catalogue Records in Group**")
        st.dataframe(raw_records, width="stretch", hide_index=True)
    with col_merged:
        st.markdown("**Proposed Merged Master Record**")
        st.dataframe(merged_record, width="stretch", hide_index=True)


def render_demand_tab(demand_df: pd.DataFrame, shortage_threshold: float, surplus_threshold: float) -> None:
    """Render Tab 3: Demand vs copies scatter plot, ranked table, and surplus transfer list."""
    if demand_df.empty:
        st.info("No titles match the current branch, category, or date filters.")
        return

    counts = demand_df["status_label"].value_counts().to_dict()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Shortage Titles", f"{counts.get('Shortage', 0):,}", help=f"Loans/copy >= {shortage_threshold}")
    m2.metric("Balanced Titles", f"{counts.get('Balanced', 0):,}")
    m3.metric("Surplus Titles", f"{counts.get('Surplus', 0):,}", help=f"Loans/copy <= {surplus_threshold}")
    m4.metric("Avg Loans / Copy", f"{demand_df['loans_per_copy'].mean():.2f}")

    st.subheader("Copies Available vs Borrowing Demand")
    fig_scatter = px.scatter(
        demand_df,
        x="total_copies",
        y="total_loans",
        color="status_label",
        size="demand_pressure",
        hover_name="title",
        hover_data={
            "category": True,
            "branches": True,
            "loans_per_copy": ":.2f",
            "open_requests": True,
            "demand_pressure": ":.2f",
        },
        color_discrete_map={
            "Shortage": PALETTE["crimson"],
            "Balanced": PALETTE["indigo"],
            "Surplus": PALETTE["amber"],
        },
        labels={"total_copies": "Available Copies", "total_loans": "Total Loans", "status_label": "Status"},
    )
    st.plotly_chart(_style_plotly_fig(fig_scatter, height=420), width="stretch")

    st.subheader("Ranked Titles by Demand Pressure")
    ranked_cols = [
        "title",
        "author",
        "category",
        "branches",
        "total_copies",
        "total_loans",
        "loans_per_copy",
        "open_requests",
        "demand_pressure",
        "status_label",
    ]
    styled_demand = demand_df[ranked_cols].style.map(_style_demand_status, subset=["status_label"])
    st.dataframe(styled_demand, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Surplus Titles (Transfer or Weeding Candidates)")
    surplus_df = demand_df[demand_df["status_label"] == "Surplus"].sort_values("loans_per_copy")
    if surplus_df.empty:
        st.info("No titles fall below the current surplus threshold.")
    else:
        st.dataframe(
            surplus_df[["title", "category", "branches", "total_copies", "total_loans", "loans_per_copy"]],
            width="stretch",
            hide_index=True,
        )


def render_spending_tab(
    cat_spend_df: pd.DataFrame,
    vendor_spend_df: pd.DataFrame,
    categories: Tuple[str, ...],
    start_date: str,
    end_date: str,
    mtime: float,
) -> None:
    """Render Tab 4: Category & vendor spending, invoice drill-down, and needs_review panel."""
    st.caption(
        "Note: Invoices are recorded centrally across the library network; Category and Date Range filters apply to spending."
    )

    if cat_spend_df.empty:
        st.info("No category spending data matches the selected filters.")
        return

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Category Budget Utilisation")
        cat_disp = cat_spend_df.copy()
        cat_disp["Allocated"] = cat_disp["allocated_amount"].apply(format_inr)
        cat_disp["Spend"] = cat_disp["total_spend"].apply(format_inr)
        cat_disp["Remaining"] = cat_disp["remaining_budget"].apply(format_inr)
        cat_disp["Utilisation %"] = cat_disp["budget_utilisation_pct"].map(lambda x: f"{x:.1f}%")
        cat_disp["Overspent"] = cat_disp["overspend_flag"].map(lambda x: "YES" if x == 1 else "No")
        styled_cat = cat_disp[
            ["category", "Allocated", "Spend", "Remaining", "Utilisation %", "Overspent"]
        ].style.map(_style_overspend, subset=["Overspent"])
        st.dataframe(styled_cat, width="stretch", hide_index=True)

    with col2:
        st.subheader("Vendor Spend & Average Unit Price")
        if vendor_spend_df.empty:
            st.info("No vendor spend rows match the selected filters.")
        else:
            vend_disp = vendor_spend_df.copy()
            vend_disp["Total Spend"] = vend_disp["total_spend"].apply(format_inr)
            vend_disp["Avg Unit Price"] = vend_disp["avg_unit_price"].apply(format_inr)
            vend_disp["Share %"] = vend_disp["spend_share_pct"].map(lambda x: f"{x:.1f}%")
            st.dataframe(
                vend_disp[["vendor", "invoice_count", "total_qty", "Total Spend", "Share %", "Avg Unit Price"]],
                width="stretch",
                hide_index=True,
            )

    if not vendor_spend_df.empty:
        fig_vbar = px.bar(
            vendor_spend_df,
            x="vendor",
            y="total_spend",
            color="avg_unit_price",
            text="spend_share_pct",
            labels={"vendor": "Vendor", "total_spend": "Total Spend (Rs)", "avg_unit_price": "Avg Unit Price (Rs)"},
            color_continuous_scale="Tealgrn",
        )
        fig_vbar.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        st.plotly_chart(_style_plotly_fig(fig_vbar, height=360), width="stretch")

    st.divider()
    st.subheader("Invoice Drill-Down (Valid Invoices)")
    c_ph = ", ".join(["?"] * len(categories))
    valid_invoices = cached_sql_query(
        f"""
        SELECT invoice_no, invoice_date, vendor, category, clean_isbn, title, qty, unit_price, amount
        FROM invoices
        WHERE needs_review = 0
          AND category IN ({c_ph})
          AND invoice_date >= ? AND invoice_date <= ?
        ORDER BY invoice_date DESC
        """,
        tuple(categories) + (start_date, end_date),
        mtime,
    )
    if valid_invoices.empty:
        st.info("No valid invoices match the selected filters.")
    else:
        vendors_avail = ["All"] + sorted(valid_invoices["vendor"].unique().tolist())
        sel_vendor = st.selectbox("Filter invoices by vendor", vendors_avail)
        shown_inv = valid_invoices if sel_vendor == "All" else valid_invoices[valid_invoices["vendor"] == sel_vendor]
        inv_disp = shown_inv.copy()
        inv_disp["unit_price"] = inv_disp["unit_price"].apply(format_inr)
        inv_disp["amount"] = inv_disp["amount"].apply(format_inr)
        st.dataframe(inv_disp, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Unrecoverable Invoices (`needs_review` – Excluded from Spend Totals)")
    review_invoices = cached_sql_query(
        """
        SELECT invoice_no, invoice_date, vendor, category, raw_isbn, title, qty, unit_price, amount, review_reason
        FROM invoices
        WHERE needs_review = 1
        ORDER BY invoice_date DESC
        """,
        (),
        mtime,
    )
    if review_invoices.empty:
        st.success("Zero invoices currently flagged for review.")
    else:
        st.warning(
            f"{len(review_invoices)} invoice records could not be repaired automatically and are excluded from spend totals."
        )
        st.dataframe(review_invoices, width="stretch", hide_index=True)


def render_candidates_tab(candidates_df: pd.DataFrame) -> None:
    """Render Tab 5: Ranked acquisition candidates, evidence drill-down, and CSV export."""
    if candidates_df.empty:
        st.info("No acquisition candidates match the current filter selection.")
        return

    funded = candidates_df[candidates_df["decision"] == "Fund"]
    deferred = candidates_df[candidates_df["decision"] != "Fund"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Candidates", f"{len(candidates_df):,}")
    c2.metric("Fund (Within Budget)", f"{len(funded):,}")
    c3.metric("Defer (Over Budget)", f"{len(deferred):,}")
    c4.metric("Planned Spend", format_inr(funded["estimated_cost"].sum()))

    st.subheader("Ranked Acquisition Candidates & Evidence")
    disp = candidates_df.copy()
    disp["Est. Unit Price"] = disp["est_unit_price"].apply(format_inr)
    disp["Estimated Cost"] = disp["estimated_cost"].apply(format_inr)
    disp["Type"] = disp["is_held"].map(lambda x: "Add Copies" if x == 1 else "New Title")
    show_cols = [
        "candidate_id",
        "title",
        "category",
        "Type",
        "candidate_score",
        "suggested_copies",
        "Est. Unit Price",
        "Estimated Cost",
        "decision",
        "evidence",
    ]
    styled_cands = disp[show_cols].style.map(_style_decision, subset=["decision"])
    st.dataframe(styled_cands, width="stretch", hide_index=True)

    st.download_button(
        label="Download Acquisition Candidates CSV",
        data=candidates_df.to_csv(index=False).encode("utf-8"),
        file_name="acquisition_candidates.csv",
        mime="text/csv",
    )

    st.divider()
    st.subheader("Inspect Supporting Evidence Records")
    cand_options = [
        f"{r['candidate_id']} | {r['title']} ({r['decision']}, score {r['candidate_score']:.1f})"
        for _, r in candidates_df.iterrows()
    ]
    picked = st.selectbox("Select a candidate to trace supporting records", cand_options)
    picked_id = picked.split(" | ")[0]
    cand_row = candidates_df[candidates_df["candidate_id"] == picked_id].iloc[0]
    support = get_candidate_supporting_records(
        candidate_id=str(cand_row["candidate_id"]),
        is_held=int(cand_row["is_held"]),
        isbn13=None if pd.isna(cand_row["isbn13"]) else str(cand_row["isbn13"]),
        title=str(cand_row["title"]),
        db_path=DEFAULT_DB_PATH,
    )

    st.markdown(f'<div class="narrative-card"><strong>Evidence Summary:</strong> {cand_row["evidence"]}</div>', unsafe_allow_html=True)
    left, right = st.columns(2)
    with left:
        st.markdown("**Catalogue Records**")
        if support["catalogue_records"].empty:
            st.info("Not currently held in the catalogue (new title request).")
        else:
            st.dataframe(support["catalogue_records"], width="stretch", hide_index=True)

        st.markdown("**Purchase Requests**")
        if support["requests"].empty:
            st.info("No purchase requests logged for this title.")
        else:
            st.dataframe(support["requests"], width="stretch", hide_index=True)

    with right:
        st.markdown("**Loans by Month**")
        if support["loans_by_month"].empty:
            st.info("No historical loan records (new title or zero circulation).")
        else:
            fig_c_loans = px.bar(
                support["loans_by_month"],
                x="month",
                y="loans",
                labels={"month": "Month", "loans": "Loans"},
                color_discrete_sequence=[PALETTE["teal"]],
            )
            st.plotly_chart(_style_plotly_fig(fig_c_loans, height=300), width="stretch")

        st.markdown("**Historical Invoices**")
        if support["invoices"].empty:
            st.info("No direct historical invoices for this title (category average or request estimate used).")
        else:
            st.dataframe(support["invoices"], width="stretch", hide_index=True)


def render_data_quality_tab(mtime: float) -> None:
    """Render Tab 6: Data quality log, before/after counts, and raw vs cleaned samples."""
    dq_log = cached_sql_query(
        "SELECT issue_type, dataset, total_checked, count_fixed, count_unresolved, details FROM data_quality_log",
        (),
        mtime,
    )
    st.subheader("Data Quality Audit Log")
    st.dataframe(dq_log, width="stretch", hide_index=True)

    if not dq_log.empty:
        melted = dq_log.melt(
            id_vars=["issue_type"],
            value_vars=["count_fixed", "count_unresolved"],
            var_name="Outcome",
            value_name="Records",
        )
        melted["Outcome"] = melted["Outcome"].map({"count_fixed": "Fixed", "count_unresolved": "Unresolved / Flagged"})
        fig_dq = px.bar(
            melted,
            y="issue_type",
            x="Records",
            color="Outcome",
            orientation="h",
            barmode="stack",
            color_discrete_map={"Fixed": PALETTE["emerald"], "Unresolved / Flagged": PALETTE["amber"]},
        )
        fig_dq.update_layout(yaxis_title="", xaxis_title="Record Count")
        st.plotly_chart(_style_plotly_fig(fig_dq, height=400), width="stretch")

    st.divider()
    st.subheader("Before vs After Record Counts")
    before_after_rows = []
    comparisons = [
        ("Catalogue -> Master Titles", RAW_DIR / "catalogue.csv", "master_catalogue"),
        ("Catalogue Raw Records", RAW_DIR / "catalogue.csv", "catalogue_records"),
        ("Loans", RAW_DIR / "loans.csv", "loans"),
        ("Purchase Requests", RAW_DIR / "purchase_requests.csv", "requests"),
        ("Invoices (deduplicated)", RAW_DIR / "invoices.csv", "invoices"),
    ]
    for label, raw_file, table_name in comparisons:
        raw_cnt = len(pd.read_csv(raw_file)) if raw_file.exists() else 0
        clean_cnt = int(cached_sql_query(f"SELECT COUNT(*) AS n FROM {table_name}", (), mtime)["n"].iloc[0])
        before_after_rows.append({"Dataset": label, "Raw Rows": raw_cnt, "Cleaned / DB Rows": clean_cnt})
    st.dataframe(pd.DataFrame(before_after_rows), width="stretch", hide_index=True)

    st.divider()
    st.subheader("Sample: Raw vs Cleaned Records")
    c_left, c_right = st.columns(2)
    with c_left:
        st.markdown("**Catalogue Sample (Raw vs Cleaned Fields)**")
        cat_sample = cached_sql_query(
            """
            SELECT record_id, master_id, raw_isbn, clean_isbn, raw_title, clean_title, raw_category, clean_category
            FROM catalogue_records
            WHERE is_duplicate_record = 1
            LIMIT 8
            """,
            (),
            mtime,
        )
        st.dataframe(cat_sample, width="stretch", hide_index=True)
    with c_right:
        st.markdown("**Invoices Sample (Vendor, Category & Amount Repair)**")
        inv_sample = cached_sql_query(
            """
            SELECT invoice_no, raw_vendor, vendor, raw_category, category, qty, unit_price, amount, needs_review, review_reason
            FROM invoices
            WHERE raw_vendor != vendor OR raw_category = '' OR needs_review = 1
            LIMIT 8
            """,
            (),
            mtime,
        )
        st.dataframe(inv_sample, width="stretch", hide_index=True)


def render_sql_explorer_tab() -> None:
    """Render Tab 7: Read-only SQLite SQL explorer with example queries."""
    st.subheader("SQLite Read-Only SQL Explorer")
    st.caption(
        "Run read-only SELECT queries directly against `db/library.db`. Write operations (INSERT, UPDATE, DELETE, DROP, ALTER) are blocked."
    )

    examples = {
        "Top 10 Shortage Titles (v_demand_vs_copies)": (
            "SELECT title, category, total_copies, total_loans, loans_per_copy, open_requests, demand_pressure\n"
            "FROM v_demand_vs_copies\n"
            "ORDER BY loans_per_copy DESC\n"
            "LIMIT 10;"
        ),
        "Category Budget Overspend (v_spend_by_category)": (
            "SELECT category, allocated_amount, total_spend, remaining_budget, budget_utilisation_pct, overspend_flag\n"
            "FROM v_spend_by_category\n"
            "ORDER BY budget_utilisation_pct DESC;"
        ),
        "Vendor Spend Share (v_spend_by_vendor)": (
            "SELECT vendor, invoice_count, total_qty, total_spend, avg_unit_price, spend_share_pct\n"
            "FROM v_spend_by_vendor;"
        ),
        "Unrecoverable Invoices (needs_review = 1)": (
            "SELECT invoice_no, vendor, category, qty, unit_price, amount, review_reason\n"
            "FROM invoices\n"
            "WHERE needs_review = 1;"
        ),
        "Top Acquisition Candidates (v_acquisition_candidates)": (
            "SELECT candidate_id, title, category, is_held, loans_per_copy, open_requests, candidate_score, est_unit_price\n"
            "FROM v_acquisition_candidates\n"
            "ORDER BY candidate_score DESC\n"
            "LIMIT 15;"
        ),
    }

    selected_example = st.selectbox("Load an example query", list(examples.keys()))
    if "sql_input" not in st.session_state:
        st.session_state["sql_input"] = examples[selected_example]

    if st.button("Load Selected Example"):
        st.session_state["sql_input"] = examples[selected_example]

    sql_text = st.text_area("SQL Query", key="sql_input", height=150)

    if st.button("Run Query", type="primary"):
        try:
            res_df = execute_user_select(sql_text, db_path=DEFAULT_DB_PATH)
            st.success(f"Query returned {len(res_df)} row(s).")
            st.dataframe(res_df, width="stretch", hide_index=True)
        except Exception as exc:
            st.error(f"Query rejected or failed: {exc}")


def main() -> None:
    """Entry point for the Streamlit dashboard."""
    inject_custom_styles()

    st.markdown(
        """
        <div class="hero-banner">
            <div class="hero-kicker">Public Library Network · Collection Intelligence</div>
            <h1 class="hero-title">Acquisition &amp; Budget Planning Analytics</h1>
            <p class="hero-sub">
                Deduplicated cataloguing, branch circulation demand, vendor spend reconciliation &amp; evidence-based acquisition scoring.
            </p>
            <div class="hero-pills">
                <span class="hero-pill">Branches: Central · North · East</span>
                <span class="hero-pill">Engine: SQLite + Pandas</span>
                <span class="hero-pill">Currency: INR (Rs)</span>
                <span class="hero-pill">Mode: 100% Offline</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not DEFAULT_DB_PATH.exists():
        st.error(
            f"SQLite database not found at `{DEFAULT_DB_PATH}`. Run `bash run_all.sh` (or `python -m src.generate_data && python -m src.clean && python -m src.db`) first."
        )
        return

    mtime = _db_mtime()
    opts = cached_filter_options(mtime)

    with st.sidebar:
        st.header("Filters & Controls")
        sel_branches = st.multiselect(
            "Branches",
            options=opts["branches"],
            default=opts["branches"],
        )
        sel_categories = st.multiselect(
            "Categories",
            options=opts["categories"],
            default=opts["categories"],
        )
        date_val = st.date_input(
            "Date Range",
            value=(opts["min_date"], opts["max_date"]),
            min_value=opts["min_date"],
            max_value=opts["max_date"],
        )
        if isinstance(date_val, (tuple, list)) and len(date_val) == 2:
            start_dt, end_dt = date_val[0], date_val[1]
        elif isinstance(date_val, (tuple, list)) and len(date_val) == 1:
            start_dt = end_dt = date_val[0]
        else:
            start_dt = end_dt = date_val

        if start_dt > end_dt:
            start_dt, end_dt = end_dt, start_dt

        st.divider()
        st.subheader("Demand & Budget Sliders")
        shortage_threshold = st.slider(
            "Shortage threshold (loans/copy >=)",
            min_value=4.0,
            max_value=35.0,
            value=12.0,
            step=0.5,
        )
        surplus_max = max(0.5, shortage_threshold - 0.5)
        surplus_default = min(4.0, surplus_max)
        surplus_threshold = st.slider(
            "Surplus threshold (loans/copy <=)",
            min_value=0.0,
            max_value=float(surplus_max),
            value=float(surplus_default),
            step=0.5,
        )
        budget_scale_pct = st.slider(
            "Category budget adjustment (%)",
            min_value=50,
            max_value=150,
            value=100,
            step=5,
            help="Scale annual category budgets to simulate tighter or expanded funding.",
        )

        st.markdown(
            f"""
            <div class="sidebar-badge">
                <strong>Active Scope</strong><br/>
                Branches: {len(sel_branches)}/{len(opts["branches"])}<br/>
                Categories: {len(sel_categories)}/{len(opts["categories"])}<br/>
                Budget Scale: {budget_scale_pct}%
            </div>
            """,
            unsafe_allow_html=True,
        )

    branches_tuple = tuple(sorted(sel_branches))
    categories_tuple = tuple(sorted(sel_categories))
    start_str = start_dt.isoformat()
    end_str = end_dt.isoformat()

    if not branches_tuple or not categories_tuple:
        st.warning("Select at least one Branch and one Category in the sidebar to view analytics.")
        return

    demand_df = cached_demand_vs_copies(
        branches_tuple, categories_tuple, start_str, end_str, shortage_threshold, surplus_threshold, mtime
    )
    cat_spend_df = cached_spend_by_category(categories_tuple, start_str, end_str, float(budget_scale_pct), mtime)
    vendor_spend_df = cached_spend_by_vendor(categories_tuple, start_str, end_str, mtime)
    dup_summary = cached_duplicate_summary(branches_tuple, categories_tuple, mtime)
    monthly_df = cached_monthly_loans(branches_tuple, categories_tuple, start_str, end_str, mtime)
    candidates_df = cached_acquisition_candidates(
        branches_tuple, categories_tuple, start_str, end_str, shortage_threshold, float(budget_scale_pct), mtime
    )

    tabs = st.tabs(
        [
            "Overview",
            "Duplicates",
            "Demand vs Copies",
            "Spending",
            "Acquisition Candidates",
            "Data Quality",
            "SQL Explorer",
        ]
    )

    with tabs[0]:
        render_overview_tab(demand_df, cat_spend_df, vendor_spend_df, dup_summary, monthly_df, candidates_df)
    with tabs[1]:
        render_duplicates_tab(dup_summary, mtime)
    with tabs[2]:
        render_demand_tab(demand_df, shortage_threshold, surplus_threshold)
    with tabs[3]:
        render_spending_tab(cat_spend_df, vendor_spend_df, categories_tuple, start_str, end_str, mtime)
    with tabs[4]:
        render_candidates_tab(candidates_df)
    with tabs[5]:
        render_data_quality_tab(mtime)
    with tabs[6]:
        render_sql_explorer_tab()


if __name__ == "__main__":
    main()
