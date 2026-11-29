"""Offer local backup and restore to an Admin session."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from sqlite3 import Error as SQLiteError
from zipfile import BadZipFile

from PySide6 import QtWidgets

from ..app_time import PHILIPPINE_TIME
from ..backups import backup_inventory, restore_inventory


def create_backup_button(
    parent: QtWidgets.QWidget,
    db_path: Path,
    is_admin: Callable[[], bool],
    on_restored: Callable[[], None],
) -> QtWidgets.QPushButton:
    """Build the Data menu with two actions in O(1) time."""
    button = QtWidgets.QPushButton("Data")
    menu = QtWidgets.QMenu(button)
    button.setMenu(menu)
    backup_dir = db_path.parent / "backups"

    def backup() -> None:
        if not is_admin():
            return
        try:
            backup_dir.mkdir(exist_ok=True)
            stamp = datetime.now(PHILIPPINE_TIME).strftime("%Y%m%d-%H%M%S")
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                parent,
                "Create inventory backup",
                str(backup_dir / f"enginventory-{stamp}.zip"),
                "ZIP files (*.zip)",
            )
            if not path:
                return
            backup_inventory(db_path, Path(path))
        except (OSError, ValueError, SQLiteError) as error:
            QtWidgets.QMessageBox.warning(parent, "Backup failed", str(error))
        else:
            QtWidgets.QMessageBox.information(
                parent, "Backup saved", Path(path).name
            )

    def restore() -> None:
        if not is_admin():
            return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            parent,
            "Select inventory backup",
            str(backup_dir),
            "ZIP files (*.zip)",
        )
        if not path:
            return
        buttons = QtWidgets.QMessageBox.StandardButton
        answer = QtWidgets.QMessageBox.question(
            parent,
            "Restore inventory?",
            "Replace the current catalog, loans, and accounts with this backup?",
            buttons.Yes | buttons.Cancel,
            buttons.Cancel,
        )
        if answer != buttons.Yes:
            return
        try:
            restore_inventory(db_path, Path(path))
        except (
            OSError,
            ValueError,
            SQLiteError,
            BadZipFile,
            RuntimeError,
        ) as error:
            QtWidgets.QMessageBox.warning(parent, "Restore failed", str(error))
        else:
            QtWidgets.QMessageBox.information(
                parent,
                "Inventory restored",
                "Sign in with an account from the backup.",
            )
            on_restored()

    menu.addAction("Create Backup…").triggered.connect(backup)
    menu.addAction("Restore Backup…").triggered.connect(restore)
    return button
