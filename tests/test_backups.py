"""Verify round trips and failures for offline inventory backups."""

import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from src.backups import backup_inventory, restore_inventory
from src.db import ItemDraft, add_item, get_item, init_db


class BackupTests(unittest.TestCase):
    """Exercise backups in isolated data directories."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.root / "inventory.db"
        init_db(self.db)
        source = self.root / "meter.png"
        source.write_bytes(b"original photo")
        self.item_id = add_item(
            self.db,
            ItemDraft(
                "Meter",
                "Test",
                "Lab",
                "M1",
                "S-1",
                "Good",
                "A1",
                1,
                date(2026, 11, 26),
                photo_path=source,
            ),
        )
        item = get_item(self.db, self.item_id)
        assert item is not None
        self.image = self.root / "images" / item["image_filename"]
        self.archive = self.root / "backup.zip"

    def test_backup_restores_catalog_and_photo_without_overwriting_collisions(
        self,
    ) -> None:
        backup_inventory(self.db, self.archive)
        with ZipFile(self.archive) as archive:
            self.assertEqual(
                set(archive.namelist()),
                {"inventory.db", f"images/{self.image.name}"},
            )
        self.image.write_bytes(b"current image")
        restore_inventory(self.db, self.archive)
        item = get_item(self.db, self.item_id)
        assert item is not None
        restored = self.image.with_name(item["image_filename"])
        self.assertEqual(restored.read_bytes(), b"original photo")
        self.assertEqual(self.image.read_bytes(), b"current image")

    def test_unsafe_zip_entry_cannot_change_current_data(self) -> None:
        backup_inventory(self.db, self.archive)
        before = self.db.read_bytes()
        with ZipFile(self.archive, "a") as archive:
            archive.writestr("images/../anything.png", b"unexpected")
        with self.assertRaisesRegex(ValueError, "invalid photo"):
            restore_inventory(self.db, self.archive)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.image.parent.iterdir()), [self.image])

    def test_failed_restore_cleans_up_added_files_and_preserves_current_db(
        self,
    ) -> None:
        backup_inventory(self.db, self.archive)
        self.image.write_bytes(b"current image")
        before = self.db.read_bytes()
        with (
            patch(
                "src.backups._copy_database",
                side_effect=OSError("copy failed"),
            ),
            self.assertRaisesRegex(OSError, "copy failed"),
        ):
            restore_inventory(self.db, self.archive)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.image.parent.iterdir()), [self.image])

    def test_failed_backup_preserves_an_existing_archive(self) -> None:
        backup_inventory(self.db, self.archive)
        before = self.archive.read_bytes()
        self.image.unlink()
        with self.assertRaisesRegex(ValueError, "saved photo"):
            backup_inventory(self.db, self.archive)
        self.assertEqual(self.archive.read_bytes(), before)
