"""Generate reproducible realistic raw CSV datasets for the library analytics tool."""

from __future__ import annotations

import os
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

SEED = 42
BRANCHES = ["Central", "North", "East"]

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

CATEGORY_VARIANTS: Dict[str, List[str]] = {
    "Fiction": ["Fiction", "Fiction ", "fiction", "FICTION", "General Fiction"],
    "Science Fiction": ["Science Fiction", "Sci-Fi", "SciFi", "sci-fi", "Science-Fiction"],
    "Children": ["Children", "Kids", "Childrens", "Children's", "kids "],
    "History": ["History", "history", "History & Heritage", "World History"],
    "Science & Technology": ["Science & Technology", "Sci & Tech", "Science", "Technology", "Tech"],
    "Biography": ["Biography", "Biographies", "Memoir", "biography "],
    "Self-Help": ["Self-Help", "Self Help", "self-help", "Personal Development"],
    "Reference": ["Reference", "reference", "Ref", "Reference Books"],
}

VENDOR_VARIANTS: Dict[str, List[str]] = {
    "Ingram Books": [
        "Ingram Books",
        "INGRAM BOOKS Ltd.",
        "ingram books ",
        "Ingram Books Pvt. Ltd.",
        "Ingram Books India",
    ],
    "Penguin Random House India": [
        "Penguin Random House India",
        "PENGUIN RANDOM HOUSE",
        "penguin random house pvt ltd",
        "Penguin Random House India Ltd.",
    ],
    "HarperCollins India": [
        "HarperCollins India",
        "HARPERCOLLINS INDIA LTD",
        "harpercollins  india",
        "HarperCollins Pvt Ltd",
    ],
    "Scholastic India": [
        "Scholastic India",
        "SCHOLASTIC INDIA PVT. LTD.",
        "scholastic india ",
        "Scholastic Ltd.",
    ],
}

