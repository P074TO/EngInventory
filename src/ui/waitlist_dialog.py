"""Collect borrower details and save a waitlist request."""

from pathlib import Path

from PySide6 import QtWidgets

from ..accounts_db import Account
from ..waitlist_db import WaitlistDraft, join_waitlist


def open_waitlist_dialog(
    parent: QtWidgets.QWidget,
    db_path: Path,
    item_id: int,
    name: str,
    actor: Account,
) -> bool:
    """Open the waitlist form and report whether a request was saved."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(f"Join Waitlist · {name}")
    layout = QtWidgets.QFormLayout(dialog)

    borrower_id_input = QtWidgets.QLineEdit()
    layout.addRow("Borrower ID", borrower_id_input)
    borrower_name_input = QtWidgets.QLineEdit()
    layout.addRow("Borrower Name", borrower_name_input)
    borrower_role_input = QtWidgets.QComboBox()
    borrower_role_input.addItems(["Faculty", "Student"])
    layout.addRow("Borrower Role", borrower_role_input)

    if actor.role != "Admin":
        borrower_id_input.setText(actor.school_id or "")
        borrower_id_input.setReadOnly(True)
        borrower_name_input.setText(actor.display_name)
        borrower_name_input.setReadOnly(True)
        borrower_role_input.setCurrentText(actor.role)
        borrower_role_input.setEnabled(False)

    buttons = (
        QtWidgets.QDialogButtonBox.StandardButton.Save
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel
    )
    button_box = QtWidgets.QDialogButtonBox(buttons)
    layout.addRow(button_box)
    button_box.rejected.connect(dialog.reject)

    def save_request() -> None:
        draft = WaitlistDraft(
            item_id=item_id,
            borrower_id=borrower_id_input.text(),
            borrower_name=borrower_name_input.text(),
            borrower_role=borrower_role_input.currentText(),
        )
        try:
            join_waitlist(db_path, draft, actor=actor)
        except ValueError as error:
            QtWidgets.QMessageBox.warning(
                dialog, "Could not join waitlist", str(error)
            )
        else:
            dialog.accept()

    button_box.accepted.connect(save_request)
    return dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
