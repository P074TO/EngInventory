"""Build the inventory table and connect its actions."""

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ..inventory_db import list_items
from ..photos import get_thumbnail_path
from .add_item_dialog import open_add_item_dialog
from .item_details import open_item_details


def create_inventory_window(db_path: Path) -> QtWidgets.QWidget:
    """Build the inventory window and populate its table.

    Populating the table takes O(n) time and space for n items with
    bounded-field lengths, plus the cost of generating thumbnails.
    """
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
    # Match the headers after the Photo column.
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

    def show_item_details(row_index: int, _column_index: int) -> None:
        selected_id = table.item(row_index, 1)
        if selected_id:
            open_item_details(window, db_path, int(selected_id.text()))

    table.cellDoubleClicked.connect(show_item_details)

    def add_inventory_item() -> None:
        if open_add_item_dialog(window, db_path):
            refresh_items()

    add_item_button.clicked.connect(add_inventory_item)

    refresh_items()
    return window
