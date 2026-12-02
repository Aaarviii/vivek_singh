# Viva & Practical Exam Notes

## 1. Two-Minute Project Explanation

> "This project is an offline **Public Library Acquisition and Budget Planning Analytics Tool** built for a three-branch library network (`Central`, `North`, `East`) in Indian Rupees (`Rs`).
>
> In real library operations, acquisition planning fails because raw CSV exports suffer from duplicate catalogue entries—such as the same book stored under ISBN-10, hyphenated ISBN-13, uppercase titles, or blank ISBNs—alongside inconsistent category names, fragmented vendor names, and incomplete vendor invoices.
>
> I built an end-to-end Python pipeline (`generate_data.py` -> `clean.py` -> `db.py` -> `analytics.py` -> `app.py`). First, `clean.py` validates and converts ISBN-10s to canonical ISBN-13s, standardises categories and vendor names, merges duplicates using ISBN-13 with a normalised `title + author` fallback, repairs missing invoice amounts (`qty * unit_price`) and missing categories via catalogue lookup, and isolates unrecoverable rows (`needs_review`).
>
> Next, `db.py` loads the 8 cleaned tables into SQLite (`db/library.db`) with primary keys, indexes, and 4 analytical SQL views. Finally, `analytics.py` and the 7-tab Streamlit + Plotly dashboard compute demand-per-copy ratios, budget utilisation, vendor spend shares, an automated findings narrative, and a greedy budget-constrained acquisition plan with plain-English supporting evidence and a read-only SQL Explorer."

---

## 2. 15 Likely Viva Questions & Model Answers

1. **What is the difference between ISBN-10 and ISBN-13, and how did you convert between them?**
   - ISBN-10 uses 10 characters with a modulo-11 weighted check digit (`10` down to `1`, where `10` is written as `X`). ISBN-13 uses 13 digits (typically prefixed with `978`) and a modulo-10 alternating `1, 3` weighted check digit. To convert a valid ISBN-10 to ISBN-13, we prepend `978` to its first 9 digits and recompute the 13th check digit using the ISBN-13 formula.

2. **Why did you use SQLite instead of keeping everything only in pandas DataFrames?**
   - SQLite provides relational integrity (primary keys, foreign keys, indexes), reusable SQL views (`v_demand_vs_copies`, `v_spend_by_category`, `v_spend_by_vendor`, `v_acquisition_candidates`), persistent storage across sessions, and allows the dashboard's SQL Explorer tab to run ad-hoc `SELECT` queries without reloading CSVs.

3. **How did you detect and merge duplicate catalogue records?**
   - First, `normalise_isbn()` converts valid ISBN-10 and hyphenated ISBN-13 strings into canonical 13-digit ISBN-13s. Records sharing a valid ISBN-13 are grouped together. Second, records with blank or invalid ISBNs are matched to existing ISBN groups—or to each other—using a normalised `title + author` key (`lowercase`, whitespace collapsed, punctuation stripped).

4. **How do you handle duplicate records whose titles have different casing or whitespace?**
   - `normalise_text_key()` lowercases and strips punctuation/extra spaces for matching, while `_pick_canonical_title()` selects the clean mixed-case title for the `master_catalogue` display record.

5. **How are incomplete or corrupt invoices handled without distorting spend totals?**
   - Exact duplicate `invoice_no` rows are dropped. Missing `amount` is recovered via `qty * unit_price` when both are positive; missing `category` is looked up from `master_catalogue` via cleaned ISBN-13. Rows with `qty <= 0`, missing both `amount` and `unit_price`, or unresolvable missing categories are flagged `needs_review = 1`, excluded from `v_spend_by_category` and `v_spend_by_vendor`, and displayed in a separate review panel.

6. **How is the acquisition candidate score calculated?**
   - For held titles, $\text{Score} = 0.50 \times \text{loans\_per\_copy} + 3.0 \times \text{open\_requests} + 15.0 \times \text{clamp}(\text{trend\_ratio}, -0.5, 2.0)$, combining circulation intensity, patron demand, and 3-month momentum. For unheld titles requested by patrons, $\text{Score} = 12.0 + 8.0 \times \text{open\_requests}$.

7. **How does the greedy budget allocation (`Fund` vs `Defer`) work?**
   - Candidates are sorted in descending order of `candidate_score`. For each candidate, we check its category's remaining budget (`allocated_amount - valid_spend`). If `remaining_budget >= estimated_cost`, the candidate is marked `Fund` and its cost is deducted from that category's running headroom; otherwise it is marked `Defer (over budget)`.

