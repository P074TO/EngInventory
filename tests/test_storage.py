"""Exercise SQLite behavior using disposable inventory databases."""

import shutil
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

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
    list_active_loans,
    list_overdue_loans,
    load_active_loan_list,
)


class StorageTests(unittest.TestCase):
    """Check inventory, photos, and loans through the storage API."""

    def setUp(self) -> None:
        folder = self.enterContext(TemporaryDirectory())
        self.db_path = Path(folder) / "inventory.db"
        self.draft = ItemDraft(
            name=" Multimeter ",
            category="Measurement",
            manufacturer="Demo",
            model="DM-100",
            serial_no="DEMO-001",
            condition="Good",
            storage_location="Cabinet A",
            quantity=1,
            date_acquired=date(2026, 11, 22),
        )
        init_db(self.db_path)

    def test_inventory_survives_initialization_and_rejects_duplicate(self):
        item_id = add_item(self.db_path, self.draft)
        with self.assertRaisesRegex(
            ValueError, "serial number already exists"
        ):
            add_item(self.db_path, replace(self.draft, name="Duplicate"))

        init_db(self.db_path)

        rows = list_items(self.db_path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["item_id"], item_id)
        self.assertIsNone(rows[0]["image_filename"])
        item = get_item(self.db_path, item_id)
        self.assertIsNotNone(item)
        self.assertEqual(item["name"], "Multimeter")

    def test_existing_database_gains_photo_column(self):
        item_id = add_item(self.db_path, self.draft)
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("ALTER TABLE items DROP COLUMN image_filename")
            connection.commit()

        init_db(self.db_path)
        init_db(self.db_path)

        item = get_item(self.db_path, item_id)
        self.assertIsNotNone(item)
        self.assertEqual(item["name"], "Multimeter")
        self.assertIsNone(item["image_filename"])

    def test_save_copies_photo_and_records_its_filename(self):
        photo = self.db_path.parent / "original.PNG"
        photo.write_bytes(b"sample original")
        item_id = add_item(self.db_path, replace(self.draft, photo_path=photo))

        item = get_item(self.db_path, item_id)
        self.assertIsNotNone(item)
        filename = item["image_filename"]
        self.assertRegex(filename, rf"^{item_id}_[0-9a-f]{{8}}\.png$")
        saved = self.db_path.parent / "images" / filename
        self.assertEqual(saved.read_bytes(), photo.read_bytes())

    def test_failed_photo_copy_rolls_back_item_and_cleans_up_partial_file(
        self,
    ):
        def fail_after_write(src, dst):
            dst.write(src.read(1))
            raise OSError("Copy interrupted")

        photo = self.db_path.parent / "original.png"
        photo.write_bytes(b"sample original")
        with (
            patch.object(shutil, "copyfileobj", side_effect=fail_after_write),
            self.assertRaisesRegex(OSError, "Copy interrupted"),
        ):
            add_item(self.db_path, replace(self.draft, photo_path=photo))

        self.assertEqual(list_items(self.db_path), [])
        self.assertEqual(list((self.db_path.parent / "images").iterdir()), [])
        self.assertGreater(add_item(self.db_path, self.draft), 0)

    def test_last_unit_can_be_borrowed_again_after_return(self):
        item_id = add_item(self.db_path, self.draft)
        draft = LoanDraft(
            item_id=item_id,
            borrower_id="00123",
            borrower_name="Example Borrower",
            purpose="Lab",
            borrower_role="Student",
            due_date=date(2026, 11, 30),
        )

        loan_id = borrow_item(self.db_path, draft)
        with self.assertRaisesRegex(ValueError, "No units are available"):
            borrow_item(self.db_path, draft)

        return_item(self.db_path, loan_id, "Good")
        with self.assertRaisesRegex(ValueError, "Active loan not found"):
            return_item(self.db_path, loan_id, "Lost")

        self.assertNotEqual(borrow_item(self.db_path, draft), loan_id)
        with closing(sqlite3.connect(self.db_path)) as connection:
            row = connection.execute(
                "SELECT borrower_id, return_condition, returned_at "
                "FROM loans WHERE loan_id = ?",
                (loan_id,),
            ).fetchone()
        self.assertEqual(row[:2], ("00123", "Good"))
        self.assertIsNotNone(row[2])

    def test_overdue_loans_omit_closed_and_due_today_and_sort_ties(self):
        today = date(2026, 11, 25)
        item_id = add_item(self.db_path, replace(self.draft, quantity=7))
        draft = LoanDraft(
            item_id=item_id,
            borrower_id="00123",
            borrower_name="Example Borrower",
            borrower_role="Student",
            purpose="Lab",
            due_date=date(2026, 11, 24),
        )
        later_id = borrow_item(self.db_path, draft)
        first_tie = borrow_item(
            self.db_path, replace(draft, due_date=date(2026, 11, 22))
        )
        closed_id = borrow_item(
            self.db_path, replace(draft, due_date=date(2026, 11, 20))
        )
        second_tie = borrow_item(
            self.db_path, replace(draft, due_date=date(2026, 11, 22))
        )
        borrow_item(self.db_path, replace(draft, due_date=today))
        borrow_item(self.db_path, replace(draft, due_date=date(2026, 11, 26)))
        invalid_id = borrow_item(self.db_path, draft)
        return_item(self.db_path, closed_id, "Good")
        # Older data may have manually edited dates in the SQLite file.
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(
                "UPDATE loans SET due_date = ? WHERE loan_id = ?",
                ("2026-02-31", invalid_id),
            )
            connection.commit()

        overdue = list_overdue_loans(self.db_path, today)
        self.assertEqual(
            [row["loan_id"] for row in overdue],
            [first_tie, second_tie, later_id],
        )
        self.assertEqual(overdue[0]["item_name"], "Multimeter")
        self.assertEqual(overdue[0]["borrower_name"], "Example Borrower")
        self.assertEqual(overdue[0]["due_date"], "2026-11-22")
        self.assertEqual(overdue[0]["days_overdue"], 3)
        self.assertEqual(
            list_overdue_loans(self.db_path, date(2026, 11, 22)), []
        )

    def test_list_active_loans_filters_by_item_and_orders_by_due_date(
        self,
    ) -> None:
        item_id = add_item(self.db_path, replace(self.draft, quantity=4))
        other_item_id = add_item(
            self.db_path, replace(self.draft, serial_no="DEMO-002")
        )
        draft = LoanDraft(
            item_id=item_id,
            borrower_id="00123",
            borrower_name="Example Borrower",
            purpose="Lab",
            borrower_role="Student",
            due_date=date(2026, 11, 30),
        )

        # Save the later due date first to distinguish order from insertion.
        later_id = borrow_item(self.db_path, draft)
        earlier = replace(draft, due_date=date(2026, 11, 28))
        first_id = borrow_item(self.db_path, earlier)
        second_id = borrow_item(self.db_path, earlier)
        returned_id = borrow_item(self.db_path, earlier)
        return_item(self.db_path, returned_id, "Good")
        other_loan_id = borrow_item(
            self.db_path, replace(earlier, item_id=other_item_id)
        )

        rows = list_active_loans(self.db_path, item_id)

        self.assertEqual(
            [row["loan_id"] for row in rows], [first_id, second_id, later_id]
        )
        self.assertEqual(rows[0]["borrower_id"], "00123")
        self.assertEqual(rows[0]["borrower_name"], "Example Borrower")
        self.assertEqual(rows[0]["due_date"], "2026-11-28")

        active_loans = load_active_loan_list(self.db_path)
        self.assertEqual(
            [
                (loan["item_id"], loan["loan_id"])
                for loan in active_loans.traverse()
            ],
            [
                (item_id, first_id),
                (item_id, second_id),
                (other_item_id, other_loan_id),
                (item_id, later_id),
            ],
        )

    def test_list_active_loans_returns_empty_for_an_item_without_loans(
        self,
    ) -> None:
        item_id = add_item(self.db_path, self.draft)

        self.assertEqual(list_active_loans(self.db_path, item_id), [])
        self.assertEqual(list_active_loans(self.db_path, item_id + 1), [])
        self.assertEqual(
            list(load_active_loan_list(self.db_path).traverse()), []
        )
