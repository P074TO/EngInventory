"""Display and submit the form for borrowing one item."""

from datetime import date
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from ..accounts_db import Account
from ..loans_db import LoanDraft, borrow_item


def open_borrow_dialog(
    parent: QtWidgets.QWidget,
    db_path: Path,
    item_id: int,
    name: str,
    actor: Account,
) -> bool:
    """Open the borrow form and return whether a loan was saved."""
    borrow_dialog = QtWidgets.QDialog(parent)
    borrow_dialog.setWindowTitle(f"Borrow · {name}")

    borrow_dialog_layout = QtWidgets.QFormLayout(borrow_dialog)

    borrower_id_input = QtWidgets.QLineEdit()
    borrow_dialog_layout.addRow("Borrower ID", borrower_id_input)

    borrower_name_input = QtWidgets.QLineEdit()
    borrow_dialog_layout.addRow("Borrower Name", borrower_name_input)

    borrower_role_input = QtWidgets.QComboBox()
    borrower_role_input.addItems(["Faculty", "Student"])
    borrow_dialog_layout.addRow("Borrower Role", borrower_role_input)

    if actor.role != "Admin":
        borrower_id_input.setText(actor.school_id or "")
        borrower_id_input.setReadOnly(True)
        borrower_name_input.setText(actor.display_name)
        borrower_name_input.setReadOnly(True)
        borrower_role_input.setCurrentText(actor.role)
        borrower_role_input.setEnabled(False)

    purpose_input = QtWidgets.QLineEdit()
    borrow_dialog_layout.addRow("Purpose", purpose_input)

    due_date_input = QtWidgets.QDateEdit()
    due_date_input.setDate(QtCore.QDate.currentDate())
    due_date_input.setCalendarPopup(True)
    due_date_input.setDisplayFormat("yyyy-MM-dd")
    borrow_dialog_layout.addRow("Due Date", due_date_input)

    buttons = (
        QtWidgets.QDialogButtonBox.StandardButton.Save
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel
    )
    button_box = QtWidgets.QDialogButtonBox(buttons)
    borrow_dialog_layout.addRow(button_box)
    button_box.rejected.connect(borrow_dialog.reject)

    def save_borrow() -> None:
        """Save the loan or show why it was rejected."""
        selected = due_date_input.date()
        due = date(selected.year(), selected.month(), selected.day())
        draft = LoanDraft(
            item_id=item_id,
            borrower_id=borrower_id_input.text(),
            borrower_name=borrower_name_input.text(),
            borrower_role=borrower_role_input.currentText(),
            purpose=purpose_input.text(),
            due_date=due,
        )

        try:
            borrow_item(db_path, draft, actor=actor)
        except ValueError as error:
            QtWidgets.QMessageBox.warning(
                borrow_dialog, "Could not borrow", str(error)
            )
        else:
            borrow_dialog.accept()

    button_box.accepted.connect(save_borrow)
    return borrow_dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
