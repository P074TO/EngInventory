"""Verify that return reversal keeps loan, stock, and queue state consistent."""

import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from src.db import ItemDraft, add_item, get_item, init_db
from src.loans_db import (
    LoanDraft,
    PickupDraft,
    borrow_item,
    list_active_loans,
    pick_up_waitlist_request,
    return_item,
    undo_return,
)
from src.waitlist_db import (
    WaitlistDraft,
    join_waitlist,
    list_ready_requests,
    load_waitlist,
)


class UndoStorageTests(unittest.TestCase):
    """Use real loan and waitlist mutations against a temporary database."""

    def setUp(self) -> None:
        folder = self.enterContext(TemporaryDirectory())
        self.db_path = Path(folder) / "inventory.db"
        init_db(self.db_path)
        self.item_id = add_item(
            self.db_path,
            ItemDraft(
                name="Multimeter",
                category="Measurement",
                manufacturer="Demo",
                model="DM-100",
                serial_no="DEMO-001",
                condition="Good",
                storage_location="Cabinet A",
                quantity=1,
                date_acquired=date(2026, 11, 22),
            ),
        )
        self.loan = LoanDraft(
            item_id=self.item_id,
            borrower_id="00100",
            borrower_name="Original Borrower",
            borrower_role="Student",
            purpose="Lab",
            due_date=date(2026, 11, 30),
        )
        self.request = WaitlistDraft(
            self.item_id, "00200", "First Waiter", "Faculty"
        )

    def test_undo_good_return_reopens_the_original_loan(self) -> None:
        loan_id = borrow_item(self.db_path, self.loan)
        return_item(self.db_path, loan_id, "Good")
        returned_stock = get_item(self.db_path, self.item_id)
        assert returned_stock is not None
        self.assertEqual(returned_stock["available_quantity"], 1)

        undo_return(self.db_path, loan_id)

        active = list_active_loans(self.db_path, self.item_id)
        self.assertEqual([row["loan_id"] for row in active], [loan_id])
        self.assertEqual(active[0]["borrower_id"], "00100")
        self.assertEqual(active[0]["due_date"], "2026-11-30")
        item = get_item(self.db_path, self.item_id)
        assert item is not None
        self.assertEqual(item["available_quantity"], 0)
        with closing(sqlite3.connect(self.db_path)) as connection:
            fields = connection.execute(
                "SELECT returned_at, return_condition FROM loans WHERE loan_id = ?",
                (loan_id,),
            ).fetchone()
        self.assertEqual(fields, (None, None))
        with self.assertRaisesRegex(ValueError, "no return to undo"):
            undo_return(self.db_path, loan_id)

    def test_undo_damaged_or_lost_returns_restores_good_stock_on_loan(
        self,
    ) -> None:
        for condition in ("Damaged", "Lost"):
            with self.subTest(condition=condition):
                loan_id = borrow_item(self.db_path, self.loan)
                return_item(self.db_path, loan_id, condition)
                item = get_item(self.db_path, self.item_id)
                assert item is not None
                bucket = f"{condition.lower()}_quantity"
                self.assertEqual(item[bucket], 1)
                self.assertEqual(item["good_quantity"], 0)
                self.assertEqual(item["available_quantity"], 0)

                undo_return(self.db_path, loan_id)

                item = get_item(self.db_path, self.item_id)
                assert item is not None
                self.assertEqual(item[bucket], 0)
                self.assertEqual(item["good_quantity"], 1)
                self.assertEqual(item["available_quantity"], 0)
                self.assertEqual(
                    list_active_loans(self.db_path)[0]["loan_id"], loan_id
                )
                return_item(self.db_path, loan_id, "Good")

    def test_uncollected_hold_returns_to_the_original_queue_position(
        self,
    ) -> None:
        loan_id = borrow_item(self.db_path, self.loan)
        first = join_waitlist(self.db_path, self.request)
        second = join_waitlist(
            self.db_path, replace(self.request, borrower_id="00300")
        )
        return_item(self.db_path, loan_id, "Good")
        self.assertEqual(
            list_ready_requests(self.db_path, self.item_id)[0]["request_id"],
            first,
        )

        undo_return(self.db_path, loan_id)

        self.assertEqual(list_ready_requests(self.db_path, self.item_id), [])
        waiting = load_waitlist(self.db_path, self.item_id)
        self.assertEqual(waiting.dequeue()["request_id"], first)
        self.assertEqual(waiting.dequeue()["request_id"], second)
        self.assertTrue(waiting.is_empty())
        return_item(self.db_path, loan_id, "Good")
        self.assertEqual(
            list_ready_requests(self.db_path, self.item_id)[0]["request_id"],
            first,
        )

    def test_picked_up_reservation_blocks_undo_even_after_pickup_loan_ends(
        self,
    ) -> None:
        loan_id = borrow_item(self.db_path, self.loan)
        request_id = join_waitlist(self.db_path, self.request)
        return_item(self.db_path, loan_id, "Good")
        picked_up_id = pick_up_waitlist_request(
            self.db_path,
            PickupDraft(request_id, "00200", "Lab", self.loan.due_date),
        )
        return_item(self.db_path, picked_up_id, "Good")

        with self.assertRaisesRegex(ValueError, "already picked up"):
            undo_return(self.db_path, loan_id)

        self.assertEqual(list_active_loans(self.db_path), [])
        self.assertTrue(load_waitlist(self.db_path, self.item_id).is_empty())
        with closing(sqlite3.connect(self.db_path)) as connection:
            request = connection.execute(
                "SELECT promotion_loan_id, pickup_loan_id "
                "FROM waitlist_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        self.assertEqual(request, (loan_id, picked_up_id))

    def test_borrowed_stock_blocks_undo_until_a_unit_becomes_free(
        self,
    ) -> None:
        loan_id = borrow_item(self.db_path, self.loan)
        return_item(self.db_path, loan_id, "Good")
        next_loan = borrow_item(self.db_path, self.loan)

        with self.assertRaisesRegex(ValueError, "no unit available"):
            undo_return(self.db_path, loan_id)
        self.assertEqual(
            [row["loan_id"] for row in list_active_loans(self.db_path)],
            [next_loan],
        )

        return_item(self.db_path, next_loan, "Good")
        undo_return(self.db_path, loan_id)
        self.assertEqual(
            [row["loan_id"] for row in list_active_loans(self.db_path)],
            [loan_id],
        )

    def test_failed_reopen_rolls_back_the_waitlist_change(self) -> None:
        loan_id = borrow_item(self.db_path, self.loan)
        request_id = join_waitlist(self.db_path, self.request)
        return_item(self.db_path, loan_id, "Good")
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("""
                CREATE TRIGGER reject_reopen
                BEFORE UPDATE OF returned_at ON loans
                WHEN NEW.returned_at IS NULL
                BEGIN
                    SELECT RAISE(ABORT, 'Reopen blocked');
                END
            """)
            connection.commit()

        with self.assertRaisesRegex(sqlite3.IntegrityError, "Reopen blocked"):
            undo_return(self.db_path, loan_id)

        self.assertEqual(list_active_loans(self.db_path), [])
        self.assertEqual(
            list_ready_requests(self.db_path, self.item_id)[0]["request_id"],
            request_id,
        )
        self.assertTrue(load_waitlist(self.db_path, self.item_id).is_empty())
