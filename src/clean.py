"""Data cleaning, standardisation, deduplication, and repair pipeline."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

CANONICAL_CATEGORIES = [
    "Fiction",
    "Science Fiction",
    "Children",
    "History",
    "Science & Technology",
    "Biography",
    "Self-Help",
    "Reference",
]

CATEGORY_MAPPING: Dict[str, str] = {
    "fiction": "Fiction",
    "general fiction": "Fiction",
    "science fiction": "Science Fiction",
    "science-fiction": "Science Fiction",
    "sci-fi": "Science Fiction",
    "scifi": "Science Fiction",
    "sci fi": "Science Fiction",
    "children": "Children",
    "kids": "Children",
    "childrens": "Children",
    "children's": "Children",
    "history": "History",
    "history & heritage": "History",
    "world history": "History",
    "science & technology": "Science & Technology",
    "science and technology": "Science & Technology",
    "sci & tech": "Science & Technology",
    "science": "Science & Technology",
    "technology": "Science & Technology",
    "tech": "Science & Technology",
    "biography": "Biography",
    "biographies": "Biography",
    "memoir": "Biography",
    "self-help": "Self-Help",
    "self help": "Self-Help",
    "personal development": "Self-Help",
    "reference": "Reference",
    "ref": "Reference",
    "reference books": "Reference",
}

VENDOR_BASE_MAPPING: Dict[str, str] = {
    "ingram books": "Ingram Books",
    "ingram": "Ingram Books",
    "penguin random house": "Penguin Random House India",
    "penguin": "Penguin Random House India",
    "harpercollins": "HarperCollins India",
    "harper collins": "HarperCollins India",
    "scholastic": "Scholastic India",
}

_VENDOR_SUFFIX_RE = re.compile(
    r"\b(pvt\.?|private|ltd\.?|limited|inc\.?|llc|co\.?|india)\b",
    flags=re.IGNORECASE,
)


def _is_missing(value: Any) -> bool:
    """Return True if value is None, NaN, or blank whitespace."""
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except TypeError:
        pass
    return str(value).strip() == ""


def _compute_isbn13_check_digit(first12: str) -> str:
    """Compute the ISBN-13 check digit for a 12-digit numeric string."""
    total = sum(int(ch) * (1 if idx % 2 == 0 else 3) for idx, ch in enumerate(first12))
    return str((10 - (total % 10)) % 10)


def normalise_isbn(raw_isbn: Any) -> Optional[str]:
    """Normalise an ISBN-10 or ISBN-13 string to a validated 13-digit ISBN-13.

    Strips hyphens and spaces, validates check digits, and converts valid
    ISBN-10 values (prefixing 978 and recomputing the ISBN-13 check digit).
    Returns None when the input is missing or fails validation.
    """
    if _is_missing(raw_isbn):
        return None

    cleaned = re.sub(r"[-\s]+", "", str(raw_isbn).strip()).upper()

    if len(cleaned) == 10:
        if not re.fullmatch(r"\d{9}[\dX]", cleaned):
            return None
        weighted_sum = sum(
            (10 - idx) * (10 if ch == "X" else int(ch))
            for idx, ch in enumerate(cleaned)
        )
        if weighted_sum % 11 != 0:
            return None
        core12 = "978" + cleaned[:9]
        return core12 + _compute_isbn13_check_digit(core12)

    if len(cleaned) == 13:
        if not re.fullmatch(r"\d{13}", cleaned):
            return None
        expected_check = _compute_isbn13_check_digit(cleaned[:12])
        if cleaned[12] != expected_check:
            return None
        return cleaned

    return None


def standardise_category(raw_category: Any) -> Optional[str]:
    """Map raw category variants to the canonical category list.

    Returns None when the category is missing/blank.
    """
    if _is_missing(raw_category):
        return None
    norm = re.sub(r"\s+", " ", str(raw_category).strip()).lower()
    if norm in CATEGORY_MAPPING:
        return CATEGORY_MAPPING[norm]
    return re.sub(r"\s+", " ", str(raw_category).strip()).title()


def standardise_vendor(raw_vendor: Any) -> Optional[str]:
    """Normalise vendor casing, whitespace, and corporate suffixes to canonical names."""
    if _is_missing(raw_vendor):
        return None
    text = str(raw_vendor).strip()
    # Remove punctuation like periods and commas before stripping suffixes
    text = re.sub(r"[.,]+", " ", text)
    text = _VENDOR_SUFFIX_RE.sub(" ", text)
    base_key = re.sub(r"\s+", " ", text).strip().lower()
    if base_key in VENDOR_BASE_MAPPING:
        return VENDOR_BASE_MAPPING[base_key]
    return re.sub(r"\s+", " ", str(raw_vendor).strip()).title()


def normalise_text_key(value: Any) -> str:
    """Return a canonical lowercase alphanumeric key for fuzzy-free title/author matching."""
    if _is_missing(value):
        return ""
    text = str(value).strip().lower()
    text = re.sub(r"[^a-z0-9\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _pick_canonical_title(titles: pd.Series) -> str:
    """Choose the cleanest display title among duplicate records."""
    candidates = [re.sub(r"\s+", " ", str(t).strip()) for t in titles if not _is_missing(t)]
    if not candidates:
        return "Untitled"
    # Prefer mixed-case titles over ALL CAPS or all lowercase
    mixed = [t for t in candidates if not t.isupper() and not t.islower()]
    if mixed:
        return mixed[0]
    return candidates[0].title()


def deduplicate_catalogue(
    catalogue_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, List[Dict[str, Any]]]:
    """Clean and de-duplicate raw catalogue records into master titles and review groups.

    Returns:
        master_catalogue: One row per distinct title with summed copies.
        catalogue_records: Enriched raw records linked to master_id.
        duplicate_review: Summary of groups with >= 2 raw records.
        quality_entries: Data quality metrics discovered during cleaning.
    """
    df = catalogue_df.copy()
    df["raw_isbn"] = df["isbn"].fillna("").astype(str).str.strip()
    df["clean_isbn"] = df["isbn"].apply(normalise_isbn)
    df["clean_title"] = df["title"].apply(
        lambda x: re.sub(r"\s+", " ", str(x).strip()) if not _is_missing(x) else ""
    )
    df["clean_author"] = df["author"].apply(
        lambda x: re.sub(r"\s+", " ", str(x).strip()) if not _is_missing(x) else ""
    )
    df["clean_category"] = df["category"].apply(standardise_category).fillna("Uncategorized")
    df["copies"] = pd.to_numeric(df["copies"], errors="coerce").fillna(0).astype(int)
    df["publication_year"] = pd.to_numeric(df["publication_year"], errors="coerce").fillna(0).astype(int)
    df["title_author_key"] = (
        df["clean_title"].apply(normalise_text_key)
        + "||"
        + df["clean_author"].apply(normalise_text_key)
    )

    # Pass 1: map valid title_author_key -> ISBN group key when any record has a valid ISBN
    ta_to_isbn_group: Dict[str, str] = {}
    for _, row in df[df["clean_isbn"].notna()].iterrows():
        ta_key = row["title_author_key"]
        if ta_key and ta_key not in ta_to_isbn_group:
            ta_to_isbn_group[ta_key] = f"ISBN:{row['clean_isbn']}"

    # Pass 2: assign group_key to every record
    group_keys: List[str] = []
    match_methods: List[str] = []
    for _, row in df.iterrows():
        if pd.notna(row["clean_isbn"]):
            group_keys.append(f"ISBN:{row['clean_isbn']}")
            match_methods.append("isbn13")
        elif row["title_author_key"] in ta_to_isbn_group:
            group_keys.append(ta_to_isbn_group[row["title_author_key"]])
            match_methods.append("title_author_fallback")
        else:
            group_keys.append(f"TA:{row['title_author_key']}")
            match_methods.append("title_author_only")

    df["_group_key"] = group_keys
    df["_match_method"] = match_methods

    # Assign deterministic master_id ordered by canonical title
    group_canonical_title = (
        df.groupby("_group_key")["clean_title"]
        .apply(_pick_canonical_title)
        .sort_values()
    )
    group_to_master_id = {
        gkey: f"M-{idx:04d}" for idx, gkey in enumerate(group_canonical_title.index, start=1)
    }
    df["master_id"] = df["_group_key"].map(group_to_master_id)

    # Build duplicate_review and master_catalogue
    master_rows: List[Dict[str, Any]] = []
    dup_review_rows: List[Dict[str, Any]] = []
    dup_group_counter = 1
    master_to_dup_group: Dict[str, Optional[str]] = {}

    for gkey, grp in df.groupby("_group_key", sort=False):
        master_id = group_to_master_id[gkey]
        canonical_title = _pick_canonical_title(grp["clean_title"])
        canonical_author = _pick_canonical_title(grp["clean_author"])
        valid_isbns = [x for x in grp["clean_isbn"].dropna().unique()]
        isbn13 = valid_isbns[0] if valid_isbns else None

        # Choose most frequent canonical category in the group
        cat_counts = grp["clean_category"].value_counts()
        canonical_cat = str(cat_counts.index[0])
        total_copies = int(grp["copies"].sum())
        pub_year = int(grp["publication_year"].mode().iloc[0]) if not grp["publication_year"].empty else 0
        branches = ", ".join(sorted(grp["branch"].dropna().astype(str).unique()))
        record_count = len(grp)

        master_rows.append(
            {
                "master_id": master_id,
                "isbn13": isbn13,
                "title": canonical_title,
                "author": canonical_author,
                "category": canonical_cat,
                "total_copies": total_copies,
                "publication_year": pub_year,
                "record_count": record_count,
                "branches": branches,
                "title_author_key": grp["title_author_key"].iloc[0],
            }
        )

        if record_count > 1:
            group_id = f"DUP-{dup_group_counter:03d}"
            dup_group_counter += 1
            master_to_dup_group[master_id] = group_id

            raw_isbns_list = [x if x else "<blank>" for x in grp["raw_isbn"].tolist()]
            raw_isbns_unique = "; ".join(dict.fromkeys(raw_isbns_list))
            cats_seen = ", ".join(sorted(grp["category"].fillna("<blank>").astype(str).str.strip().unique()))

            reasons: List[str] = []
            if any(m == "title_author_fallback" for m in grp["_match_method"]):
                reasons.append("Blank/invalid ISBN matched via title+author")
            if any("-" in r or len(re.sub(r"[-\s]", "", r)) == 10 for r in grp["raw_isbn"] if r):
                reasons.append("ISBN-10 / hyphenated ISBN-13 format variant")
            titles_raw = grp["title"].fillna("").astype(str).str.strip().tolist()
            if len(set(titles_raw)) > 1:
                reasons.append("Title case/whitespace variant")
            if not reasons:
                reasons.append("Same ISBN-13 across multiple branch records")

            dup_review_rows.append(
                {
                    "group_id": group_id,
                    "master_id": master_id,
                    "title": canonical_title,
                    "author": canonical_author,
                    "number_of_records": record_count,
                    "raw_isbns": raw_isbns_unique,
                    "reason_for_match": "; ".join(reasons),
                    "combined_copies": total_copies,
                    "categories_seen": cats_seen,
                }
            )
        else:
            master_to_dup_group[master_id] = None

    df["duplicate_group_id"] = df["master_id"].map(master_to_dup_group)
    df["is_duplicate_record"] = df["duplicate_group_id"].notna().astype(int)

    master_df = pd.DataFrame(master_rows).sort_values("master_id").reset_index(drop=True)
    dup_review_df = (
        pd.DataFrame(dup_review_rows).sort_values("number_of_records", ascending=False).reset_index(drop=True)
        if dup_review_rows
        else pd.DataFrame(
            columns=[
                "group_id",
                "master_id",
                "title",
                "author",
                "number_of_records",
                "raw_isbns",
                "reason_for_match",
                "combined_copies",
                "categories_seen",
            ]
        )
    )

    catalogue_records_df = df[
        [
            "record_id",
            "master_id",
            "raw_isbn",
            "clean_isbn",
            "title",
            "clean_title",
            "author",
            "clean_author",
            "category",
            "clean_category",
            "branch",
            "copies",
            "publication_year",
            "title_author_key",
            "is_duplicate_record",
            "duplicate_group_id",
        ]
    ].rename(columns={"title": "raw_title", "category": "raw_category"})

    # Compute quality metrics for catalogue
    raw_nonblank_isbn = df["raw_isbn"].apply(lambda s: not _is_missing(s))
    isbn_normalised_changed = int((raw_nonblank_isbn & df["clean_isbn"].notna() & (df["raw_isbn"] != df["clean_isbn"])).sum())
    isbn_invalid = int((raw_nonblank_isbn & df["clean_isbn"].isna()).sum())
    isbn_blank = int((~raw_nonblank_isbn).sum())
    cat_changed = int((df["category"].fillna("").astype(str).str.strip() != df["clean_category"]).sum())
    extra_dup_records = int(len(df) - len(master_df))

    quality_entries = [
        {
            "issue_type": "Catalogue ISBN format / ISBN-10 conversion",
            "dataset": "catalogue",
            "total_checked": int(len(df)),
            "count_fixed": isbn_normalised_changed,
            "count_unresolved": isbn_invalid + isbn_blank,
            "details": f"{isbn_normalised_changed} ISBNs normalised (hyphens/ISBN-10); {isbn_blank} blank, {isbn_invalid} invalid check digit",
        },
        {
            "issue_type": "Catalogue duplicate records merged",
            "dataset": "catalogue",
            "total_checked": int(len(df)),
            "count_fixed": extra_dup_records,
            "count_unresolved": 0,
            "details": f"{len(df)} raw records consolidated into {len(master_df)} master titles ({len(dup_review_df)} duplicate groups)",
        },
        {
            "issue_type": "Catalogue category variants standardised",
            "dataset": "catalogue",
            "total_checked": int(len(df)),
            "count_fixed": cat_changed,
            "count_unresolved": 0,
            "details": "Mapped Sci-Fi/Kids/casing variants to 8 canonical categories",
        },
    ]

    return master_df, catalogue_records_df, dup_review_df, quality_entries


def repair_invoices(
    invoices_df: pd.DataFrame,
    master_catalogue: pd.DataFrame,
) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """Deduplicate, standardise, and repair invoice records; flag unrecoverable rows."""
    df = invoices_df.copy()
    total_raw = len(df)

    # 1. Drop exact duplicate invoice_no rows
    dup_invoice_count = int(df.duplicated(subset=["invoice_no"], keep="first").sum())
    df = df.drop_duplicates(subset=["invoice_no"], keep="first").reset_index(drop=True)

    # 2. Standardise vendor and ISBN
    df["raw_vendor"] = df["vendor"].fillna("").astype(str).str.strip()
    df["vendor"] = df["vendor"].apply(standardise_vendor).fillna("Unknown Vendor")
    vendor_changed = int((df["raw_vendor"] != df["vendor"]).sum())

    df["raw_isbn"] = df["isbn"].fillna("").astype(str).str.strip()
    df["clean_isbn"] = df["isbn"].apply(normalise_isbn)
    raw_isbn_present = df["raw_isbn"].apply(lambda s: not _is_missing(s))
    inv_isbn_invalid = int((raw_isbn_present & df["clean_isbn"].isna()).sum())
    inv_isbn_fixed = int((raw_isbn_present & df["clean_isbn"].notna() & (df["raw_isbn"] != df["clean_isbn"])).sum())

    # 3. Numeric parsing & amount recovery
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce")
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")

    df["raw_category"] = df["category"].fillna("").astype(str).str.strip()
    df["clean_category"] = df["category"].apply(standardise_category)

    # Build lookup from master_catalogue: isbn13 -> category and normalised title -> category
    isbn_to_cat = (
        master_catalogue.dropna(subset=["isbn13"])
        .set_index("isbn13")["category"]
        .to_dict()
    )
    isbn_to_master = (
        master_catalogue.dropna(subset=["isbn13"])
        .set_index("isbn13")["master_id"]
        .to_dict()
    )
    title_to_cat = (
        master_catalogue.assign(_tkey=master_catalogue["title"].apply(normalise_text_key))
        .drop_duplicates(subset=["_tkey"])
        .set_index("_tkey")["category"]
        .to_dict()
    )

    df["master_id"] = df["clean_isbn"].map(isbn_to_master)

    amount_recovered = 0
    amount_unresolved = 0
    cat_recovered = 0
    cat_unresolved = 0
    bad_qty_count = 0

    needs_review_flags: List[int] = []
    review_reasons: List[str] = []
    repaired_amounts: List[Optional[float]] = []
    repaired_unit_prices: List[Optional[float]] = []
    final_categories: List[str] = []

    for _, row in df.iterrows():
        reasons: List[str] = []
        qty = row["qty"]
        unit_price = row["unit_price"]
        amount = row["amount"]

        valid_qty = pd.notna(qty) and qty > 0
        if not valid_qty:
            bad_qty_count += 1
            reasons.append("Zero or negative quantity")

        # Recover missing amount when qty > 0 and unit_price > 0
        final_amount: Optional[float] = float(amount) if pd.notna(amount) and amount > 0 else None
        final_unit_price: Optional[float] = float(unit_price) if pd.notna(unit_price) and unit_price > 0 else None

        if final_amount is None:
            if valid_qty and final_unit_price is not None:
                final_amount = round(float(qty) * final_unit_price, 2)
                amount_recovered += 1
            else:
                amount_unresolved += 1
                reasons.append("Missing amount and unit_price")
        elif final_unit_price is None and valid_qty:
            # Recover unit price if total amount and positive qty are known
            final_unit_price = round(final_amount / float(qty), 2)

        # Recover missing category from catalogue via cleaned ISBN (or title fallback)
        cat = row["clean_category"]
        if _is_missing(cat):
            clean_isbn = row["clean_isbn"]
            if pd.notna(clean_isbn) and clean_isbn in isbn_to_cat:
                cat = isbn_to_cat[clean_isbn]
                cat_recovered += 1
            else:
                tkey = normalise_text_key(row["title"])
                if tkey in title_to_cat and pd.notna(clean_isbn):
                    cat = title_to_cat[tkey]
                    cat_recovered += 1
                else:
                    cat = "Uncategorized"
                    cat_unresolved += 1
                    reasons.append("Missing category (unmatched ISBN)")

        needs_review = 1 if reasons else 0
        needs_review_flags.append(needs_review)
        review_reasons.append("; ".join(reasons))
        repaired_amounts.append(final_amount)
        repaired_unit_prices.append(final_unit_price)
        final_categories.append(str(cat))

    df["qty"] = df["qty"].fillna(0).astype(int)
    df["unit_price"] = repaired_unit_prices
    df["amount"] = repaired_amounts
    df["category"] = final_categories
    df["needs_review"] = needs_review_flags
    df["review_reason"] = review_reasons
    df["title"] = df["title"].apply(lambda x: re.sub(r"\s+", " ", str(x).strip()))

    cleaned_invoices = df[
        [
            "invoice_no",
            "vendor",
            "raw_vendor",
            "master_id",
            "raw_isbn",
            "clean_isbn",
            "title",
            "qty",
            "unit_price",
            "amount",
            "category",
            "raw_category",
            "invoice_date",
            "needs_review",
            "review_reason",
        ]
    ]

    quality_entries = [
        {
            "issue_type": "Duplicate invoice numbers removed",
            "dataset": "invoices",
            "total_checked": total_raw,
            "count_fixed": dup_invoice_count,
            "count_unresolved": 0,
            "details": f"Dropped {dup_invoice_count} exact duplicate invoice_no rows",
        },
        {
            "issue_type": "Vendor name variants standardised",
            "dataset": "invoices",
            "total_checked": len(df),
            "count_fixed": vendor_changed,
            "count_unresolved": 0,
            "details": "Normalised whitespace, casing, and suffixes (Ltd/Pvt/India) to 4 canonical vendors",
        },
        {
            "issue_type": "Invoice ISBN format / invalid check digit",
            "dataset": "invoices",
            "total_checked": len(df),
            "count_fixed": inv_isbn_fixed,
            "count_unresolved": inv_isbn_invalid,
            "details": f"{inv_isbn_fixed} ISBNs normalised; {inv_isbn_invalid} invalid check digit(s)",
        },
        {
            "issue_type": "Missing invoice amount recovered (qty x unit_price)",
            "dataset": "invoices",
            "total_checked": len(df),
            "count_fixed": amount_recovered,
            "count_unresolved": amount_unresolved,
            "details": f"Recovered {amount_recovered} amounts; {amount_unresolved} unrecoverable (flagged needs_review)",
        },
        {
            "issue_type": "Missing invoice category filled via catalogue ISBN",
            "dataset": "invoices",
            "total_checked": len(df),
            "count_fixed": cat_recovered,
            "count_unresolved": cat_unresolved,
            "details": f"Filled {cat_recovered} categories from catalogue; {cat_unresolved} unmatched (flagged needs_review)",
        },
        {
            "issue_type": "Non-positive invoice quantities flagged",
            "dataset": "invoices",
            "total_checked": len(df),
            "count_fixed": 0,
            "count_unresolved": bad_qty_count,
            "details": f"Flagged {bad_qty_count} rows with qty <= 0 as needs_review",
        },
    ]

    return cleaned_invoices, quality_entries


def link_loans_and_requests(
    loans_df: pd.DataFrame,
    requests_df: pd.DataFrame,
    catalogue_records: pd.DataFrame,
    master_catalogue: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, List[Dict[str, Any]]]:
    """Link loans via record_id and purchase requests via cleaned ISBN or title to master_id."""
    # Link loans
    rec_map = catalogue_records.set_index("record_id")[["master_id", "clean_isbn", "clean_category"]].to_dict("index")
    loans = loans_df.copy()
    loans["master_id"] = loans["record_id"].map(lambda r: rec_map.get(r, {}).get("master_id"))
    loans["clean_isbn"] = loans["record_id"].map(lambda r: rec_map.get(r, {}).get("clean_isbn"))
    loans["category"] = loans["record_id"].map(lambda r: rec_map.get(r, {}).get("clean_category", "Uncategorized"))
    unlinked_loans = int(loans["master_id"].isna().sum())

    # Link requests
    req = requests_df.copy()
    req["raw_isbn"] = req["isbn"].fillna("").astype(str).str.strip()
    req["clean_isbn"] = req["isbn"].apply(normalise_isbn)
    req["raw_category"] = req["category"].fillna("").astype(str).str.strip()
    req["category"] = req["category"].apply(standardise_category).fillna("Uncategorized")
    req["clean_title"] = req["title"].apply(lambda x: re.sub(r"\s+", " ", str(x).strip()).title() if str(x).isupper() else re.sub(r"\s+", " ", str(x).strip()))
    req["title_key"] = req["clean_title"].apply(normalise_text_key)
    req["est_price"] = pd.to_numeric(req["est_price"], errors="coerce").fillna(0.0)

    isbn_to_master = (
        master_catalogue.dropna(subset=["isbn13"])
        .set_index("isbn13")["master_id"]
        .to_dict()
    )
    title_to_master = (
        master_catalogue.assign(_tkey=master_catalogue["title"].apply(normalise_text_key))
        .drop_duplicates(subset=["_tkey"])
        .set_index("_tkey")["master_id"]
        .to_dict()
    )

    matched_masters: List[Optional[str]] = []
    held_flags: List[int] = []
    for _, row in req.iterrows():
        m_id = None
        if pd.notna(row["clean_isbn"]) and row["clean_isbn"] in isbn_to_master:
            m_id = isbn_to_master[row["clean_isbn"]]
        elif row["title_key"] in title_to_master:
            m_id = title_to_master[row["title_key"]]
        matched_masters.append(m_id)
        held_flags.append(1 if m_id is not None else 0)

    req["master_id"] = matched_masters
    req["is_held_in_catalogue"] = held_flags

    req_isbn_fixed = int(
        (req["raw_isbn"].apply(lambda s: not _is_missing(s)) & req["clean_isbn"].notna() & (req["raw_isbn"] != req["clean_isbn"])).sum()
    )
    req_cat_fixed = int((req["raw_category"] != req["category"]).sum())
    unheld_req_count = int((req["is_held_in_catalogue"] == 0).sum())

    cleaned_requests = req[
        [
            "request_id",
            "master_id",
            "is_held_in_catalogue",
            "raw_isbn",
            "clean_isbn",
            "clean_title",
            "category",
            "raw_category",
            "branch",
            "request_date",
            "status",
            "est_price",
        ]
    ].rename(columns={"clean_title": "title"})

    quality_entries = [
        {
            "issue_type": "Loans linked to master titles",
            "dataset": "loans",
            "total_checked": len(loans),
            "count_fixed": int(len(loans) - unlinked_loans),
            "count_unresolved": unlinked_loans,
            "details": f"Linked {len(loans) - unlinked_loans} loan rows via record_id to deduplicated master_id",
        },
        {
            "issue_type": "Purchase request ISBNs normalised",
            "dataset": "requests",
            "total_checked": len(cleaned_requests),
            "count_fixed": req_isbn_fixed,
            "count_unresolved": 0,
            "details": f"{req_isbn_fixed} request ISBNs converted/cleaned; {unheld_req_count} requests for unheld new titles",
        },
        {
            "issue_type": "Purchase request categories standardised",
            "dataset": "requests",
            "total_checked": len(cleaned_requests),
            "count_fixed": req_cat_fixed,
            "count_unresolved": 0,
            "details": f"{req_cat_fixed} request category variants mapped to canonical categories",
        },
    ]

    return loans, cleaned_requests, quality_entries


def clean_budgets(budgets_df: pd.DataFrame) -> pd.DataFrame:
    """Standardise category names and ensure numeric allocated_amount in budgets."""
    df = budgets_df.copy()
    df["category"] = df["category"].apply(standardise_category).fillna("Uncategorized")
    df["allocated_amount"] = pd.to_numeric(df["allocated_amount"], errors="coerce").fillna(0.0)
    return df[["category", "fiscal_year", "allocated_amount"]]


def run_cleaning_pipeline(
    raw_dir: Path | str | None = None,
    processed_dir: Path | str | None = None,
) -> Dict[str, pd.DataFrame]:
    """Execute the full cleaning pipeline, export processed CSVs, and return DataFrames."""
    root = Path(__file__).resolve().parents[1]
    raw_path = Path(raw_dir) if raw_dir else root / "data" / "raw"
    proc_path = Path(processed_dir) if processed_dir else root / "data" / "processed"
    proc_path.mkdir(parents=True, exist_ok=True)

    raw_catalogue = pd.read_csv(raw_path / "catalogue.csv", dtype=str, keep_default_na=False)
    raw_loans = pd.read_csv(raw_path / "loans.csv", dtype=str, keep_default_na=False)
    raw_requests = pd.read_csv(raw_path / "purchase_requests.csv", dtype=str, keep_default_na=False)
    raw_invoices = pd.read_csv(raw_path / "invoices.csv", dtype=str, keep_default_na=False)
    raw_budgets = pd.read_csv(raw_path / "budgets.csv", dtype=str, keep_default_na=False)

    master_catalogue, catalogue_records, duplicate_review, cat_logs = deduplicate_catalogue(raw_catalogue)
    invoices_clean, inv_logs = repair_invoices(raw_invoices, master_catalogue)
    loans_clean, requests_clean, link_logs = link_loans_and_requests(
        raw_loans, raw_requests, catalogue_records, master_catalogue
    )
    budgets_clean = clean_budgets(raw_budgets)

    data_quality_log = pd.DataFrame(cat_logs + inv_logs + link_logs)

    outputs = {
        "master_catalogue": master_catalogue,
        "catalogue_records": catalogue_records,
        "duplicate_review": duplicate_review,
        "loans": loans_clean,
        "requests": requests_clean,
        "invoices": invoices_clean,
        "budgets": budgets_clean,
        "data_quality_log": data_quality_log,
    }

    for name, df in outputs.items():
        df.to_csv(proc_path / f"{name}.csv", index=False)

    return outputs


if __name__ == "__main__":
    results = run_cleaning_pipeline()
    for table_name, table_df in results.items():
        print(f"Processed {table_name}: {len(table_df)} rows")
