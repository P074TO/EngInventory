"""Build the opt-in presentation database and its local demo accounts."""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from .accounts_db import (
    Account,
    AccountDraft,
    create_first_admin,
    register_borrower,
)
from .app_time import PHILIPPINE_TIME
from .db import LoanDraft, borrow_item, init_db, return_item
from .waitlist_db import WaitlistDraft, join_waitlist

# Public fixture credentials for the separate demo database.
DEMO_PASSWORD = "EngInventory demo only"


def create_presentation_database(db_path: Path) -> None:
    """Publish a complete 30-item demo database after all setup succeeds."""
    with TemporaryDirectory(dir=db_path.parent) as folder:
        staged = Path(folder) / db_path.name
        init_db(staged)
        with closing(sqlite3.connect(staged)) as connection:
            seed_sql = Path(__file__).with_name("demo_seed.sql")
            connection.executescript(seed_sql.read_text(encoding="utf-8"))

        admin = create_first_admin(
            staged,
            login_name="demo-admin",
            display_name="Demo Administrator",
            password=DEMO_PASSWORD,
        )
        student = register_borrower(
            staged,
            admin,
            AccountDraft("demo-student", "Demo Student", "Student", "001001"),
            DEMO_PASSWORD,
        )
        faculty = register_borrower(
            staged,
            admin,
            AccountDraft("demo-faculty", "Demo Faculty", "Faculty", "002001"),
            DEMO_PASSWORD,
        )
        today = datetime.now(PHILIPPINE_TIME).date()

        def borrow(item_id: int, account: Account, days: int) -> int:
            return borrow_item(
                staged,
                LoanDraft(
                    item_id,
                    account.school_id or "",
                    account.display_name,
                    "Lab demonstration",
                    account.role,
                    today + timedelta(days=days),
                ),
                actor=account,
            )

        loan_id = borrow(1, faculty, 3)
        join_waitlist(
            staged,
            WaitlistDraft(
                1, student.school_id or "", student.display_name, "Student"
            ),
            actor=student,
        )
        return_item(staged, loan_id, "Good", actor=faculty)
        borrow(2, student, -2)
        borrow(3, faculty, 2)
        return_item(staged, borrow(5, student, 1), "Good", actor=student)
        return_item(staged, borrow(5, faculty, 1), "Damaged", actor=faculty)
        staged.replace(db_path)
