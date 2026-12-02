"""Unit tests for cleaning, deduplication, invoice repair, formatting, and SQL safety."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.analytics import format_inr
from src.clean import (
    deduplicate_catalogue,
    normalise_isbn,
    repair_invoices,
    standardise_category,
    standardise_vendor,
)
from src.db import build_database, execute_user_select


class TestNormaliseIsbn:
    """Tests for ISBN-10/ISBN-13 normalisation and check-digit validation."""

    def test_valid_isbn13_plain_and_hyphenated(self) -> None:
        assert normalise_isbn("9780143127741") == "9780143127741"
        assert normalise_isbn("978-0-14-312774-1") == "9780143127741"
        assert normalise_isbn(" 978 0 14 312774 1 ") == "9780143127741"

    def test_valid_isbn10_to_isbn13_conversion(self) -> None:
        # 0-306-40615-2 -> 9780306406157
        assert normalise_isbn("0306406152") == "9780306406157"
        assert normalise_isbn("0-306-40615-2") == "9780306406157"
        # ISBN-10 ending with 'X': 0-8044-2957-X -> 9780804429573
        assert normalise_isbn("0-8044-2957-X") == "9780804429573"
        assert normalise_isbn("080442957x") == "9780804429573"

    def test_invalid_check_digits_and_lengths(self) -> None:
        assert normalise_isbn("9780143127749") is None  # bad ISBN-13 check digit
        assert normalise_isbn("0306406153") is None     # bad ISBN-10 check digit
        assert normalise_isbn("12345") is None          # wrong length
        assert normalise_isbn("978014312774A") is None  # non-numeric char
        assert normalise_isbn("") is None
        assert normalise_isbn("   ") is None
        assert normalise_isbn(None) is None


class TestStandardiseCategoryAndVendor:
    """Tests for category and vendor canonicalisation."""

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("Sci-Fi", "Science Fiction"),
            ("Science Fiction", "Science Fiction"),
            ("SciFi", "Science Fiction"),
            ("Science-Fiction", "Science Fiction"),
            ("Fiction ", "Fiction"),
            ("fiction", "Fiction"),
            ("Kids", "Children"),
            ("Children", "Children"),
            ("Childrens", "Children"),
            ("Self Help", "Self-Help"),
            ("tech", "Science & Technology"),
        ],
    )
    def test_standardise_category(self, raw: str, expected: str) -> None:
        assert standardise_category(raw) == expected

    def test_standardise_category_missing(self) -> None:
        assert standardise_category("") is None
        assert standardise_category(None) is None

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("Ingram Books", "Ingram Books"),
            ("INGRAM BOOKS Ltd.", "Ingram Books"),
            ("ingram books ", "Ingram Books"),
            ("Ingram Books Pvt. Ltd.", "Ingram Books"),
            ("PENGUIN RANDOM HOUSE", "Penguin Random House India"),
            ("penguin random house pvt ltd", "Penguin Random House India"),
            ("HARPERCOLLINS INDIA LTD", "HarperCollins India"),
            ("HarperCollins Pvt Ltd", "HarperCollins India"),
            ("SCHOLASTIC INDIA PVT. LTD.", "Scholastic India"),
            ("Scholastic Ltd.", "Scholastic India"),
        ],
    )
    def test_standardise_vendor(self, raw: str, expected: str) -> None:
        assert standardise_vendor(raw) == expected


class TestCatalogueDeduplication:
    """Tests for grouping duplicate catalogue records across ISBN and title+author variants."""

    def test_deduplicates_isbn_variants_and_blank_isbn(self) -> None:
        raw_cat = pd.DataFrame(
            [
                {
                    "record_id": "CAT-1",
                    "isbn": "978-0-306-40615-7",
                    "title": "Sample Science Book",
                    "author": "Jane Doe",
                    "category": "Sci-Fi",
                    "branch": "Central",
                    "copies": 2,
                    "publication_year": 2020,
                },
                {
                    "record_id": "CAT-2",
                    "isbn": "0306406152",
                    "title": "SAMPLE SCIENCE BOOK",
                    "author": "Jane Doe",
                    "category": "SciFi",
                    "branch": "North",
                    "copies": 3,
                    "publication_year": 2020,
                },
                {
                    "record_id": "CAT-3",
                    "isbn": "",
                    "title": "sample science book",
                    "author": "Jane Doe",
                    "category": "Science Fiction",
                    "branch": "East",
                    "copies": 1,
                    "publication_year": 2020,
                },
                {
                    "record_id": "CAT-4",
                    "isbn": "9780143127741",
                    "title": "Unique History Book",
                    "author": "John Smith",
                    "category": "history",
                    "branch": "Central",
                    "copies": 4,
                    "publication_year": 2018,
                },
            ]
        )

        master, records, dup_review, _logs = deduplicate_catalogue(raw_cat)

        assert len(master) == 2
        assert len(records) == 4
        assert len(dup_review) == 1

        merged_sci = master[master["isbn13"] == "9780306406157"].iloc[0]
        assert merged_sci["total_copies"] == 6
        assert merged_sci["category"] == "Science Fiction"
        assert merged_sci["record_count"] == 3
        assert dup_review.iloc[0]["number_of_records"] == 3
        assert dup_review.iloc[0]["combined_copies"] == 6


class TestInvoiceRepair:
    """Tests for invoice deduplication, amount recovery, category lookup, and flagging."""

    def test_invoice_repair_and_needs_review_flags(self) -> None:
        master = pd.DataFrame(
            [
                {
                    "master_id": "M-0001",
                    "isbn13": "9780306406157",
                    "title": "Sample Science Book",
                    "author": "Jane Doe",
                    "category": "Science Fiction",
                    "total_copies": 6,
                    "publication_year": 2020,
                    "record_count": 3,
                    "branches": "Central, North",
                    "title_author_key": "sample science book||jane doe",
                }
            ]
        )

        raw_invoices = pd.DataFrame(
            [
                # Recoverable missing amount + missing category via ISBN-10
                {
                    "invoice_no": "INV-1",
                    "vendor": "INGRAM BOOKS Ltd.",
                    "isbn": "0-306-40615-2",
                    "title": "Sample Science Book",
                    "qty": 4,
                    "unit_price": 500,
                    "amount": "",
                    "category": "",
                    "invoice_date": "2025-05-01",
                },
                # Exact duplicate of INV-1 (must be dropped)
                {
                    "invoice_no": "INV-1",
                    "vendor": "INGRAM BOOKS Ltd.",
                    "isbn": "0-306-40615-2",
                    "title": "Sample Science Book",
                    "qty": 4,
                    "unit_price": 500,
                    "amount": "",
                    "category": "",
                    "invoice_date": "2025-05-01",
                },
                # Missing both amount & unit_price -> needs_review
                {
                    "invoice_no": "INV-2",
                    "vendor": "scholastic india ",
                    "isbn": "9780306406157",
                    "title": "Sample Science Book",
                    "qty": 2,
                    "unit_price": "",
                    "amount": "",
                    "category": "Sci-Fi",
                    "invoice_date": "2025-06-01",
                },
                # Negative quantity -> needs_review
                {
                    "invoice_no": "INV-3",
                    "vendor": "HarperCollins Pvt Ltd",
                    "isbn": "9780306406157",
                    "title": "Sample Science Book",
                    "qty": -2,
                    "unit_price": 400,
                    "amount": 800,
                    "category": "SciFi",
                    "invoice_date": "2025-06-15",
                },
            ]
        )

        cleaned, _logs = repair_invoices(raw_invoices, master)
        assert len(cleaned) == 3  # 1 duplicate dropped

        inv1 = cleaned[cleaned["invoice_no"] == "INV-1"].iloc[0]
        assert inv1["vendor"] == "Ingram Books"
        assert inv1["amount"] == 2000.0
        assert inv1["category"] == "Science Fiction"
        assert inv1["needs_review"] == 0

        inv2 = cleaned[cleaned["invoice_no"] == "INV-2"].iloc[0]
        assert inv2["needs_review"] == 1
        assert "Missing amount and unit_price" in inv2["review_reason"]

        inv3 = cleaned[cleaned["invoice_no"] == "INV-3"].iloc[0]
        assert inv3["needs_review"] == 1
        assert "Zero or negative quantity" in inv3["review_reason"]


class TestHelpersAndSqlSecurity:
    """Tests for Indian currency formatting and read-only SQL Explorer enforcement."""

    def test_format_inr(self) -> None:
        assert format_inr(123456) == "Rs 1,23,456"
        assert format_inr(3400) == "Rs 3,400"
        assert format_inr(-2500) == "-Rs 2,500"
        assert format_inr(500) == "Rs 500"

    def test_sql_explorer_blocks_mutations(self, tmp_path: Path) -> None:
        proc_dir = Path(__file__).resolve().parents[1] / "data" / "processed"
        test_db = tmp_path / "test_lib.db"
        build_database(processed_dir=proc_dir, db_path=test_db)

        df = execute_user_select("SELECT COUNT(*) AS n FROM master_catalogue;", db_path=test_db)
        assert int(df["n"].iloc[0]) > 0

        with pytest.raises(ValueError):
            execute_user_select("DROP TABLE master_catalogue;", db_path=test_db)

        with pytest.raises(ValueError):
            execute_user_select("SELECT * FROM budgets; DELETE FROM budgets;", db_path=test_db)

        with pytest.raises(ValueError):
            execute_user_select("INSERT INTO budgets VALUES ('X', '2025-26', 100);", db_path=test_db)
