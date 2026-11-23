"""Launch the EngInventory desktop application."""

import os
import sys
from datetime import date
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .db import (
    ItemDraft,
    LoanDraft,
    add_item,
    borrow_item,
    get_item,
    init_db,
    list_items,
)
from .photos import get_thumbnail_path


def main() -> int:
    """
    Open the inventory window and return the Qt exit code.

    Populating the inventory table takes O(n) time and space
    for n items with bounded-field lengths, plus the cost
    of generating thumbnails.
    """
    app = QtWidgets.QApplication(sys.argv)

    if sys.platform == "win32":
        data_root = Path(os.environ["LOCALAPPDATA"])
    elif sys.platform == "darwin":
        data_root = Path.home() / "Library" / "Application Support"
    else:
        data_root = Path.home() / ".local" / "share"
        xdg_data_home = Path(os.environ.get("XDG_DATA_HOME", ""))
        if xdg_data_home.is_absolute():
            data_root = xdg_data_home

    db_path = data_root / "EngInventory" / "inventory.db"

    init_db(db_path)

    window = QtWidgets.QWidget()

    window.setWindowTitle("EngInventory")
    window.resize(760, 440)

    add_item_button = QtWidgets.QPushButton("Add Item")

    table = QtWidgets.QTableWidget()
    # Keep the table read only so edits cannot bypass SQLite validation.
    table.setEditTriggers(
        QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers
    )

    headers = ["Photo", "ID", "Name", "Quantity", "Condition", "Location"]
    # Keep the database keys in the same order as visible headers.
    field_names = [
        "item_id",
        "name",
        "quantity",
        "condition",
        "storage_location",
    ]

    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setDefaultSectionSize(70)
    table.setIconSize(QtCore.QSize(64, 64))

    layout = QtWidgets.QVBoxLayout(window)
    layout.addWidget(add_item_button)
    layout.addWidget(table)

    def refresh_items() -> None:
        items = list_items(db_path)
        table.setRowCount(len(items))

        for row_index, item in enumerate(items):
            image_filename = item["image_filename"]
            photo_cell = QtWidgets.QTableWidgetItem()
            if image_filename:
                thumbnail_path = get_thumbnail_path(db_path, image_filename)
                if thumbnail_path:
                    photo_cell.setIcon(QtGui.QIcon(str(thumbnail_path)))
            table.setItem(row_index, 0, photo_cell)

            for column_index, field_name in enumerate(field_names, 1):
                table.setItem(
                    row_index,
                    column_index,
                    QtWidgets.QTableWidgetItem(str(item[field_name])),
                )

    def open_item_details(row_index: int, column_index: int) -> None:
        """Open the detail dialog for the item in the clicked row."""
        selected_id = table.item(row_index, 1)

        if selected_id:
            row = get_item(db_path, int(selected_id.text()))
            if row is None:
                return
            item_id = row["item_id"]
            name = row["name"]
            image_filename = row["image_filename"]
            dialog = QtWidgets.QDialog(window)
            dialog.setWindowTitle(f"Item {item_id} · {name}")
            details_layout = QtWidgets.QVBoxLayout(dialog)
            photo_label = QtWidgets.QLabel("No photo available.")
            details_layout.addWidget(photo_label)
            # Use the original image for the larger detail preview.
            if image_filename:
                image_path = db_path.parent / "images" / image_filename
                pixmap = QtGui.QPixmap(str(image_path))
                if pixmap.isNull() is False:
                    detail_pixmap = pixmap.scaled(
                        480, 320, QtCore.Qt.AspectRatioMode.KeepAspectRatio
                    )
                    photo_label.setPixmap(detail_pixmap)

            borrow_button = QtWidgets.QPushButton("Borrow")
            details_layout.addWidget(borrow_button)

            def open_borrow_dialog() -> None:
                """Open the borrow form for the selected item."""
                borrow_dialog = QtWidgets.QDialog(dialog)
                borrow_dialog.setWindowTitle(f"Borrow · {name}")

                borrow_dialog_layout = QtWidgets.QFormLayout(borrow_dialog)

                borrower_id_input = QtWidgets.QLineEdit()
                borrow_dialog_layout.addRow("Borrower ID", borrower_id_input)

                borrower_name_input = QtWidgets.QLineEdit()
                borrow_dialog_layout.addRow(
                    "Borrower Name", borrower_name_input
                )

                borrower_role_input = QtWidgets.QComboBox()
                borrower_role_input.addItems(["Faculty", "Student"])
                borrow_dialog_layout.addRow(
                    "Borrower Role", borrower_role_input
                )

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
                    due = date(
                        selected.year(), selected.month(), selected.day()
                    )
                    draft = LoanDraft(
                        item_id=item_id,
                        borrower_id=borrower_id_input.text(),
                        borrower_name=borrower_name_input.text(),
                        borrower_role=borrower_role_input.currentText(),
                        purpose=purpose_input.text(),
                        due_date=due,
                    )

                    try:
                        borrow_item(db_path, draft)
                    except ValueError as error:
                        QtWidgets.QMessageBox.warning(
                            borrow_dialog, "Could not borrow", str(error)
                        )
                    else:
                        borrow_dialog.accept()

                button_box.accepted.connect(save_borrow)
                borrow_dialog.exec()

            borrow_button.clicked.connect(open_borrow_dialog)

            dialog.exec()

    table.cellDoubleClicked.connect(open_item_details)

    def open_add_item_dialog() -> None:
        dialog = QtWidgets.QDialog(window)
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
                add_item(db_path, draft)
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

        # The dialog is accepted after SQLite commits the new item
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            refresh_items()

    add_item_button.clicked.connect(open_add_item_dialog)

    refresh_items()
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
