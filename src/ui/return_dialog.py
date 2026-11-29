"""Display and submit the return condition for an active loan."""

from pathlib import Path

from PySide6 import QtWidgets

from ..accounts_db import Account
from ..loans_db import return_item


def open_return_dialog(
    parent: QtWidgets.QWidget, db_path: Path, loan_id: int, actor: Account
) -> bool:
    """Record the selected loan's condition and report whether it was saved."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(f"Return loan #{loan_id}")
    layout = QtWidgets.QFormLayout(dialog)

    condition_input = QtWidgets.QComboBox()
    condition_input.addItems(["Good", "Damaged", "Lost"])
    layout.addRow("Condition", condition_input)

    buttons = (
        QtWidgets.QDialogButtonBox.StandardButton.Save
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel
    )
    button_box = QtWidgets.QDialogButtonBox(buttons)
    layout.addRow(button_box)
    button_box.rejected.connect(dialog.reject)

    def save_return() -> None:
        try:
            return_item(
                db_path, loan_id, condition_input.currentText(), actor=actor
            )
        except ValueError as error:
            QtWidgets.QMessageBox.warning(
                dialog, "Could not return loan", str(error)
            )
        else:
            dialog.accept()

    button_box.accepted.connect(save_return)
    return dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
