"""Show pickup, statistics, and scanner dialogs from the Tools menu."""

from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from ..accounts_db import Account, borrower_scope
from ..statistics import read_inventory_statistics
from ..waitlist_db import list_pickup_board


def _show_table(
    parent: QtWidgets.QWidget,
    title: str,
    columns: tuple[str, ...],
    rows: list[tuple[str, ...]],
    summary: str,
) -> None:
    """Show a read-only table with an explanatory status line."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.resize(540, 320)
    layout = QtWidgets.QVBoxLayout(dialog)
    status = QtWidgets.QLabel(summary)
    status.setWordWrap(True)
    layout.addWidget(status)
    table = QtWidgets.QTableWidget(len(rows), len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.horizontalHeader().setSectionResizeMode(
        QtWidgets.QHeaderView.ResizeMode.Stretch
    )
    table.verticalHeader().hide()
    table.setEditTriggers(
        QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers
    )
    for row_index, row in enumerate(rows):
        for column_index, value in enumerate(row):
            cell = QtWidgets.QTableWidgetItem(value)
            table.setItem(row_index, column_index, cell)
    layout.addWidget(table)
    buttons = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.StandardButton.Close
    )
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()


def open_pickup_board(
    parent: QtWidgets.QWidget, db_path: Path, actor: Account
) -> None:
    """Show all Admin reservations or only the borrower's own reservations."""
    requests = list_pickup_board(
        db_path, owner_account_id=borrower_scope(actor)
    )
    rows = [
        (str(row["request_id"]), row["name"], row["borrower_name"])
        for row in requests
    ]
    _show_table(
        parent,
        "Ready for Pickup",
        ("Request", "Equipment", "Borrower"),
        rows,
        f"Ready reservations: {len(rows)}"
        if rows
        else "No reservations are ready.",
    )


def open_statistics(parent: QtWidgets.QWidget, db_path: Path) -> None:
    """Display current utilization and the most borrowed items."""
    statistics = read_inventory_statistics(db_path)
    utilization = (
        f"{statistics.utilization:.1f}%"
        if statistics.utilization is not None
        else "Unavailable"
    )
    _show_table(
        parent,
        "Inventory Statistics",
        ("Equipment", "Total loans"),
        [(name, str(count)) for name, count in statistics.most_borrowed],
        f"Currently on loan: {statistics.borrowed_units} of "
        f"{statistics.serviceable_units} serviceable units ({utilization}).",
    )


def open_scan_dialog(
    parent: QtWidgets.QWidget, item_exists: Callable[[int], bool]
) -> int | None:
    """Accept an Item ID from typed, pasted, or keyboard-mode scan input."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle("Scan Item ID")
    layout = QtWidgets.QFormLayout(dialog)
    item_input = QtWidgets.QLineEdit()
    item_input.setPlaceholderText("Scan or type an Item ID")
    layout.addRow("Item ID", item_input)
    feedback = QtWidgets.QLabel()
    feedback.setWordWrap(True)
    feedback.setTextFormat(QtCore.Qt.TextFormat.PlainText)
    layout.addRow(feedback)
    standard = QtWidgets.QDialogButtonBox.StandardButton
    buttons = QtWidgets.QDialogButtonBox(standard.Ok | standard.Cancel)
    find = buttons.button(standard.Ok)
    assert find is not None
    find.setText("Find")
    find.setDefault(True)
    layout.addRow(buttons)

    result = None

    def submit() -> None:
        nonlocal result
        value = item_input.text().strip()
        # SQLite stores signed 64-bit IDs. Bound conversion before calling int.
        item_id = (
            int(value)
            if len(value) <= 19 and value.isascii() and value.isdecimal()
            else 0
        )
        if not 0 < item_id <= 2**63 - 1:
            feedback.setText("Enter a positive, numeric Item ID.")
        elif not item_exists(item_id):
            feedback.setText("No item matches that ID.")
        else:
            result = item_id
            dialog.accept()
            return
        item_input.selectAll()
        item_input.setFocus()

    buttons.accepted.connect(submit)
    buttons.rejected.connect(dialog.reject)
    item_input.setFocus()
    return (
        result
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
        else None
    )