# Realistic book titles and authors grouped by category
TITLE_POOL: Dict[str, List[Tuple[str, str, int]]] = {
    "Fiction": [
        ("The God of Small Things", "Arundhati Roy", 1997),
        ("A Fine Balance", "Rohinton Mistry", 1995),
        ("The White Tiger", "Aravind Adiga", 2008),
        ("Midnight's Children", "Salman Rushdie", 1981),
        ("The Shadow Lines", "Amitav Ghosh", 1988),
        ("Train to Pakistan", "Khushwant Singh", 1956),
        ("The Guide", "R.K. Narayan", 1958),
        ("Malgudi Days", "R.K. Narayan", 1943),
        ("A Suitable Boy", "Vikram Seth", 1993),
        ("Tomb of Sand", "Geetanjali Shree", 2018),
        ("The Palace of Illusions", "Chitra Banerjee Divakaruni", 2008),
        ("The Forest of Enchantments", "Chitra Banerjee Divakaruni", 2019),
        ("Ghachar Ghochar", "Vivek Shanbhag", 2013),
        ("Pachinko", "Min Jin Lee", 2017),
        ("The Kite Runner", "Khaled Hosseini", 2003),
        ("A Thousand Splendid Suns", "Khaled Hosseini", 2007),
        ("The Silent Patient", "Alex Michaelides", 2019),
        ("Where the Crawdads Sing", "Delia Owens", 2018),
        ("All the Light We Cannot See", "Anthony Doerr", 2014),
        ("The Midnight Library", "Matt Haig", 2020),
    ],
    "Science Fiction": [
        ("Dune", "Frank Herbert", 1965),
        ("Foundation", "Isaac Asimov", 1951),
        ("Project Hail Mary", "Andy Weir", 2021),
        ("The Martian", "Andy Weir", 2011),
        ("Three-Body Problem", "Cixin Liu", 2008),
        ("The Dark Forest", "Cixin Liu", 2008),
        ("Neuromancer", "William Gibson", 1984),
        ("Snow Crash", "Neal Stephenson", 1992),
        ("The Left Hand of Darkness", "Ursula K. Le Guin", 1969),
        ("Ender's Game", "Orson Scott Card", 1985),
        ("Children of Time", "Adrian Tchaikovsky", 2015),
        ("Hyperion", "Dan Simmons", 1989),
        ("Brave New World", "Aldous Huxley", 1932),
        ("1984", "George Orwell", 1949),
        ("The Gollancz Book of South Asian Science Fiction", "Tarun K. Saint", 2019),
    ],
    "Children": [
        ("Grandma's Bag of Stories", "Sudha Murty", 2012),
        ("The Magic Drum", "Sudha Murty", 2006),
        ("Matilda", "Roald Dahl", 1988),
        ("Charlie and the Chocolate Factory", "Roald Dahl", 1964),
        ("Charlotte's Web", "E.B. White", 1952),
        ("The Jungle Book", "Rudyard Kipling", 1894),
        ("Harry Potter and the Philosopher's Stone", "J.K. Rowling", 1997),
        ("Percy Jackson and the Lightning Thief", "Rick Riordan", 2005),
        ("The Blue Umbrella", "Ruskin Bond", 1974),
        ("Rusty Runs Away", "Ruskin Bond", 1993),
        ("Swami and Friends", "R.K. Narayan", 1935),
        ("Wonder", "R.J. Palacio", 2012),
        ("The Wild Robot", "Peter Brown", 2016),
        ("Amma Tell Me About Diwali", "Bhakti Mathur", 2013),
        ("Diary of a Wimpy Kid", "Jeff Kinney", 2007),
    ],
    "History": [
        ("India After Gandhi", "Ramachandra Guha", 2007),
        ("The Discovery of India", "Jawaharlal Nehru", 1946),
        ("Sapiens", "Yuval Noah Harari", 2011),
        ("The Anarchy", "William Dalrymple", 2019),
        ("Early Indians", "Tony Joseph", 2018),
        ("Freedom at Midnight", "Larry Collins", 1975),
        ("The Argumentative Indian", "Amartya Sen", 2005),
        ("Guns, Germs, and Steel", "Jared Diamond", 1997),
        ("The Silk Roads", "Peter Frankopan", 2015),
        ("A History of Ancient and Early Medieval India", "Upinder Singh", 2008),
        ("Lords of the Deccan", "Anirudh Kanisetti", 2022),
        ("Courting India", "Nandini Das", 2023),
        ("The Rise and Fall of the Third Reich", "William L. Shirer", 1960),
        ("SPQR", "Mary Beard", 2015),
        ("Incarnations", "Sunil Khilnani", 2016),
    ],
    "Science & Technology": [
        ("A Brief History of Time", "Stephen Hawking", 1988),
        ("Cosmos", "Carl Sagan", 1980),
        ("The Gene", "Siddhartha Mukherjee", 2016),
        ("The Emperor of All Maladies", "Siddhartha Mukherjee", 2010),
        ("Thinking, Fast and Slow", "Daniel Kahneman", 2011),
        ("Designing Data-Intensive Applications", "Martin Kleppmann", 2017),
        ("Python for Data Analysis", "Wes McKinney", 2012),
        ("Clean Code", "Robert C. Martin", 2008),
        ("The Pragmatic Programmer", "David Thomas", 1999),
        ("Astrophysics for People in a Hurry", "Neil deGrasse Tyson", 2017),
        ("The Selfish Gene", "Richard Dawkins", 1976),
        ("Life 3.0", "Max Tegmark", 2017),
        ("The Innovators", "Walter Isaacson", 2014),
        ("Introduction to Algorithms", "Thomas H. Cormen", 1990),
        ("Brief Answers to the Big Questions", "Stephen Hawking", 2018),
    ],
    "Biography": [
        ("Wings of Fire", "A.P.J. Abdul Kalam", 1999),
        ("The Story of My Experiments with Truth", "M.K. Gandhi", 1927),
        ("Steve Jobs", "Walter Isaacson", 2011),
        ("Becoming", "Michelle Obama", 2018),
        ("Educated", "Tara Westover", 2018),
        ("When Breath Becomes Air", "Paul Kalanithi", 2016),
        ("Playing It My Way", "Sachin Tendulkar", 2014),
        ("Open", "Andre Agassi", 2009),
        ("Einstein: His Life and Universe", "Walter Isaacson", 2007),
        ("Long Walk to Freedom", "Nelson Mandela", 1994),
        ("I Am Malala", "Malala Yousafzai", 2013),
        ("Leonardo da Vinci", "Walter Isaacson", 2017),
        ("Shoe Dog", "Phil Knight", 2016),
        ("Unbreakable", "Mary Kom", 2013),
    ],
    "Self-Help": [
        ("Atomic Habits", "James Clear", 2018),
        ("The Psychology of Money", "Morgan Housel", 2020),
        ("Deep Work", "Cal Newport", 2016),
        ("Ikigai", "Hector Garcia", 2016),
        ("The 7 Habits of Highly Effective People", "Stephen R. Covey", 1989),
        ("Man's Search for Meaning", "Viktor E. Frankl", 1946),
        ("Mindset", "Carol S. Dweck", 2006),
        ("How to Win Friends and Influence People", "Dale Carnegie", 1936),
        ("Can't Hurt Me", "David Goggins", 2018),
        ("The Almanack of Naval Ravikant", "Eric Jorgenson", 2020),
        ("Grit", "Angela Duckworth", 2016),
        ("Essentialism", "Greg McKeown", 2014),
        ("Make Time", "Jake Knapp", 2018),
        ("Digital Minimalism", "Cal Newport", 2019),
    ],
    "Reference": [
        ("Oxford English Dictionary Concise", "Oxford University Press", 2011),
        ("Manorama Yearbook 2025", "Malayala Manorama", 2025),
        ("Indian Polity", "M. Laxmikanth", 2023),
        ("Indian Economy", "Ramesh Singh", 2024),
        ("Atlas of World History", "DK Publishing", 2018),
        ("Certificate Physical and Human Geography", "Goh Cheng Leong", 1995),
        ("Roget's International Thesaurus", "Barbara Ann Kipfer", 2010),
        ("The Chicago Manual of Style", "University of Chicago Press", 2017),
        ("Gray's Anatomy for Students", "Richard L. Drake", 2019),
        ("CRC Handbook of Chemistry and Physics", "John R. Rumble", 2020),
        ("Collins World Atlas", "Collins", 2021),
        ("India 2025 Reference Annual", "Publications Division", 2025),
    ],
}

