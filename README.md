# Public Library Acquisition & Budget Planning – Collection Use and Spending Analytics Tool

An offline, end-to-end Python analytics application and interactive Streamlit dashboard built for a 3-branch public library network (`Central`, `North`, `East`) using **pandas**, **SQLite (`sqlite3`)**, **Plotly Express**, and **Streamlit** (currency in **INR / Rs**).

---

## 1. Problem Summary

Public library networks struggle to make data-driven book acquisition decisions when operational datasets contain dirty and fragmented records:
- **Duplicate catalogue records**: The same title appears under ISBN-10, hyphenated ISBN-13, plain ISBN-13, case variants (`"THE SILENT PATIENT"` vs `"The Silent Patient"`), or blank ISBNs.
- **Inconsistent categories & vendor names**: Variants such as `"Sci-Fi"`, `"SciFi"`, `"Kids"`, `"Childrens"` and `"INGRAM BOOKS Ltd."` vs `"ingram books "` break spend rollups.
- **Incomplete invoices**: Missing total amounts (`amount`), missing unit prices, missing categories, duplicate invoice numbers, and non-positive quantities distort budget tracking.

This tool cleans, deduplicates, repairs, and loads all datasets into SQLite, computes collection demand vs. copy supply, tracks category/vendor spend against budgets, and produces an evidence-backed, budget-constrained acquisition plan.

---

## 2. Architecture Diagram

```text
+-------------------+     +------------------+     +--------------------+     +---------------------+
|  src/generate_data| --> |   src/clean.py   | --> |     src/db.py      | --> |   src/analytics.py  |
|  (data/raw/*.csv) |     | (data/processed) |     | (db/library.db)    |     |   & app.py (UI)     |
+-------------------+     +------------------+     +--------------------+     +---------------------+
        |                         |                          |                          |
  5 raw CSVs:               Cleaning & Repair:         8 Tables + 4 SQL Views:    7 Interactive Tabs:
  - catalogue.csv           - ISBN-10 -> ISBN-13       - v_demand_vs_copies       1. Overview & Narrative
  - loans.csv               - Category/Vendor map      - v_spend_by_category      2. Duplicates Review
  - purchase_requests.csv   - Title+Author fallback    - v_spend_by_vendor        3. Demand vs Copies
  - invoices.csv            - Invoice recovery         - v_acquisition_candidates 4. Spending & Review
  - budgets.csv             - data_quality_log         - Read-only SQL Explorer   5. Acquisition Plan
                                                                                  6. Data Quality
                                                                                  7. SQL Explorer
```

---

## 3. Data Dictionary

### Raw Datasets (`data/raw/`)
- **`catalogue.csv`**: `record_id, isbn, title, author, category, branch, copies, publication_year` (~182 records across 120 distinct titles).
- **`loans.csv`**: `loan_id, record_id, branch, loan_date` (~4,541 borrowing events from `2025-01-01` to `2026-06-30`).
- **`purchase_requests.csv`**: `request_id, isbn, title, category, branch, request_date, status, est_price` (80 patron/staff requests, including unheld new titles).
- **`invoices.csv`**: `invoice_no, vendor, isbn, title, qty, unit_price, amount, category, invoice_date` (124 raw invoice rows with injected anomalies).
- **`budgets.csv`**: `category, fiscal_year, allocated_amount` (8 canonical categories for FY `2025-26` in INR).

### SQLite Tables & Views (`db/library.db`)
- **Tables**: `master_catalogue`, `catalogue_records`, `loans`, `requests`, `invoices`, `budgets`, `duplicate_review`, `data_quality_log`.
- **Views**:
  - `v_demand_vs_copies`: Aggregated loans, recent 3-month vs prior 3-month loans, open requests, `loans_per_copy`, and `demand_pressure`.
  - `v_spend_by_category`: Valid spend (`needs_review = 0`) vs budget allocation, utilisation %, remaining budget, and overspend flag.
  - `v_spend_by_vendor`: Vendor spend totals, share of spend %, and average unit price.
  - `v_acquisition_candidates`: Combined pool of high-demand/requested held titles and unheld requested titles with candidate scores and estimated unit prices.

---

## 4. Cleaning Rules (`src/clean.py`)

