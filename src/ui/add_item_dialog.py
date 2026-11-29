"""Add an inventory item and optionally attach a photo."""

from datetime import date
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ..accounts_db import Account
from ..inventory_db import ItemDraft, add_item


def open_add_item_dialog(
    parent: QtWidgets.QWidget, db_path: Path, actor: Account
) -> bool:
    """Open the add-item form and report whether an item was saved."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle("Add Item")

    layout = QtWidgets.QFormLayout(dialog)

    name_input = QtWidgets.QLineEdit()
    layout.addRow("Name", name_input)

    category_input = QtWidgets.QLineEdit()
    layout.addRow("Category", category_input)

    manufacturer_input = QtWidgets.QLineEdit()
    layout.addRow("Manufacturer", manufacturer_input)

    model_input = QtWidgets.QLineEdit()
    layout.addRow("Model", model_input)

    serial_no_input = QtWidgets.QLineEdit()
    layout.addRow("Serial number", serial_no_input)

    storage_location_input = QtWidgets.QLineEdit()
    layout.addRow("Storage location", storage_location_input)

    quantity_input = QtWidgets.QSpinBox()
    quantity_input.setRange(0, 2147483647)
    quantity_input.setValue(1)
    layout.addRow("Quantity", quantity_input)

    condition_input = QtWidgets.QComboBox()
    condition_input.addItems(["Good", "Damaged", "Lost"])
    layout.addRow("Condition", condition_input)

    choose_photo_button = QtWidgets.QPushButton("Choose Photo")
    layout.addRow("Photo", choose_photo_button)
    photo_status_label = QtWidgets.QLabel("No photo selected")
    layout.addRow(photo_status_label)
    photo_preview = QtWidgets.QLabel()
    layout.addRow(photo_preview)

    selected_photo: Path | None = None

    def choose_photo() -> None:
        nonlocal selected_photo

        filename, _ = QtWidgets.QFileDialog.getOpenFileName(
            dialog,
            "Choose equipment photo",
            "",
            "Images (*.jpg *.jpeg *.png)",
        )
        if filename:
            try:
                file_size = Path(filename).stat().st_size
                # The 2 MB limit applies to the selected file.
                if file_size > 2000000:
                    QtWidgets.QMessageBox.warning(
                        dialog, "Photo", "Photo must be 2MB or smaller"
                    )
                    return
            except OSError:
                QtWidgets.QMessageBox.warning(
                    dialog, "Photo", "Could not read this file"
                )
                return

            pixmap = QtGui.QPixmap(filename)
            if pixmap.isNull():
                QtWidgets.QMessageBox.warning(
                    dialog, "Photo", "Could not open this image"
                )
                return

            preview_pixmap = pixmap.scaled(
                200, 120, QtCore.Qt.AspectRatioMode.KeepAspectRatio
            )
            photo_preview.setPixmap(preview_pixmap)
            photo_status_label.setText(Path(filename).name)

            selected_photo = Path(filename)

    choose_photo_button.clicked.connect(choose_photo)

    date_acquired_input = QtWidgets.QDateEdit()
    date_acquired_input.setDate(QtCore.QDate.currentDate())
    date_acquired_input.setCalendarPopup(True)
    date_acquired_input.setDisplayFormat("yyyy-MM-dd")
    layout.addRow("Date Acquired", date_acquired_input)

    buttons = (
        QtWidgets.QDialogButtonBox.StandardButton.Save
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel
    )
    button_box = QtWidgets.QDialogButtonBox(buttons)
    layout.addRow(button_box)
    button_box.rejected.connect(dialog.reject)

    def save_item() -> None:
        # Read the date on Save to capture the user's current choice.
        selected = date_acquired_input.date()
        acquired = date(selected.year(), selected.month(), selected.day())

        draft = ItemDraft(
            name=name_input.text(),
            category=category_input.text(),
            manufacturer=manufacturer_input.text(),
            model=model_input.text(),
            serial_no=serial_no_input.text(),
            storage_location=storage_location_input.text(),
            quantity=quantity_input.value(),
            condition=condition_input.currentText(),
            date_acquired=acquired,
            photo_path=selected_photo,
        )

        try:
            add_item(db_path, draft, actor=actor)
        except OSError:
            QtWidgets.QMessageBox.warning(
                dialog,
                "Photo",
                "Could not save the selected photo. Please try again.",
            )
        except ValueError as error:
            QtWidgets.QMessageBox.warning(
                dialog, "Check item details", str(error)
            )
        else:
            dialog.accept()

    button_box.accepted.connect(save_item)

    return dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