8. **What is the difference between `loans_per_copy` and `demand_pressure`?**
   - `loans_per_copy` measures historical circulation per available copy (`total_loans / total_copies`), while `demand_pressure` adds open purchase requests (`loans_per_copy + open_requests`) to capture unmet patron waitlist demand.

9. **How do you prevent SQL injection or destructive queries in the SQL Explorer tab?**
   - Two layers: (1) `execute_user_select()` strips SQL comments, rejects multi-statement `;` inputs, requires the query to start with `SELECT` or `WITH`, and blocks write/DDL keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `PRAGMA`, etc.); (2) the SQLite connection itself is opened in engine-enforced read-only URI mode (`file:...?mode=ro`).

10. **Why format currency with Indian digit grouping (`Rs 1,23,456`) instead of standard Western grouping?**
    - Because the library network operates in INR; Indian numbering groups the rightmost 3 digits and then pairs of 2 digits (lakhs/crores), matching local financial reporting standards.

11. **What are the three main summary measures your dashboard delivers?**
    - (1) **Loans per copy (demand ratio)** & **demand pressure** to classify Shortage/Balanced/Surplus titles; (2) **Budget utilisation %** & **remaining budget** with overspend flags; (3) **Vendor spend share %** & average unit price (plus **duplicate rate %** and **acquisition candidate score**).

12. **How do you ensure reproducibility of the mock dataset?**
    - `src/generate_data.py` uses a fixed `random.Random(42)` instance (`SEED = 42`), so every run produces identical records, anomalies, and metrics.

13. **What happens if a user selects extreme slider values or empty filters in Streamlit?**
    - Empty branch/category selections return a friendly warning instead of empty-query crashes; the surplus threshold slider's upper bound dynamically stays below the shortage threshold; and the budget adjustment slider (`50%–150%`) recalculates utilisation and greedy funding live.

14. **What are the main limitations of this implementation?**
    - Exact `title + author` key matching doesn't catch typos in blank-ISBN records (fuzzy matching would help), invoices lack a branch column so spend is tracked centrally, and the dataset is synthetic rather than connected to a live Koha/ILS database.

15. **How would you scale this to a real 100-branch library system with millions of loans?**
    - Replace SQLite with PostgreSQL or DuckDB, partition the `loans` fact table by year/month, run incremental ETL pipelines instead of full reloads, add fuzzy matching (`rapidfuzz`) in a staging queue for deduplication, and move aggregations into materialized views.

---

## 3. Five-Minute Live Demo Script (Tab by Tab)

1. **Start (`0:00–0:30`)**: Run `bash run_all.sh` in terminal, showing the 4-stage pipeline (`generate_data` -> `clean` -> `db` -> `streamlit`) completing in seconds.
2. **Tab 1 – Overview (`0:30–1:15`)**: Point out the 6 KPI cards (`Distinct Titles`, `Total Loans`, `Duplicate Groups`, `Total Spend`, `Budget Utilisation`, `Shortage Titles`), the grouped Budget vs Spend bar chart (highlighting overspent categories), Vendor Spend donut, Monthly Loans trend, and the auto-generated Interpretation & Recommendations box.
3. **Tab 2 – Duplicates (`1:15–1:50`)**: Show the `duplicate_review` table and duplicate rate %. Pick one duplicate group in the dropdown to display raw records (ISBN-10, hyphenated ISBN-13, blank ISBN) side by side with the merged `master_catalogue` record.
4. **Tab 3 – Demand vs Copies (`1:50–2:30`)**: Show the scatter plot highlighting red **Shortage** titles vs yellow **Surplus** titles. Adjust the sidebar `Shortage threshold` slider live to show labels updating, and scroll down to the Surplus transfer/weeding list.
5. **Tab 4 – Spending (`2:30–3:10`)**: Review category budget utilisation (including overspent `Fiction` and `Science & Technology`), vendor shares (`Ingram Books`, `Penguin Random House India`, etc.), invoice drill-down, and the separate **`needs_review`** panel explaining why negative quantities and missing amounts/unit prices are excluded from totals.
6. **Tab 5 – Acquisition Candidates (`3:10–4:00`)**: Show ranked candidates with `Fund` vs `Defer (over budget)` and plain-English evidence strings. Adjust the `Category budget adjustment (%)` slider to show deferred items becoming funded. Select a candidate to trace its catalogue records, monthly loan chart, requests, and invoices.
7. **Tab 6 – Data Quality & Tab 7 – SQL Explorer (`4:00–5:00`)**: Show the before/after counts and `data_quality_log` in Tab 6. Switch to Tab 7, run an example `SELECT` query, and intentionally run a `DROP TABLE` query to demonstrate that write operations are blocked.
