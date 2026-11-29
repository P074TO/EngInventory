"""Offer inventory and borrowing-history exports from the toolbar."""

from collections.abc import Callable
from pathlib import Path
from sqlite3 import Error as SQLiteError

from PySide6 import QtWidgets

from ..reports import export_inventory_csv, export_loan_history_csv


def create_reports_button(
    parent: QtWidgets.QWidget, db_path: Path
) -> QtWidgets.QPushButton:
    """Build a two-option Reports menu in O(1) time."""
    button = QtWidgets.QPushButton("Reports")
    menu = QtWidgets.QMenu(button)
    button.setMenu(menu)

    def export_csv(
        filename: str, export_report: Callable[[Path, Path], None]
    ) -> None:
        dialog = QtWidgets.QFileDialog(parent, "Save CSV report")
        dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
        dialog.setNameFilter("CSV files (*.csv)")
        dialog.setDefaultSuffix("csv")
        dialog.selectFile(filename)
        files = (
            dialog.selectedFiles()
            if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
            else []
        )
        dialog.deleteLater()
        if not files:
            return

        destination = Path(files[0])
        try:
            export_report(db_path, destination)
        except (OSError, SQLiteError, ValueError) as error:
            QtWidgets.QMessageBox.warning(
                parent, "Could not save CSV", str(error)
            )
        else:
            QtWidgets.QMessageBox.information(
                parent, "Report saved", f"Saved {destination.name}."
            )

    menu.addAction("Export inventory CSV…").triggered.connect(
        lambda: export_csv("inventory.csv", export_inventory_csv)
    )
    menu.addAction("Export loan history CSV…").triggered.connect(
        lambda: export_csv("loan-history.csv", export_loan_history_csv)
    )
    return button
