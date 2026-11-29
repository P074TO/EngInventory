"""Verify persistent waitlist order and the stock rule for joining."""

import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from src.db import (
    ItemDraft,
    LoanDraft,
    add_item,
    borrow_item,
    get_item,
    init_db,
    list_items,
    return_item,
)
from src.loans_db import (
    PickupDraft,
    list_active_loans,
    pick_up_waitlist_request,
)
from src.waitlist_db import (
    WaitlistDraft,
    count_waitlist_requests,
    join_waitlist,
    list_ready_requests,
    load_waitlist,
)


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

        self.loan = LoanDraft(
            item_id=self.item_id,
            borrower_id="00001",
            borrower_name="Current Borrower",
            borrower_role="Student",
            purpose="Lab",
            due_date=date(2026, 11, 30),
        )

    def borrow_last_unit(self) -> int:
        """Create the active loan that makes the fixture unavailable."""
        return borrow_item(self.db_path, self.loan)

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

    def test_good_returns_promote_fifo_and_reserve_each_unit(self) -> None:
        item_id = add_item(
            self.db_path,
            replace(self.equipment, serial_no="DEMO-004", quantity=2),
        )
        loan = replace(self.loan, item_id=item_id)
        request = replace(self.request, item_id=item_id)
        first_loan = borrow_item(self.db_path, loan)
        second_loan = borrow_item(self.db_path, loan)

        self.borrow_last_unit()
        other_request = join_waitlist(self.db_path, self.request)
        first_request = join_waitlist(self.db_path, request)
        second_request = join_waitlist(
            self.db_path, replace(request, borrower_id="00234")
        )

        return_item(self.db_path, first_loan, "Good")

        self.assertEqual(count_waitlist_requests(self.db_path, item_id), 1)
        self.assertEqual(
            load_waitlist(self.db_path, item_id).front()["request_id"],
            second_request,
        )
        with self.assertRaisesRegex(ValueError, "Active loan not found"):
            return_item(self.db_path, first_loan, "Good")
        with self.assertRaisesRegex(ValueError, "No units are available"):
            borrow_item(self.db_path, loan)
        item = get_item(self.db_path, item_id)
        assert item is not None
        self.assertEqual(item["quantity"], 2)
        self.assertEqual(item["available_quantity"], 0)

        return_item(self.db_path, second_loan, "Good")
        init_db(self.db_path)

        self.assertEqual(count_waitlist_requests(self.db_path, item_id), 0)
        self.assertEqual(
            load_waitlist(self.db_path, self.item_id).front()["request_id"],
            other_request,
        )
        listed = next(
            row
            for row in list_items(self.db_path)
            if row["item_id"] == item_id
        )
        self.assertEqual(listed["available_quantity"], 0)
        with closing(sqlite3.connect(self.db_path)) as connection:
            promotions = connection.execute(
                "SELECT request_id, promotion_loan_id FROM waitlist_requests "
                "ORDER BY request_id"
            ).fetchall()
        self.assertEqual(
            promotions,
            [
                (other_request, None),
                (first_request, first_loan),
                (second_request, second_loan),
            ],
        )

    def test_damaged_or_lost_returns_keep_the_unit_unavailable(self) -> None:
        for condition in ("Damaged", "Lost"):
            with self.subTest(condition=condition):
                item_id = add_item(
                    self.db_path,
                    replace(self.equipment, serial_no=f"DEMO-{condition}"),
                )
                loan_id = borrow_item(
                    self.db_path, replace(self.loan, item_id=item_id)
                )
                request = replace(self.request, item_id=item_id)
                request_id = join_waitlist(self.db_path, request)

                return_item(self.db_path, loan_id, condition)
                init_db(self.db_path)

                item = get_item(self.db_path, item_id)
                assert item is not None
                self.assertEqual(item["quantity"], 1)
                self.assertEqual(item["available_quantity"], 0)
                self.assertEqual(item["good_quantity"], 0)
                self.assertEqual(item[f"{condition.lower()}_quantity"], 1)
                listed = next(
                    row
                    for row in list_items(self.db_path)
                    if row["item_id"] == item_id
                )
                self.assertEqual(dict(listed), dict(item))
                self.assertEqual(list_active_loans(self.db_path, item_id), [])
                self.assertEqual(
                    list_ready_requests(self.db_path, item_id), []
                )
                with self.assertRaisesRegex(
                    ValueError, "No units are available"
                ):
                    borrow_item(
                        self.db_path, replace(self.loan, item_id=item_id)
                    )
                join_waitlist(
                    self.db_path, replace(request, borrower_id="00234")
                )
                self.assertEqual(
                    load_waitlist(self.db_path, item_id).front()["request_id"],
                    request_id,
                )

    def test_initial_damaged_and_lost_stock_cannot_be_borrowed(self) -> None:
        for condition in ("Damaged", "Lost"):
            with self.subTest(condition=condition):
                item_id = add_item(
                    self.db_path,
                    replace(
                        self.equipment,
                        serial_no=f"INITIAL-{condition}",
                        condition=condition,
                        quantity=2,
                    ),
                )
                item = get_item(self.db_path, item_id)
                assert item is not None
                self.assertEqual(item[f"{condition.lower()}_quantity"], 2)
                self.assertEqual(item["good_quantity"], 0)
                self.assertEqual(item["available_quantity"], 0)
                with self.assertRaisesRegex(
                    ValueError, "No units are available"
                ):
                    borrow_item(
                        self.db_path, replace(self.loan, item_id=item_id)
                    )

    def test_existing_ready_request_cannot_lend_a_damaged_unit(self) -> None:
        loan_id = self.borrow_last_unit()
        request_id = join_waitlist(self.db_path, self.request)
        return_item(self.db_path, loan_id, "Good")
        # Simulate a Ready hold on stock an older version allowed to circulate.
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(
                "UPDATE items SET condition = 'Damaged' WHERE item_id = ?",
                (self.item_id,),
            )
            connection.commit()

        with self.assertRaisesRegex(ValueError, "No Good units"):
            pick_up_waitlist_request(
                self.db_path,
                PickupDraft(request_id, "00123", "Lab", self.loan.due_date),
            )
        self.assertEqual(list_active_loans(self.db_path, self.item_id), [])
        ready = list_ready_requests(self.db_path, self.item_id)
        self.assertEqual(
            [request["request_id"] for request in ready], [request_id]
        )

    def test_good_return_releases_a_unit_after_a_damaged_return(self) -> None:
        item_id = add_item(
            self.db_path,
            replace(self.equipment, serial_no="DEMO-MIXED", quantity=2),
        )
        draft = replace(self.loan, item_id=item_id)
        damaged_id = borrow_item(self.db_path, draft)
        good_id = borrow_item(self.db_path, draft)

        return_item(self.db_path, damaged_id, "Damaged")
        with self.assertRaisesRegex(ValueError, "No units are available"):
            borrow_item(self.db_path, draft)

        return_item(self.db_path, good_id, "Good")
        item = get_item(self.db_path, item_id)
        assert item is not None
        self.assertEqual(item["quantity"], 2)
        self.assertEqual(item["available_quantity"], 1)
        borrow_item(self.db_path, draft)
        with self.assertRaisesRegex(ValueError, "No units are available"):
            borrow_item(self.db_path, draft)

    def test_older_overlapping_loans_cannot_show_negative_availability(
        self,
    ) -> None:
        lost_id = self.borrow_last_unit()
        return_item(self.db_path, lost_id, "Lost")
        # Older versions let the only unit be borrowed again after a loss.
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(
                "INSERT INTO loans (item_id, borrower_id, borrower_name, "
                "purpose, borrower_role, due_date) "
                "SELECT item_id, borrower_id, borrower_name, purpose, "
                "borrower_role, due_date FROM loans WHERE loan_id = ?",
                (lost_id,),
            )
            connection.commit()

        item = get_item(self.db_path, self.item_id)
        assert item is not None
        self.assertEqual(item["available_quantity"], 0)
        self.assertEqual(list_items(self.db_path)[0]["available_quantity"], 0)
        self.assertEqual(len(list_active_loans(self.db_path, self.item_id)), 1)

    def test_failed_promotion_rolls_back_the_return(self) -> None:
        loan_id = self.borrow_last_unit()
        request_id = join_waitlist(self.db_path, self.request)
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("""
                CREATE TRIGGER reject_promotion
                BEFORE UPDATE OF promotion_loan_id ON waitlist_requests
                BEGIN
                    SELECT RAISE(ABORT, 'Promotion blocked');
                END
            """)
            connection.commit()

        with self.assertRaisesRegex(
            sqlite3.IntegrityError, "Promotion blocked"
        ):
            return_item(self.db_path, loan_id, "Good")

        active = list_active_loans(self.db_path, self.item_id)
        self.assertEqual([loan["loan_id"] for loan in active], [loan_id])
        self.assertEqual(
            load_waitlist(self.db_path, self.item_id).front()["request_id"],
            request_id,
        )
        with closing(sqlite3.connect(self.db_path)) as connection:
            row = connection.execute(
                "SELECT returned_at, return_condition FROM loans WHERE loan_id = ?",
                (loan_id,),
            ).fetchone()
            self.assertEqual(row, (None, None))
            connection.execute("DROP TRIGGER reject_promotion")
            connection.commit()

        return_item(self.db_path, loan_id, "Good")
        self.assertEqual(list_active_loans(self.db_path, self.item_id), [])
        self.assertTrue(load_waitlist(self.db_path, self.item_id).is_empty())

    def test_promotion_migration_preserves_saved_waitlist_requests(
        self,
    ) -> None:
        loan_id = self.borrow_last_unit()
        request_id = join_waitlist(self.db_path, self.request)
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(
                "ALTER TABLE waitlist_requests DROP COLUMN promotion_loan_id"
            )
            connection.commit()

        init_db(self.db_path)
        init_db(self.db_path)

        self.assertEqual(
            load_waitlist(self.db_path, self.item_id).front()["request_id"],
            request_id,
        )
        return_item(self.db_path, loan_id, "Good")
        self.assertTrue(load_waitlist(self.db_path, self.item_id).is_empty())
        with closing(sqlite3.connect(self.db_path)) as connection:
            row = connection.execute(
                "SELECT promotion_loan_id FROM waitlist_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        self.assertEqual(row, (loan_id,))

    def test_pickup_checks_identity_and_creates_one_loan(self) -> None:
        returned_loan = self.borrow_last_unit()
        request_id = join_waitlist(self.db_path, self.request)
        pickup = PickupDraft(
            request_id, "00123", "Laboratory session", date(2026, 12, 1)
        )
        with self.assertRaisesRegex(ValueError, "no longer ready"):
            pick_up_waitlist_request(self.db_path, pickup)
        return_item(self.db_path, returned_loan, "Good")

        with self.assertRaisesRegex(ValueError, "Borrower ID does not match"):
            pick_up_waitlist_request(
                self.db_path, replace(pickup, borrower_id="00999")
            )
        self.assertEqual(list_active_loans(self.db_path, self.item_id), [])
        self.assertEqual(
            [
                row["request_id"]
                for row in list_ready_requests(self.db_path, self.item_id)
            ],
            [request_id],
        )

        loan_id = pick_up_waitlist_request(self.db_path, pickup)
        with self.assertRaisesRegex(ValueError, "no longer ready"):
            pick_up_waitlist_request(self.db_path, pickup)

        self.assertEqual(list_ready_requests(self.db_path, self.item_id), [])
        active = list_active_loans(self.db_path, self.item_id)
        self.assertEqual([loan["loan_id"] for loan in active], [loan_id])
        self.assertEqual(active[0]["borrower_id"], "00123")
        self.assertEqual(active[0]["borrower_name"], "First Waiter")
        self.assertEqual(active[0]["due_date"], "2026-12-01")
        item = get_item(self.db_path, self.item_id)
        assert item is not None
        self.assertEqual(item["available_quantity"], 0)
        self.assertEqual(list_items(self.db_path)[0]["available_quantity"], 0)

        with closing(sqlite3.connect(self.db_path)) as connection:
            saved = connection.execute(
                "SELECT promotion_loan_id, pickup_loan_id "
                "FROM waitlist_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            loan = connection.execute(
                "SELECT purpose, borrower_role FROM loans WHERE loan_id = ?",
                (loan_id,),
            ).fetchone()
        self.assertEqual(saved, (returned_loan, loan_id))
        self.assertEqual(loan, ("Laboratory session", "Student"))

    def test_failed_pickup_rolls_back_the_new_loan(self) -> None:
        loan_id = self.borrow_last_unit()
        request_id = join_waitlist(self.db_path, self.request)
        return_item(self.db_path, loan_id, "Good")
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("""
                CREATE TRIGGER reject_pickup
                BEFORE UPDATE OF pickup_loan_id ON waitlist_requests
                BEGIN
                    SELECT RAISE(ABORT, 'Pickup blocked');
                END
            """)
            connection.commit()

        with self.assertRaisesRegex(sqlite3.IntegrityError, "Pickup blocked"):
            pick_up_waitlist_request(
                self.db_path,
                PickupDraft(request_id, "00123", "Lab", date(2026, 12, 1)),
            )

        self.assertEqual(list_active_loans(self.db_path, self.item_id), [])
        self.assertEqual(
            list_ready_requests(self.db_path, self.item_id)[0]["request_id"],
            request_id,
        )

    def test_pickup_migration_preserves_a_ready_request(self) -> None:
        loan_id = self.borrow_last_unit()
        request_id = join_waitlist(self.db_path, self.request)
        return_item(self.db_path, loan_id, "Good")
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(
                "ALTER TABLE waitlist_requests DROP COLUMN pickup_loan_id"
            )
            connection.commit()

        init_db(self.db_path)
        init_db(self.db_path)

        self.assertEqual(
            list_ready_requests(self.db_path, self.item_id)[0]["request_id"],
            request_id,
        )
        pick_up_waitlist_request(
            self.db_path,
            PickupDraft(request_id, "00123", "Lab", date(2026, 12, 1)),
        )
        self.assertEqual(list_ready_requests(self.db_path, self.item_id), [])
