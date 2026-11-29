"""Open the local sign-in or first-Admin form."""

from pathlib import Path
from sqlite3 import Error as SQLiteError

from PySide6 import QtCore, QtWidgets

from ..accounts_db import (
    Account,
    authenticate,
    create_first_admin,
    first_admin_required,
)


def open_sign_in_dialog(
    parent: QtWidgets.QWidget, db_path: Path
) -> Account | None:
    """Return the signed-in account, or None if the form is dismissed.

    Verification takes O(log n + i) time for n accounts and i hash
    iterations. Building the dialog takes O(1) time.
    """
    setup = first_admin_required(db_path)
    action = "Create Admin" if setup else "Sign In"
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(action)
    dialog.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
    dialog.setMinimumWidth(360)
    dialog.setObjectName("signInDialog")
    dialog.setStyleSheet(
        "QDialog#signInDialog { border: 1px solid palette(mid); }"
    )

    layout = QtWidgets.QFormLayout(dialog)
    layout.setContentsMargins(24, 20, 24, 18)
    login = QtWidgets.QLineEdit()
    password = QtWidgets.QLineEdit()
    password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
    layout.addRow("Login name", login)

    display_name = QtWidgets.QLineEdit() if setup else None
    confirm_password = QtWidgets.QLineEdit() if setup else None
    if display_name is not None:
        layout.addRow("Display name", display_name)
    layout.addRow("Password", password)
    if confirm_password is not None:
        confirm_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        layout.addRow("Confirm password", confirm_password)
        layout.addRow(QtWidgets.QLabel("Use at least 15 characters."))

    feedback = QtWidgets.QLabel()
    feedback.setTextFormat(QtCore.Qt.TextFormat.PlainText)
    feedback.setWordWrap(True)
    feedback.hide()
    layout.addRow(feedback)
    buttons = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.StandardButton.Ok
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel
    )
    submit_button = buttons.button(
        QtWidgets.QDialogButtonBox.StandardButton.Ok
    )
    assert submit_button is not None
    submit_button.setText(action)
    submit_button.setDefault(True)
    layout.addRow(buttons)

    account: Account | None = None

    def submit() -> None:
        nonlocal account
        try:
            if display_name is not None and confirm_password is not None:
                if password.text() != confirm_password.text():
                    raise ValueError("The passwords must match.")
                account = create_first_admin(
                    db_path,
                    login_name=login.text(),
                    display_name=display_name.text(),
                    password=password.text(),
                )
            else:
                account = authenticate(db_path, login.text(), password.text())
                if account is None:
                    raise ValueError("Login name or password is incorrect.")
        except ValueError as error:
            feedback.setText(str(error))
            feedback.show()
            password.setFocus()
            password.selectAll()
        except SQLiteError:
            feedback.setText("Could not open the account database. Try again.")
            feedback.show()
        else:
            dialog.accept()

    buttons.accepted.connect(submit)
    buttons.rejected.connect(dialog.reject)
    login.setFocus()
    dialog.adjustSize()
    dialog.move(parent.frameGeometry().center() - dialog.rect().center())

    accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
    password.clear()
    if confirm_password is not None:
        confirm_password.clear()
    dialog.deleteLater()
    return account if accepted else None
