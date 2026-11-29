"""Collect the details for picking up a reserved item."""

from datetime import date
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from ..accounts_db import Account
from ..loans_db import PickupDraft, pick_up_waitlist_request


def open_pickup_dialog(
    parent: QtWidgets.QWidget,
    db_path: Path,
    request_id: int,
    name: str,
    actor: Account,
) -> bool:
    """Record a pickup and return whether it was saved."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(f"Pick Up · {name}")
    layout = QtWidgets.QFormLayout(dialog)

    borrower_id_input = QtWidgets.QLineEdit()
    layout.addRow("Borrower ID", borrower_id_input)

    if actor.role != "Admin":
        borrower_id_input.setText(actor.school_id or "")
        borrower_id_input.setReadOnly(True)
    purpose_input = QtWidgets.QLineEdit()
    layout.addRow("Purpose", purpose_input)
    due_date_input = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
    due_date_input.setCalendarPopup(True)
    due_date_input.setDisplayFormat("yyyy-MM-dd")
    layout.addRow("Due Date", due_date_input)

    button_box = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.StandardButton.Save
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel
    )
    layout.addRow(button_box)
    button_box.rejected.connect(dialog.reject)

    def save_pickup() -> None:
        selected = due_date_input.date()
        draft = PickupDraft(
            request_id=request_id,
            borrower_id=borrower_id_input.text(),
            purpose=purpose_input.text(),
            due_date=date(selected.year(), selected.month(), selected.day()),
        )
        try:
            pick_up_waitlist_request(db_path, draft, actor=actor)
        except ValueError as error:
            QtWidgets.QMessageBox.warning(
                dialog, "Could not pick up", str(error)
            )
        else:
            dialog.accept()

    button_box.accepted.connect(save_pickup)
    return dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
