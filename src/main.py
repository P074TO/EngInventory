"""Launch the EngInventory desktop application."""

import os
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .db import get_item, init_db, list_items
from .photos import get_thumbnail_path
from .ui.add_item_dialog import open_add_item_dialog
from .ui.borrow_dialog import open_borrow_dialog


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

            def borrow_selected_item() -> None:
                open_borrow_dialog(dialog, db_path, item_id, name)

            borrow_button.clicked.connect(borrow_selected_item)

            dialog.exec()

    table.cellDoubleClicked.connect(open_item_details)

    def add_inventory_item() -> None:
        if open_add_item_dialog(window, db_path):
            refresh_items()

    add_item_button.clicked.connect(add_inventory_item)

    refresh_items()
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
