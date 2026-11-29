"""Offer inventory and borrowing-history exports from the toolbar."""

from collections.abc import Callable
from datetime import date, datetime
from functools import partial
from pathlib import Path
from sqlite3 import Error as SQLiteError

from PySide6 import QtCore, QtWidgets

from ..app_time import PHILIPPINE_TIME
from ..reports import export_inventory_csv, export_loan_history_csv


def create_reports_button(
    parent: QtWidgets.QWidget,
    db_path: Path,
    can_export: Callable[[], bool],
) -> QtWidgets.QPushButton:
    """Build the Reports menu in O(1) time."""
    button = QtWidgets.QPushButton("Reports")
    menu = QtWidgets.QMenu(button)
    button.setMenu(menu)

    def export_csv(
        filename: str, export_report: Callable[[Path, Path], None]
    ) -> None:
        if not can_export():
            return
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

    def export_by_date() -> None:
        if not can_export():
            return
        dates = _choose_loan_history_dates(parent)
        if dates is not None:
            export_csv(
                "loan-history-by-date.csv",
                partial(export_loan_history_csv, date_range=dates),
            )

    menu.addAction("Export inventory CSV…").triggered.connect(
        lambda: export_csv("inventory.csv", export_inventory_csv)
    )
    menu.addAction("Export loan history CSV…").triggered.connect(
        lambda: export_csv("loan-history.csv", export_loan_history_csv)
    )
    menu.addAction("Export loan history by date…").triggered.connect(
        export_by_date
    )
    return button


def _choose_loan_history_dates(
    parent: QtWidgets.QWidget,
) -> tuple[date, date] | None:
    """Read two inclusive PHT calendar dates from one form."""
    today = datetime.now(PHILIPPINE_TIME).date()
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle("Loan history dates (PHT)")
    layout = QtWidgets.QFormLayout(dialog)

    first_input = QtWidgets.QDateEdit(QtCore.QDate(today.year, today.month, 1))
    last_input = QtWidgets.QDateEdit(
        QtCore.QDate(today.year, today.month, today.day)
    )
    for label, field in (
        ("From (PHT)", first_input),
        ("Through (PHT)", last_input),
    ):
        field.setCalendarPopup(True)
        field.setDisplayFormat("yyyy-MM-dd")
        layout.addRow(label, field)

    buttons = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.StandardButton.Ok
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel
    )
    layout.addRow(buttons)

    def accept_range() -> None:
        if first_input.date() > last_input.date():
            QtWidgets.QMessageBox.warning(
                dialog,
                "Check report dates",
                "The From date must be on or before the Through date.",
            )
            return
        dialog.accept()

    buttons.accepted.connect(accept_range)
    buttons.rejected.connect(dialog.reject)

    chosen = None
    if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        first = first_input.date()
        last = last_input.date()
        chosen = (
            date(first.year(), first.month(), first.day()),
            date(last.year(), last.month(), last.day()),
        )
    dialog.deleteLater()
    return chosen
