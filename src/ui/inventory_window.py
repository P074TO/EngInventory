"""Build the inventory table and connect its actions."""

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ..inventory_db import get_item, list_items
from ..photos import get_thumbnail_path
from .add_item_dialog import open_add_item_dialog
from .item_details import create_item_details_panel


def create_inventory_window(db_path: Path) -> QtWidgets.QWidget:
    """Build the inventory window and populate its table.

    Rendering n items takes O(n) time and space for bounded field
    lengths, plus database access and thumbnail processing.
    """
    window = QtWidgets.QWidget()

    window.setWindowTitle("EngInventory")
    window.resize(1050, 540)

    add_item_button = QtWidgets.QPushButton("Add Item")

    table = QtWidgets.QTableWidget()
    # Keep the table read only so edits cannot bypass SQLite validation.
    table.setEditTriggers(
        QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers
    )
    table.setSelectionBehavior(
        QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows
    )
    table.setSelectionMode(
        QtWidgets.QAbstractItemView.SelectionMode.SingleSelection
    )

    headers = ["Photo", "ID", "Name", "Available", "Condition", "Location"]
    # Match the headers after the Photo column.
    field_names = [
        "item_id",
        "name",
        "available_quantity",
        "condition",
        "storage_location",
    ]

    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setDefaultSectionSize(70)
    table.setIconSize(QtCore.QSize(64, 64))

    layout = QtWidgets.QVBoxLayout(window)
    layout.addWidget(add_item_button)

    def refresh_items() -> None:
        """Rebuild the table from the saved inventory."""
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

    def selected_item_id() -> int | None:
        """Return the selected row’s database ID, if any."""
        selected_cells = table.selectedItems()
        if not selected_cells:
            return None

        selected_row = selected_cells[0].row()
        id_cell = table.item(selected_row, 1)
        if id_cell is None:
            return None

        return int(id_cell.text())

    def update_details() -> None:
        """Load the selected item and display it in the panel."""
        item_id = selected_item_id()
        item = get_item(db_path, item_id) if item_id is not None else None

        show_item(item)

    def refresh_after_loan_change() -> None:
        """Refresh availability and active loans after a loan changes."""
        refresh_items()
        # The selected row can stay the same after a table refresh.
        update_details()

    details_panel, show_item = create_item_details_panel(
        db_path, refresh_after_loan_change
    )

    splitter = QtWidgets.QSplitter()
    splitter.addWidget(table)
    splitter.addWidget(details_panel)
    splitter.setSizes([700, 350])
    layout.addWidget(splitter)

    table.itemSelectionChanged.connect(update_details)

    def add_inventory_item() -> None:
        if open_add_item_dialog(window, db_path):
            refresh_items()

    add_item_button.clicked.connect(add_inventory_item)

    refresh_items()
    return window