# New candidate titles requested by patrons that are NOT currently in the catalogue
UNHELD_REQUEST_TITLES: List[Tuple[str, str, str, int]] = [
    ("Nexus", "Yuval Noah Harari", "History", 599),
    ("Co-Intelligence", "Ethan Mollick", "Science & Technology", 549),
    ("The Anxious Generation", "Jonathan Haidt", "Self-Help", 625),
    ("Orbital", "Samantha Harvey", "Fiction", 499),
    ("Knife", "Salman Rushdie", "Biography", 575),
    ("Children of Memory", "Adrian Tchaikovsky", "Science Fiction", 520),
    ("The Golden Road", "William Dalrymple", "History", 799),
    ("Supremacy", "Parmy Olson", "Science & Technology", 650),
    ("The Wild Robot Protects", "Peter Brown", "Children", 399),
    ("Slow Productivity", "Cal Newport", "Self-Help", 499),
]


def _compute_isbn13_check_digit(first12: str) -> str:
    """Return the valid ISBN-13 check digit for a 12-digit numeric prefix."""
    total = sum(int(d) * (1 if idx % 2 == 0 else 3) for idx, d in enumerate(first12))
    return str((10 - (total % 10)) % 10)


def _isbn13_to_isbn10(isbn13: str) -> str:
    """Convert a 978-prefixed ISBN-13 to a valid ISBN-10."""
    core9 = isbn13[3:12]
    total = sum((10 - idx) * int(d) for idx, d in enumerate(core9))
    rem = total % 11
    check = (11 - rem) % 11
    check_char = "X" if check == 10 else str(check)
    return core9 + check_char


def _format_hyphenated_isbn13(isbn13: str) -> str:
    """Format a 13-digit ISBN with realistic hyphens."""
    return f"{isbn13[:3]}-{isbn13[3]}-{isbn13[4:6]}-{isbn13[6:12]}-{isbn13[12]}"


