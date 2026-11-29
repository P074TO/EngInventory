"""Verify CSV content, order, and safe file replacement."""

import csv
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.db import ItemDraft, add_item, init_db
from src.loans_db import LoanDraft, borrow_item, return_item
from src.reports import export_inventory_csv, export_loan_history_csv


class ReportTests(unittest.TestCase):
    """Read the generated files with the standard CSV reader."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.db_path = self.folder / "inventory.db"
        init_db(self.db_path)
        self.equipment = ItemDraft(
            name="Voltmeter",
            category="Measurement",
            manufacturer="Ñ Lab, Inc.",
            model="M-100",
            serial_no="00102",
            condition="Good",
            storage_location="Cabinet A",
            quantity=3,
            date_acquired=date(2026, 11, 22),
        )
        self.loan = LoanDraft(
            item_id=1,
            borrower_id="00123",
            borrower_name="Ana Reyes",
            borrower_role="Student",
            purpose="Lab, with a partner\nSecond session",
            due_date=date(2026, 11, 30),
        )

    def test_inventory_orders_names_and_exports_condition_counts(self) -> None:
        first_id = add_item(self.db_path, self.equipment)
        earlier_id = add_item(
            self.db_path,
            replace(self.equipment, name="Caliper", serial_no="00103"),
        )
        tie_id = add_item(
            self.db_path,
            replace(self.equipment, name="caliper", serial_no="00104"),
        )
        for condition in ("Damaged", "Lost"):
            loan_id = borrow_item(
                self.db_path, replace(self.loan, item_id=first_id)
            )
            return_item(self.db_path, loan_id, condition)

        path = self.folder / "inventory.csv"
        export_inventory_csv(self.db_path, path)

        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(
            [row["Item ID"] for row in rows],
            [str(earlier_id), str(tie_id), str(first_id)],
        )
        meter = rows[-1]
        self.assertEqual(meter["Manufacturer"], "Ñ Lab, Inc.")
        self.assertEqual(meter["Serial Number"], "00102")
        self.assertEqual(meter["Date Acquired"], "2026-11-22")
        fields = ("Quantity", "Good", "Damaged", "Lost", "Available")
        self.assertEqual(
            [meter[field] for field in fields], ["3", "1", "1", "1", "1"]
        )

    def test_loan_history_contains_open_and_closed_loans_in_date_order(
        self,
    ) -> None:
        item_id = add_item(self.db_path, self.equipment)
        draft = replace(self.loan, item_id=item_id)
        later_id = borrow_item(self.db_path, draft)
        earlier_id = borrow_item(self.db_path, draft)
        tie_id = borrow_item(self.db_path, draft)
        return_item(self.db_path, earlier_id, "Damaged")
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.executemany(
                "UPDATE loans SET borrowed_at = ? WHERE loan_id = ?",
                [
                    ("2026-11-25 07:00:00", later_id),
                    ("2026-11-24 07:00:00", earlier_id),
                    ("2026-11-24 07:00:00", tie_id),
                ],
            )
            connection.commit()

        path = self.folder / "loan-history.csv"
        export_loan_history_csv(self.db_path, path)

        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(
            [row["Loan ID"] for row in rows],
            [str(earlier_id), str(tie_id), str(later_id)],
        )
        self.assertEqual(
            [row["Status"] for row in rows], ["Returned", "Active", "Active"]
        )
        self.assertEqual(rows[0]["Item"], "Voltmeter")
        self.assertEqual(rows[0]["Borrower ID"], "00123")
        self.assertEqual(rows[0]["Purpose"], draft.purpose)
        self.assertEqual(rows[0]["Return Condition"], "Damaged")
        self.assertTrue(rows[0]["Returned At (UTC)"])
        self.assertEqual(rows[1]["Returned At (UTC)"], "")

    def test_loan_date_filter_includes_both_philippine_dates(self) -> None:
        item_id = add_item(self.db_path, replace(self.equipment, quantity=5))
        draft = replace(self.loan, item_id=item_id)
        loan_ids = [borrow_item(self.db_path, draft) for _ in range(5)]
        timestamps = [
            "2026-11-26 16:00:00",
            "2026-11-24 16:00:00",
            "2026-11-24 15:59:59",
            "2026-11-26 15:59:59",
            "2026-11-24 16:00:00",
        ]
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.executemany(
                "UPDATE loans SET borrowed_at = ? WHERE loan_id = ?",
                zip(timestamps, loan_ids, strict=True),
            )
            connection.commit()

        path = self.folder / "filtered.csv"
        for first, last, expected_ids in (
            (
                date(2026, 11, 25),
                date(2026, 11, 26),
                [loan_ids[1], loan_ids[4], loan_ids[3]],
            ),
            (
                date(2026, 11, 25),
                date(2026, 11, 25),
                [loan_ids[1], loan_ids[4]],
            ),
            (date(2026, 11, 28), date(2026, 11, 28), []),
            (
                date.min,
                date.max,
                [
                    loan_ids[2],
                    loan_ids[1],
                    loan_ids[4],
                    loan_ids[3],
                    loan_ids[0],
                ],
            ),
        ):
            with self.subTest(first=first, last=last):
                export_loan_history_csv(
                    self.db_path, path, date_range=(first, last)
                )
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    reader = csv.DictReader(stream)
                    self.assertIn("Borrowed At (UTC)", reader.fieldnames or [])
                    self.assertEqual(
                        [int(row["Loan ID"]) for row in reader], expected_ids
                    )

    def test_reversed_dates_leave_an_existing_file_intact(self) -> None:
        path = self.folder / "existing.csv"
        path.write_text("Previous export", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "From date"):
            export_loan_history_csv(
                self.db_path,
                path,
                date_range=(date(2026, 11, 26), date(2026, 11, 25)),
            )
        self.assertEqual(path.read_text(encoding="utf-8"), "Previous export")

    def test_empty_export_writes_headers(self) -> None:
        path = self.folder / "empty.csv"
        export_inventory_csv(self.db_path, path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:3], ["Item ID", "Name", "Category"])

    def test_failed_replacement_leaves_existing_file_intact(self) -> None:
        path = self.folder / "existing.csv"
        path.write_text("Previous export", encoding="utf-8")
        with (
            patch.object(
                Path, "replace", side_effect=PermissionError("File in use")
            ),
            self.assertRaisesRegex(PermissionError, "File in use"),
        ):
            export_inventory_csv(self.db_path, path)

        self.assertEqual(path.read_text(encoding="utf-8"), "Previous export")
        self.assertEqual(list(self.folder.glob(".enginventory-*")), [])

    def test_non_csv_destination_cannot_overwrite_the_database(self) -> None:
        before = self.db_path.read_bytes()
        with self.assertRaisesRegex(ValueError, "ending in .csv"):
            export_inventory_csv(self.db_path, self.db_path)
        self.assertEqual(self.db_path.read_bytes(), before)
