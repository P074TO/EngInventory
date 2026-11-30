"""Verify that authenticated borrowers can act only on their own records."""

import sqlite3
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from src.accounts_db import AccountDraft, create_first_admin, register_borrower
from src.db import ItemDraft, add_item, init_db
from src.loans_db import (
    LoanDraft,
    PickupDraft,
    borrow_item,
    list_active_loans,
    pick_up_waitlist_request,
    return_item,
)
from src.waitlist_db import WaitlistDraft, join_waitlist, list_ready_requests


class OwnershipTests(unittest.TestCase):
    """Exercise owner filtering and writes against disposable SQLite data."""

    def setUp(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory()))
        self.db = root / "inventory.db"
        init_db(self.db)
        password = "sample ownership passphrase"
        self.admin = create_first_admin(
            self.db,
            login_name="admin",
            display_name="Admin",
            password=password,
        )
        self.student = register_borrower(
            self.db,
            self.admin,
            AccountDraft("s", "Student", "Student", "001"),
            password,
        )
        self.faculty = register_borrower(
            self.db,
            self.admin,
            AccountDraft("f", "Faculty", "Faculty", "002"),
            password,
        )
        self.item = add_item(
            self.db,
            ItemDraft(
                "Meter",
                "Test",
                "Lab",
                "X1",
                "M1",
                "Good",
                "A1",
                1,
                date(2026, 11, 26),
            ),
        )
        self.due = date(2026, 12, 2)
        self.loan = LoanDraft(
            self.item, "002", "Somebody else", "Lab", "Faculty", self.due
        )

    def test_logged_in_identity_controls_borrow_and_return(self) -> None:
        loan_id = borrow_item(self.db, self.loan, actor=self.student)
        owned = list_active_loans(
            self.db, owner_account_id=self.student.account_id
        )
        self.assertEqual(
            [
                (row["loan_id"], row["borrower_id"], row["borrower_name"])
                for row in owned
            ],
            [(loan_id, "001", "Student")],
        )
        self.assertEqual(
            list_active_loans(
                self.db, owner_account_id=self.faculty.account_id
            ),
            [],
        )
        with self.assertRaisesRegex(ValueError, "Active loan not found"):
            return_item(self.db, loan_id, "Good", actor=self.faculty)
        return_item(self.db, loan_id, "Good", actor=self.student)
        loan_id = borrow_item(self.db, self.loan, actor=self.admin)
        self.assertEqual(
            list_active_loans(
                self.db, owner_account_id=self.faculty.account_id
            )[0]["loan_id"],
            loan_id,
        )

    def test_pickup_requires_the_request_owner_and_transfers_ownership(
        self,
    ) -> None:
        loan_id = borrow_item(self.db, self.loan, actor=self.student)
        request = join_waitlist(
            self.db,
            WaitlistDraft(self.item, "001", "Wrong person", "Student"),
            actor=self.faculty,
        )
        return_item(self.db, loan_id, "Good", actor=self.student)
        self.assertEqual(
            list_ready_requests(
                self.db, self.item, owner_account_id=self.student.account_id
            ),
            [],
        )
        ready = list_ready_requests(
            self.db, self.item, owner_account_id=self.faculty.account_id
        )
        self.assertEqual(
            [(row["request_id"], row["borrower_name"]) for row in ready],
            [(request, "Faculty")],
        )
        pickup = PickupDraft(request, "002", "Lab", self.due)
        with self.assertRaisesRegex(ValueError, "no longer ready"):
            pick_up_waitlist_request(self.db, pickup, actor=self.student)
        picked_up = pick_up_waitlist_request(
            self.db, pickup, actor=self.faculty
        )
        self.assertEqual(
            list_active_loans(
                self.db, owner_account_id=self.faculty.account_id
            )[0]["loan_id"],
            picked_up,
        )
        return_item(self.db, picked_up, "Good", actor=self.faculty)

    def test_pre_login_loan_is_not_claimed_by_matching_school_id(self) -> None:
        loan_id = borrow_item(self.db, self.loan, actor=self.admin)
        with closing(sqlite3.connect(self.db)) as connection:
            connection.execute(
                "ALTER TABLE loans DROP COLUMN owner_account_id"
            )
            connection.execute(
                "ALTER TABLE waitlist_requests DROP COLUMN owner_account_id"
            )
            connection.commit()
        init_db(self.db)
        self.assertEqual(
            list_active_loans(
                self.db, owner_account_id=self.faculty.account_id
            ),
            [],
        )
        with self.assertRaisesRegex(ValueError, "Active loan not found"):
            return_item(self.db, loan_id, "Good", actor=self.faculty)
        return_item(self.db, loan_id, "Good", actor=self.admin)
