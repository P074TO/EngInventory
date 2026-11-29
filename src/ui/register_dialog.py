"""Register a borrower from a signed-in Admin session."""

from pathlib import Path
from sqlite3 import Error as SQLiteError

from PySide6 import QtCore, QtWidgets

from ..accounts_db import Account, AccountDraft, register_borrower


def open_register_dialog(
    parent: QtWidgets.QWidget, db_path: Path, admin: Account
) -> None:
    """Collect an account draft and store it through Admin registration."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle("Register Borrower")
    layout = QtWidgets.QFormLayout(dialog)
    name, school_id, login = (QtWidgets.QLineEdit() for _ in range(3))
    role = QtWidgets.QComboBox()
    role.addItems(["Student", "Faculty"])
    password, confirmation = (QtWidgets.QLineEdit() for _ in range(2))
    for field in (password, confirmation):
        field.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
    for label, field in (
        ("Display name", name),
        ("School ID", school_id),
        ("Role", role),
        ("Login name", login),
        ("Password", password),
        ("Confirm password", confirmation),
    ):
        layout.addRow(label, field)
    layout.addRow(QtWidgets.QLabel("Use at least 15 characters."))
    feedback = QtWidgets.QLabel()
    feedback.setTextFormat(QtCore.Qt.TextFormat.PlainText)
    feedback.setWordWrap(True)
    feedback.hide()
    layout.addRow(feedback)
    standard = QtWidgets.QDialogButtonBox.StandardButton
    buttons = QtWidgets.QDialogButtonBox(standard.Save | standard.Cancel)
    layout.addRow(buttons)

    def save() -> None:
        try:
            if password.text() != confirmation.text():
                raise ValueError("The passwords must match.")
            draft = AccountDraft(
                login.text(), name.text(), role.currentText(), school_id.text()
            )
            register_borrower(db_path, admin, draft, password.text())
        except (PermissionError, ValueError) as error:
            feedback.setText(str(error))
            feedback.show()
        except SQLiteError:
            feedback.setText("Could not save the account. Try again.")
            feedback.show()
        else:
            dialog.accept()

    buttons.accepted.connect(save)
    buttons.rejected.connect(dialog.reject)
    accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
    password.clear()
    confirmation.clear()
    dialog.deleteLater()
    if accepted:
        QtWidgets.QMessageBox.information(
            parent, "Accounts", "Borrower registered."
        )
