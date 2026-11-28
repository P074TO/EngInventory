"""Verify persistent waitlist order and the stock rule for joining."""

import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from src.db import ItemDraft, LoanDraft, add_item, borrow_item, init_db
from src.loans_db import list_active_loans
from src.waitlist_db import WaitlistDraft, join_waitlist, load_waitlist


class WaitlistStorageTests(unittest.TestCase):
    """Exercise waitlist writes and queue loading with disposable data."""

    def setUp(self) -> None:
        folder = self.enterContext(TemporaryDirectory())
        self.db_path = Path(folder) / "inventory.db"
        init_db(self.db_path)
        self.equipment = ItemDraft(
            name="Multimeter",
            category="Measurement",
            manufacturer="Demo",
            model="DM-100",
            serial_no="DEMO-001",
            condition="Good",
            storage_location="Cabinet A",
            quantity=1,
            date_acquired=date(2026, 11, 22),
        )
        self.item_id = add_item(self.db_path, self.equipment)
        self.request = WaitlistDraft(
            item_id=self.item_id,
            borrower_id=" 00123 ",
            borrower_name=" First Waiter ",
            borrower_role=" Student ",
        )

    def borrow_last_unit(self) -> int:
        """Create the active loan that makes the fixture unavailable."""
        return borrow_item(
            self.db_path,
            LoanDraft(
                item_id=self.item_id,
                borrower_id="00001",
                borrower_name="Current Borrower",
                borrower_role="Student",
                purpose="Lab",
                due_date=date(2026, 11, 30),
            ),
        )

    def test_queue_is_per_item_and_survives_reopening(self) -> None:
        self.borrow_last_unit()
        other_item_id = add_item(
            self.db_path,
            replace(
                self.equipment,
                name="Caliper",
                serial_no="DEMO-002",
                quantity=0,
            ),
        )
        first_id = join_waitlist(self.db_path, self.request)
        other_id = join_waitlist(
            self.db_path, replace(self.request, item_id=other_item_id)
        )
        second_id = join_waitlist(
            self.db_path,
            replace(
                self.request,
                borrower_id="00234",
                borrower_name="Second Waiter",
                borrower_role="Faculty",
            ),
        )

        init_db(self.db_path)

        waitlist = load_waitlist(self.db_path, self.item_id)
        self.assertEqual(waitlist.front()["request_id"], first_id)
        first = waitlist.dequeue()
        self.assertEqual(first["borrower_id"], "00123")
        self.assertEqual(first["borrower_name"], "First Waiter")
        self.assertEqual(first["borrower_role"], "Student")
        self.assertIsNotNone(first["requested_at"])
        self.assertEqual(waitlist.dequeue()["request_id"], second_id)
        self.assertTrue(waitlist.is_empty())

        other_waitlist = load_waitlist(self.db_path, other_item_id)
        self.assertEqual(other_waitlist.dequeue()["request_id"], other_id)
        self.assertTrue(other_waitlist.is_empty())
        self.assertEqual(
            load_waitlist(self.db_path, self.item_id).front()["request_id"],
            first_id,
        )

    def test_join_rejects_an_available_or_missing_item(self) -> None:
        with self.assertRaisesRegex(ValueError, "available to borrow"):
            join_waitlist(self.db_path, self.request)

        missing_id = self.item_id + 1
        with self.assertRaisesRegex(ValueError, "Item not found"):
            join_waitlist(
                self.db_path, replace(self.request, item_id=missing_id)
            )

        self.assertTrue(load_waitlist(self.db_path, self.item_id).is_empty())
        self.assertTrue(load_waitlist(self.db_path, missing_id).is_empty())

    def test_join_rejects_invalid_borrower_details(self) -> None:
        self.borrow_last_unit()
        invalid_requests = (
            (replace(self.request, borrower_id=" "), "Borrower id"),
            (replace(self.request, borrower_name=" "), "Borrower name"),
            (replace(self.request, borrower_role="Visitor"), "Borrower role"),
        )
        for draft, message in invalid_requests:
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(ValueError, message),
            ):
                join_waitlist(self.db_path, draft)

        self.assertTrue(load_waitlist(self.db_path, self.item_id).is_empty())

    def test_initialization_adds_waitlist_to_an_existing_database(
        self,
    ) -> None:
        loan_id = self.borrow_last_unit()
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("DROP TABLE waitlist_requests")
            connection.commit()

        init_db(self.db_path)

        request_id = join_waitlist(self.db_path, self.request)
        self.assertEqual(
            load_waitlist(self.db_path, self.item_id).front()["request_id"],
            request_id,
        )
        self.assertEqual(
            [loan["loan_id"] for loan in list_active_loans(self.db_path)],
            [loan_id],
        )
