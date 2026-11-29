"""Display current overdue loans on launch or by request."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6 import QtWidgets

from ..loans_db import list_overdue_loans

_PHILIPPINE_TIME = timezone(timedelta(hours=8), "PHT")


def open_overdue_dialog(
    parent: QtWidgets.QWidget,
    db_path: Path,
    *,
    only_if_overdue: bool = False,
) -> None:
    """Show the overdue loans, optionally skipping an empty alert.

    Fill k rows in O(k) time after reading and ordering overdue loans.
    """
    today = datetime.now(_PHILIPPINE_TIME).date()
    loans = list_overdue_loans(db_path, today)
    if only_if_overdue and not loans:
        return

    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle("Overdue loans")
    layout = QtWidgets.QVBoxLayout(dialog)
    if loans:
        dialog.resize(660, 340)
        headers = ["Loan ID", "Item", "Borrower", "Due date", "Days overdue"]
        table = QtWidgets.QTableWidget(len(loans), len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().hide()
        table.setEditTriggers(
            QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers
        )
        header = table.horizontalHeader()
        header.setSectionResizeMode(
            1, QtWidgets.QHeaderView.ResizeMode.Stretch
        )
        header.setSectionResizeMode(
            2, QtWidgets.QHeaderView.ResizeMode.Stretch
        )
        for row_index, loan in enumerate(loans):
            values = (
                loan["loan_id"],
                loan["item_name"],
                loan["borrower_name"],
                loan["due_date"],
                loan["days_overdue"],
            )
            for column, value in enumerate(values):
                table.setItem(
                    row_index, column, QtWidgets.QTableWidgetItem(str(value))
                )
        layout.addWidget(table)
    else:
        layout.addWidget(QtWidgets.QLabel("No overdue loans."))

    buttons = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.StandardButton.Close
    )
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()
    dialog.deleteLater()