1. **`normalise_isbn()`**: Strips hyphens and spaces, validates ISBN-10 (mod-11, supporting `X`) and ISBN-13 (mod-10 weighted check digit), converts valid ISBN-10 to `978`-prefixed ISBN-13, and returns `None` for invalid/missing values.
2. **`standardise_category()`**: Maps variants (`Sci-Fi`, `SciFi`, `Science-Fiction`, `Kids`, `Childrens`, `tech`, etc.) to 8 canonical categories (`Fiction`, `Science Fiction`, `Children`, `History`, `Science & Technology`, `Biography`, `Self-Help`, `Reference`).
3. **`standardise_vendor()`**: Normalises whitespace, casing, punctuation, and corporate suffixes (`Ltd`, `Pvt`, `Limited`, `India`) to 4 canonical vendors (`Ingram Books`, `Penguin Random House India`, `HarperCollins India`, `Scholastic India`).
4. **Catalogue De-duplication**: Groups records by validated ISBN-13; records with blank or invalid ISBNs are matched via normalised `title + author` key. Outputs `duplicate_review` and `master_catalogue`.
5. **Invoice Repair**: Drops duplicate `invoice_no` rows; recovers missing `amount = qty * unit_price`; fills missing `category` from `master_catalogue` via cleaned ISBN-13; flags non-positive `qty` or unrecoverable missing `amount`/`category` as `needs_review = 1` (excluded from totals, displayed separately).

---

## 5. Acquisition Scoring Formula (`src/analytics.py`)

For **held titles** (`loans_per_copy >= 8.0` or `open_requests > 0`):
$$\text{Score} = 0.50 \times \text{loans\_per\_copy} + 3.0 \times \text{open\_requests} + 15.0 \times \text{clamp}(\text{trend\_ratio}, -0.5, 2.0)$$
where $\text{trend\_ratio} = \frac{\text{recent\_3m\_loans} - \text{prev\_3m\_loans}}{\max(\text{prev\_3m\_loans}, 1)}$.

For **unheld requested new titles**:
$$\text{Score} = 12.0 + 8.0 \times \text{open\_requests}$$

- **Estimated Cost**: $\text{suggested\_copies} \times \text{est\_unit\_price}$ (uses historical title invoice average, falling back to request estimate or category average unit price).
- **Budget Allocation**: Candidates are sorted descending by `candidate_score` and **greedily funded** within each category's remaining budget (`Fund` vs `Defer (over budget)`).

---

## 6. How to Run (3 Commands)

From inside `library_analytics/`:

```bash
# 1. Create and activate a virtual environment & install packages
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

# 2. Run the full pipeline (generate -> clean -> load SQLite) and launch Streamlit
bash run_all.sh
```

Or run tests independently:

```bash
# 3. Execute pytest unit tests
pytest -v
```

*(On Windows, run `run_all.bat` instead of `bash run_all.sh`.)*

---

## 7. Screenshots

- `[Screenshot Placeholder: Tab 1 – Overview KPIs, Budget vs Spend, & Automated Interpretation]`
- `[Screenshot Placeholder: Tab 2 – Catalogue Duplicate Groups & Side-by-Side Comparison]`
- `[Screenshot Placeholder: Tab 3 – Demand vs Copies Scatter Plot & Surplus Transfer List]`
- `[Screenshot Placeholder: Tab 5 – Acquisition Candidates & Evidence Drill-Down]`
- `[Screenshot Placeholder: Tab 7 – Read-Only SQLite SQL Explorer]`

---

## 8. Limitations & Future Work

- **Limitations**:
  - Uses synthetic seed-reproducible data (`SEED = 42`) rather than live ILS/MARC feeds.
  - Invoices are recorded at the central network level rather than per-branch, so branch filters affect circulation and catalogue copies rather than spend.
  - Title matching for blank ISBNs uses exact normalised `title + author` equality (no fuzzy/Levenshtein matching for typos).
- **Future Work**:
  - Add MARC21 / Koha CSV importers and fuzzy string matching (`rapidfuzz`) for misspelled blank-ISBN titles.
  - Track copy condition/loss rates and branch-level inter-library transfer routing.
  - Add multi-year budget forecasting and vendor price-trend alerts.
