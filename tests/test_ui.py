"""Smoke-test the application's Qt wiring with a temporary data directory."""

import os
import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6 import QtCore, QtGui, QtWidgets

from src.main import main


class ApplicationTests(unittest.TestCase):
    """Drive the normal entry point and click the inventory actions."""

    @classmethod
    def setUpClass(cls) -> None:
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
            cls.app = QtWidgets.QApplication([])

    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.root))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "LOCALAPPDATA": str(self.root),
                    "XDG_DATA_HOME": str(self.root),
                },
            )
        )
        data_root = self.root
        if sys.platform == "darwin":
            data_root = self.root / "Library" / "Application Support"
        self.db_path = data_root / "EngInventory" / "inventory.db"

    def run_app(self, use_window, use_dialog) -> None:
        dialog_errors = []

        def app_exec() -> int:
            window = next(
                widget
                for widget in self.app.topLevelWidgets()
                if widget.isVisible()
                and widget.windowTitle() == "EngInventory"
            )
            try:
                use_window(window)
            finally:
                window.close()
                window.deleteLater()
                QtCore.QCoreApplication.sendPostedEvents(
                    window, QtCore.QEvent.Type.DeferredDelete
                )
            return 0

        def dialog_exec(dialog) -> int:
            # Qt catches Python exceptions raised by connected callbacks.
            try:
                use_dialog(dialog)
            except Exception as error:  # noqa: BLE001
                dialog_errors.append(error)
                dialog.reject()
            return dialog.result()

        with (
            patch.object(QtWidgets, "QApplication", return_value=self.app),
            patch.object(self.app, "exec", side_effect=app_exec),
            patch.object(QtWidgets.QDialog, "exec", dialog_exec),
        ):
            self.assertEqual(main(), 0)
        if dialog_errors:
            raise dialog_errors[0]

    def test_add_refreshes_table_and_saved_photos_open_in_details(self):
        photo_path = self.root / "meter.png"
        photo = QtGui.QImage(120, 80, QtGui.QImage.Format.Format_RGB32)
        photo.fill(QtCore.Qt.GlobalColor.red)
        self.assertTrue(photo.save(str(photo_path)))
        titles = []

        def add_and_open(window) -> None:
            add_button = window.findChild(QtWidgets.QPushButton)
            table = window.findChild(QtWidgets.QTableWidget)
            add_button.click()
            self.assertEqual(table.rowCount(), 1)
            self.assertEqual(table.item(0, 2).text(), "Multimeter")
            self.assertFalse(table.item(0, 0).icon().isNull())
            add_button.click()
            self.assertEqual(table.rowCount(), 2)
            self.assertTrue(table.item(1, 0).icon().isNull())
            table.cellDoubleClicked.emit(0, 0)
            table.cellDoubleClicked.emit(1, 2)

        def use_dialog(dialog) -> None:
            title = dialog.windowTitle()
            titles.append(title)
            if title == "Add Item":
                serial = f"DEMO-{titles.count(title)}"
                fields = dialog.findChildren(QtWidgets.QLineEdit)
                for field, value in zip(
                    fields,
                    ("Multimeter", "Test", "Demo", "DM", serial, "Cabinet A"),
                    strict=False,
                ):
                    field.setText(value)
                if serial == "DEMO-1":
                    choose_photo = dialog.findChild(QtWidgets.QPushButton)
                    with patch.object(
                        QtWidgets.QFileDialog,
                        "getOpenFileName",
                        return_value=(str(photo_path), "Images"),
                    ):
                        choose_photo.click()
                buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
                buttons.button(
                    QtWidgets.QDialogButtonBox.StandardButton.Save
                ).click()
            else:
                label = dialog.findChild(QtWidgets.QLabel)
                if title == "Item 1 · Multimeter":
                    self.assertFalse(label.pixmap().isNull())
                else:
                    self.assertEqual(label.text(), "No photo available.")
                dialog.reject()

        self.run_app(add_and_open, use_dialog)
        self.assertEqual(
            titles,
            [
                "Add Item",
                "Add Item",
                "Item 1 · Multimeter",
                "Item 2 · Multimeter",
            ],
        )
        with closing(sqlite3.connect(self.db_path)) as connection:
            rows = connection.execute(
                "SELECT image_filename FROM items ORDER BY item_id"
            ).fetchall()
        self.assertIsNotNone(rows[0][0])
        self.assertIsNone(rows[1][0])
        self.assertTrue(
            (self.db_path.parent / "thumbnails" / rows[0][0]).is_file()
        )

    def test_borrow_cancel_save_and_out_of_stock(self):
        def open_details(window) -> None:
            window.findChild(QtWidgets.QPushButton).click()
            table = window.findChild(QtWidgets.QTableWidget)
            table.cellDoubleClicked.emit(0, 2)

        borrow_attempts = []

        def use_dialog(dialog) -> None:
            title = dialog.windowTitle()
            if title.startswith("Item "):
                self.assertEqual(title, "Item 1 · Multimeter")
                borrow_button = dialog.findChild(QtWidgets.QPushButton)
                for _ in range(3):
                    borrow_button.click()
                dialog.reject()
                return

            fields = dialog.findChildren(QtWidgets.QLineEdit)
            buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
            if title == "Add Item":
                values = (
                    "Multimeter",
                    "Test",
                    "Demo",
                    "DM",
                    "DEMO-1",
                    "Cabinet A",
                )
            else:
                self.assertEqual(title, "Borrow · Multimeter")
                borrow_attempts.append(title)
                if len(borrow_attempts) == 1:
                    buttons.button(
                        QtWidgets.QDialogButtonBox.StandardButton.Cancel
                    ).click()
                    self.assertEqual(
                        dialog.result(), QtWidgets.QDialog.DialogCode.Rejected
                    )
                    return
                values = ("00123", "Example Borrower", "Lab")

            for field, value in zip(fields, values, strict=False):
                field.setText(value)
            buttons.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            ).click()
            if len(borrow_attempts) < 3:
                self.assertEqual(
                    dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
                )
            else:
                self.assertEqual(
                    dialog.result(), QtWidgets.QDialog.DialogCode.Rejected
                )
                dialog.reject()

        with patch.object(QtWidgets.QMessageBox, "warning") as warning:
            self.run_app(open_details, use_dialog)

        self.assertEqual(len(borrow_attempts), 3)
        warning.assert_called_once()
        self.assertEqual(
            warning.call_args.args[2], "No units are available for this item."
        )
        with closing(sqlite3.connect(self.db_path)) as connection:
            rows = connection.execute(
                "SELECT item_id, borrower_id FROM loans"
            ).fetchall()
        self.assertEqual(rows, [(1, "00123")])