def _format_hyphenated_isbn10(isbn10: str) -> str:
    """Format a 10-character ISBN with hyphens."""
    return f"{isbn10[0]}-{isbn10[1:3]}-{isbn10[3:9]}-{isbn10[9]}"


def _generate_isbn13(index: int, rng: random.Random) -> str:
    """Generate a deterministic, mathematically valid 978-prefixed ISBN-13."""
    publisher = rng.randint(10, 89)
    book_num = 100000 + index * 137 + rng.randint(0, 50)
    first12 = f"978{rng.choice([0, 1, 8, 9])}{publisher:02d}{book_num:06d}"[:12]
    return first12 + _compute_isbn13_check_digit(first12)


def generate_all_datasets(output_dir: Path | str | None = None) -> Dict[str, Path]:
    """Generate all 5 raw CSV files with realistic data anomalies and return file paths."""
    rng = random.Random(SEED)
    base_dir = Path(output_dir) if output_dir else Path(__file__).resolve().parents[1] / "data" / "raw"
    base_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build ~120 distinct canonical titles with metadata and demand profiles
    master_books: List[Dict] = []
    idx = 0
    for category, entries in TITLE_POOL.items():
        for title, author, pub_year in entries:
            isbn13 = _generate_isbn13(idx, rng)
            # Assign demand profile: ~22% high_demand, ~58% balanced, ~20% surplus
            roll = rng.random()
            if roll < 0.22:
                profile = "high_demand"
            elif roll < 0.80:
                profile = "balanced"
            else:
                profile = "surplus"

            unit_price = rng.randrange(250, 950, 25)
            master_books.append(
                {
                    "master_idx": idx,
                    "isbn13": isbn13,
                    "title": title,
                    "author": author,
                    "category": category,
                    "pub_year": pub_year,
                    "profile": profile,
                    "unit_price": unit_price,
                }
            )
            idx += 1

    # 2. Create catalogue.csv (~180 records over ~120 distinct titles)
    catalogue_rows: List[Dict] = []
    record_counter = 1

    # Primary records for all 120 distinct titles
    for book in master_books:
        branch = rng.choice(BRANCHES)
        if book["profile"] == "high_demand":
            copies = rng.choice([1, 1, 2])
        elif book["profile"] == "balanced":
            copies = rng.randint(2, 4)
        else:
            copies = rng.randint(5, 8)

        raw_cat = rng.choice(CATEGORY_VARIANTS[book["category"]])
        # Vary ISBN representation on ~40% of primary records too
        isbn_fmt_roll = rng.random()
        if isbn_fmt_roll < 0.20:
            raw_isbn = _format_hyphenated_isbn13(book["isbn13"])
        elif isbn_fmt_roll < 0.35:
            raw_isbn = _isbn13_to_isbn10(book["isbn13"])
        elif isbn_fmt_roll < 0.42:
            raw_isbn = _format_hyphenated_isbn10(_isbn13_to_isbn10(book["isbn13"]))
        else:
            raw_isbn = book["isbn13"]

        catalogue_rows.append(
            {
                "record_id": f"CAT-{record_counter:04d}",
                "isbn": raw_isbn,
                "title": book["title"],
                "author": book["author"],
                "category": raw_cat,
                "branch": branch,
                "copies": copies,
                "publication_year": book["pub_year"],
                "_master_idx": book["master_idx"],
                "_profile": book["profile"],
            }
        )
        record_counter += 1

    # Add ~60 duplicate / multi-branch catalogue records across ~45 titles
    dup_candidates = rng.sample(master_books, k=48)
    for idx_dup, book in enumerate(dup_candidates):
        extra_count = 2 if idx_dup < 12 else 1
        for k in range(extra_count):
            branch = rng.choice(BRANCHES)
            if book["profile"] == "high_demand":
                copies = 1
            elif book["profile"] == "balanced":
                copies = rng.randint(1, 3)
            else:
                copies = rng.randint(2, 5)

            # Deliberately inject duplicate data issues
            issue_roll = (idx_dup + k) % 5
            raw_title = book["title"]
            if issue_roll == 0:
                # Hyphenated ISBN-13 + different category variant
                raw_isbn = _format_hyphenated_isbn13(book["isbn13"])
            elif issue_roll == 1:
                # ISBN-10 variant + uppercase title
                raw_isbn = _isbn13_to_isbn10(book["isbn13"])
                raw_title = book["title"].upper()
            elif issue_roll == 2:
                # Blank ISBN + lowercase title (forces title+author matching)
                raw_isbn = "" if k % 2 == 0 else "   "
                raw_title = book["title"].lower()
            elif issue_roll == 3:
                # Hyphenated ISBN-10
                raw_isbn = _format_hyphenated_isbn10(_isbn13_to_isbn10(book["isbn13"]))
            else:
                # Plain ISBN-13 with title case whitespace
                raw_isbn = book["isbn13"]
                raw_title = f" {book['title']} "

            raw_cat = rng.choice(CATEGORY_VARIANTS[book["category"]])
            catalogue_rows.append(
                {
                    "record_id": f"CAT-{record_counter:04d}",
                    "isbn": raw_isbn,
                    "title": raw_title,
                    "author": book["author"],
                    "category": raw_cat,
                    "branch": branch,
                    "copies": copies,
                    "publication_year": book["pub_year"],
                    "_master_idx": book["master_idx"],
                    "_profile": book["profile"],
                }
            )
            record_counter += 1

    # Add 2 records with corrupted/invalid ISBN check digits that still match by title+author
    for corrupt_book in rng.sample(master_books, k=2):
        bad_isbn = corrupt_book["isbn13"][:-1] + str((int(corrupt_book["isbn13"][-1]) + 3) % 10)
        catalogue_rows.append(
            {
                "record_id": f"CAT-{record_counter:04d}",
                "isbn": bad_isbn,
                "title": corrupt_book["title"],
                "author": corrupt_book["author"],
                "category": rng.choice(CATEGORY_VARIANTS[corrupt_book["category"]]),
                "branch": rng.choice(BRANCHES),
                "copies": 1,
                "publication_year": corrupt_book["pub_year"],
                "_master_idx": corrupt_book["master_idx"],
                "_profile": corrupt_book["profile"],
            }
        )
        record_counter += 1

    rng.shuffle(catalogue_rows)
    cat_df_internal = pd.DataFrame(catalogue_rows)
    cat_df = cat_df_internal.drop(columns=["_master_idx", "_profile"])
    cat_path = base_dir / "catalogue.csv"
    cat_df.to_csv(cat_path, index=False)

    # 3. Create loans.csv (~5,000 rows from 2025-01-01 to 2026-06-30)
    # Build mapping from master_idx -> list of catalogue records
    records_by_master: Dict[int, List[Dict]] = {}
    for row in catalogue_rows:
        records_by_master.setdefault(row["_master_idx"], []).append(row)

    start_date = date(2025, 1, 1)
    end_date = date(2026, 6, 30)
    total_days = (end_date - start_date).days
    recent_start = date(2026, 4, 1)  # Last 3 months: 2026-04 to 2026-06
    prev_start = date(2026, 1, 1)    # Previous 3 months: 2026-01 to 2026-03

    loan_rows: List[Dict] = []
    loan_counter = 1

    for book in master_books:
        recs = records_by_master[book["master_idx"]]
        if book["profile"] == "high_demand":
            n_loans = rng.randint(60, 105)
        elif book["profile"] == "balanced":
            n_loans = rng.randint(25, 50)
        else:
            n_loans = rng.randint(1, 7)

        for _ in range(n_loans):
            rec = rng.choice(recs)
            # For high-demand books, bias recent 3 months upward so trend > 0
            if book["profile"] == "high_demand":
                p = rng.random()
                if p < 0.34:
                    # 2026-04-01 .. 2026-06-30
                    d = recent_start + timedelta(days=rng.randint(0, (end_date - recent_start).days))
                elif p < 0.54:
                    # 2026-01-01 .. 2026-03-31
                    d = prev_start + timedelta(days=rng.randint(0, (recent_start - prev_start).days - 1))
                else:
                    d = start_date + timedelta(days=rng.randint(0, (prev_start - start_date).days - 1))
            elif book["profile"] == "surplus":
                # Surplus books have fewer recent loans
                d = start_date + timedelta(days=rng.randint(0, int(total_days * 0.75)))
            else:
                d = start_date + timedelta(days=rng.randint(0, total_days))

            loan_rows.append(
                {
                    "loan_id": f"LN-{loan_counter:05d}",
                    "record_id": rec["record_id"],
                    "branch": rec["branch"],
                    "loan_date": d.isoformat(),
                }
            )
            loan_counter += 1

    rng.shuffle(loan_rows)
    loans_df = pd.DataFrame(loan_rows)
    loans_path = base_dir / "loans.csv"
    loans_df.to_csv(loans_path, index=False)

    # 4. Create purchase_requests.csv (~80 rows)
    request_rows: List[Dict] = []
    req_counter = 1
    high_demand_books = [b for b in master_books if b["profile"] == "high_demand"]
    other_books = [b for b in master_books if b["profile"] != "high_demand"]

    # ~60 requests for books currently in the catalogue (heavily weighted toward high_demand)
    for i in range(60):
        book = rng.choice(high_demand_books) if i < 45 else rng.choice(other_books)
        isbn_roll = rng.random()
        if isbn_roll < 0.25:
            req_isbn = _isbn13_to_isbn10(book["isbn13"])
        elif isbn_roll < 0.50:
            req_isbn = _format_hyphenated_isbn13(book["isbn13"])
        elif isbn_roll < 0.65:
            req_isbn = ""  # blank ISBN; relies on title matching
        else:
            req_isbn = book["isbn13"]

        req_title = book["title"].upper() if i % 7 == 0 else book["title"]
        status = rng.choices(["Open", "Approved", "Fulfilled", "Rejected"], weights=[0.72, 0.12, 0.10, 0.06])[0]
        req_date = date(2025, 6, 1) + timedelta(days=rng.randint(0, 390))

        request_rows.append(
            {
                "request_id": f"REQ-{req_counter:04d}",
                "isbn": req_isbn,
                "title": req_title,
                "category": rng.choice(CATEGORY_VARIANTS[book["category"]]),
                "branch": rng.choice(BRANCHES),
                "request_date": req_date.isoformat(),
                "status": status,
                "est_price": book["unit_price"],
            }
        )
        req_counter += 1

    # ~20 requests for titles NOT held in the catalogue (2 requests per unheld title)
    for u_idx, (u_title, _u_author, u_cat, u_price) in enumerate(UNHELD_REQUEST_TITLES):
        u_isbn = _generate_isbn13(500 + u_idx, rng)
        for rep in range(2):
            req_date = date(2026, 1, 15) + timedelta(days=rng.randint(0, 160))
            request_rows.append(
                {
                    "request_id": f"REQ-{req_counter:04d}",
                    "isbn": _format_hyphenated_isbn13(u_isbn) if rep == 0 else _isbn13_to_isbn10(u_isbn),
                    "title": u_title,
                    "category": rng.choice(CATEGORY_VARIANTS[u_cat]),
                    "branch": rng.choice(BRANCHES),
                    "request_date": req_date.isoformat(),
                    "status": "Open" if rep == 0 or u_idx < 7 else "Approved",
                    "est_price": u_price,
                }
            )
            req_counter += 1

    rng.shuffle(request_rows)
    requests_df = pd.DataFrame(request_rows)
    requests_path = base_dir / "purchase_requests.csv"
    requests_df.to_csv(requests_path, index=False)

    # 5. Create invoices.csv (~125 rows with realistic anomalies)
    invoice_rows: List[Dict] = []
    inv_counter = 1
    canonical_vendors = list(VENDOR_VARIANTS.keys())

    # Generate 118 base invoice records across books, weighted so some categories overspend
    for i in range(118):
        # Bias Fiction & Science & Technology slightly higher to showcase overspend
        if i < 24:
            pool = [b for b in master_books if b["category"] in ("Fiction", "Science & Technology")]
            book = rng.choice(pool)
        else:
            book = rng.choice(master_books)

        vendor_canon = rng.choice(canonical_vendors)
        vendor_raw = rng.choice(VENDOR_VARIANTS[vendor_canon])

        # Vary vendor unit price slightly around book's unit price
        vendor_mult = {
            "Ingram Books": 1.05,
            "Penguin Random House India": 0.95,
            "HarperCollins India": 1.00,
            "Scholastic India": 0.92,
        }[vendor_canon]
        unit_price = round(book["unit_price"] * vendor_mult / 5) * 5
        qty = rng.randint(2, 10)
        amount = float(qty * unit_price)

        # Format ISBN with variants
        if i % 4 == 0:
            inv_isbn = _isbn13_to_isbn10(book["isbn13"])
        elif i % 4 == 1:
            inv_isbn = _format_hyphenated_isbn13(book["isbn13"])
        else:
            inv_isbn = book["isbn13"]

        raw_cat = rng.choice(CATEGORY_VARIANTS[book["category"]])
        inv_date = date(2025, 2, 1) + timedelta(days=rng.randint(0, 500))

        # Inject anomalies:
        # - ~14% missing amount (recoverable via qty * unit_price)
        # - ~4% missing both amount and unit_price (unrecoverable -> needs_review)
        # - ~15% missing category (recoverable via catalogue ISBN)
        # - ~3% negative or zero qty (unrecoverable -> needs_review)
        out_qty: int = qty
        out_unit_price: float | str = float(unit_price)
        out_amount: float | str = amount
        out_cat: str = raw_cat

        if i in {3, 18, 42, 77, 104}:
            # Missing both amount and unit_price -> unrecoverable
            out_amount = ""
            out_unit_price = ""
        elif i in {7, 14, 21, 29, 36, 48, 55, 63, 71, 82, 91, 99, 108, 113}:
            # Missing amount only -> recoverable
            out_amount = ""
        if i in {12, 51, 88}:
            # Zero or negative qty -> unrecoverable
            out_qty = 0 if i == 12 else -rng.randint(1, 3)
        if i % 7 == 2:
            # ~15% missing category
            out_cat = "" if i % 14 == 2 else "   "

        # 1 unrecoverable row with bad ISBN and missing category
        if i == 115:
            inv_isbn = "9780000000000"  # invalid check digit
            out_cat = ""

        invoice_rows.append(
            {
                "invoice_no": f"INV-{2025000 + inv_counter}",
                "vendor": vendor_raw,
                "isbn": inv_isbn,
                "title": book["title"],
                "qty": out_qty,
                "unit_price": out_unit_price,
                "amount": out_amount,
                "category": out_cat,
                "invoice_date": inv_date.isoformat(),
            }
        )
        inv_counter += 1

    # Add 6 exact duplicate invoice rows
    for dup_row in rng.sample(invoice_rows[:80], k=6):
        invoice_rows.append(dict(dup_row))

    rng.shuffle(invoice_rows)
    invoices_df = pd.DataFrame(invoice_rows)
    invoices_path = base_dir / "invoices.csv"
    invoices_df.to_csv(invoices_path, index=False)

    # 6. Create budgets.csv (8 categories, annual allocation in INR)
    # Calibrate so Fiction & Science & Technology are slightly over/near budget,
    # while others have realistic remaining budget for greedy acquisition funding.
    budget_map = {
        "Fiction": 72000,
        "Science Fiction": 68000,
        "Children": 64000,
        "History": 45000,
        "Science & Technology": 62000,
        "Biography": 52000,
        "Self-Help": 34000,
        "Reference": 40000,
    }
    budget_rows = [
        {"category": cat, "fiscal_year": "2025-26", "allocated_amount": amt}
        for cat, amt in budget_map.items()
    ]
    budgets_df = pd.DataFrame(budget_rows)
    budgets_path = base_dir / "budgets.csv"
    budgets_df.to_csv(budgets_path, index=False)

    return {
        "catalogue": cat_path,
        "loans": loans_path,
        "purchase_requests": requests_path,
        "invoices": invoices_path,
        "budgets": budgets_path,
    }


if __name__ == "__main__":
    paths = generate_all_datasets()
    for name, path in paths.items():
        df = pd.read_csv(path)
        print(f"Generated {name}: {len(df)} rows -> {path}")
