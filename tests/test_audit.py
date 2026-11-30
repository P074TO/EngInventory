"""Verify the audit ledger and its app.log export."""

import json
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from src.accounts_db import Account
from src.audit import sync_audit_log
from src.db import (
    ItemDraft,
    LoanDraft,
    add_item,
    borrow_item,
    init_db,
    return_item,
)
from src.inventory_db import delete_item, get_item, list_items


class AuditTests(unittest.TestCase):
    """Check that the log reflects committed inventory changes."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.db_path = self.root / "inventory.db"
        self.log_path = self.root / "logs" / "app.log"
        self.admin = Account(1, "lab-admin", "Test Admin", "Admin", None)
        self.draft = ItemDraft(
            "Meter",
            "Measurement",
            "Example",
            "M1",
            "M-01",
            "Good",
            "Cabinet A",
            1,
            date(2026, 11, 26),
        )
        init_db(self.db_path)

    def test_log_tracks_accepted_changes_and_can_be_rebuilt(self) -> None:
        item_id = add_item(self.db_path, self.draft, actor=self.admin)
        loan_id = borrow_item(
            self.db_path,
            LoanDraft(
                item_id,
                "001234",
                "Demo Borrower",
                "Lab",
                "Student",
                date(2026, 11, 30),
            ),
            actor=self.admin,
        )
        return_item(self.db_path, loan_id, "Good", actor=self.admin)
        with self.assertRaisesRegex(ValueError, "history"):
            delete_item(self.db_path, item_id, actor=self.admin)

        photo = self.root / "original.png"
        photo.write_bytes(b"photo fixture")
        unused_id = add_item(
            self.db_path,
            replace(self.draft, serial_no="M-02", photo_path=photo),
            actor=self.admin,
        )
        item = get_item(self.db_path, unused_id)
        assert item is not None
        image_name = item["image_filename"]
        thumbnail = self.root / "thumbnails" / image_name
        thumbnail.parent.mkdir()
        thumbnail.write_bytes(b"thumbnail fixture")
        delete_item(self.db_path, unused_id, actor=self.admin)
        self.assertFalse((self.root / "images" / image_name).exists())
        self.assertFalse(thumbnail.exists())
        self.assertIsNone(get_item(self.db_path, unused_id))

        log = self.log_path.read_text(encoding="utf-8")
        events = [json.loads(line) for line in log.splitlines()]
        self.assertEqual(
            [(event["action"], event["record_id"]) for event in events],
            [
                ("add", item_id),
                ("borrow", loan_id),
                ("return", loan_id),
                ("add", unused_id),
                ("delete", unused_id),
            ],
        )
        for event in events:
            self.assertEqual(event["user"], "lab-admin")
            self.assertRegex(event["timestamp_utc"], r"^\d{4}-\d\d-\d\d \d\d:")
        self.log_path.unlink()
        sync_audit_log(self.db_path)
        self.assertEqual(self.log_path.read_text(encoding="utf-8"), log)

    def test_failed_audit_insert_rolls_back_inventory_change(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.executescript(
                """
                CREATE TRIGGER fail_audit BEFORE INSERT ON audit_events
                BEGIN
                    SELECT RAISE(ABORT, 'audit write failed');
                END;
                """
            )
        with self.assertRaisesRegex(
            sqlite3.IntegrityError, "audit write failed"
        ):
            add_item(self.db_path, self.draft, actor=self.admin)
        self.assertEqual(list_items(self.db_path), [])
        self.assertFalse(self.log_path.exists())

    def test_borrower_cannot_delete_an_item(self) -> None:
        item_id = add_item(self.db_path, self.draft, actor=self.admin)
        borrower = Account(2, "student", "Test Student", "Student", "001234")
        with self.assertRaisesRegex(ValueError, "Admin account"):
            delete_item(self.db_path, item_id, actor=borrower)
        self.assertIsNotNone(get_item(self.db_path, item_id))
        self.assertEqual(len(self.log_path.read_text().splitlines()), 1)
