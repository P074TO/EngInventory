"""Build the inventory table and connect its actions."""

from pathlib import Path
from sqlite3 import Row

from PySide6 import QtCore, QtGui, QtWidgets

from ..dsa.hash_table import HashTable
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
    search_input = QtWidgets.QLineEdit()
    search_input.setPlaceholderText("Search by item ID or serial number")
    search_input.setAccessibleName("Search inventory")
    search_input.setClearButtonEnabled(True)
    no_matches_label = QtWidgets.QLabel("No matching items.")
    no_matches_label.hide()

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
    toolbar = QtWidgets.QHBoxLayout()
    toolbar.addWidget(search_input, stretch=1)
    toolbar.addWidget(add_item_button)
    layout.addLayout(toolbar)
    layout.addWidget(no_matches_label)

    inventory: list[Row] = []
    items_by_id = HashTable[str, Row]()
    items_by_serial = HashTable[str, Row]()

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

    def render_items(items: list[Row]) -> None:
        """Replace the displayed rows and restore selection by item ID."""
        selected_id = selected_item_id()
        # Replacing cells can emit intermediate selection changes.
        with QtCore.QSignalBlocker(table):
            table.clearSelection()
            table.setRowCount(len(items))

            for row_index, item in enumerate(items):
                image_filename = item["image_filename"]
                photo_cell = QtWidgets.QTableWidgetItem()
                if image_filename:
                    thumbnail = get_thumbnail_path(db_path, image_filename)
                    if thumbnail:
                        photo_cell.setIcon(QtGui.QIcon(str(thumbnail)))
                table.setItem(row_index, 0, photo_cell)

                for column_index, field_name in enumerate(field_names, 1):
                    table.setItem(
                        row_index,
                        column_index,
                        QtWidgets.QTableWidgetItem(str(item[field_name])),
                    )

                if item["item_id"] == selected_id:
                    table.selectRow(row_index)

        update_details()

    def exact_matches(query: str) -> list[Row]:
        """Return an exact ID match and serial match, keeping each item once."""
        id_match = items_by_id.get(query)
        serial_match = items_by_serial.get(query)
        matches = [id_match] if id_match is not None else []

        if serial_match is not None and (
            id_match is None or serial_match["item_id"] != id_match["item_id"]
        ):
            matches.append(serial_match)

        return matches

    def apply_search() -> None:
        query = search_input.text().strip()
        items = exact_matches(query) if query else inventory
        no_matches_label.setVisible(bool(query) and not items)
        render_items(items)

    def refresh_items() -> None:
        """Reload the inventory and its indexes after an item or loan saves."""
        nonlocal inventory, items_by_id, items_by_serial
        inventory = list_items(db_path)
        items_by_id = HashTable()
        items_by_serial = HashTable()

        for item in inventory:
            # The exact ID key matches the text in the visible ID column.
            items_by_id.insert(str(item["item_id"]), item)
            items_by_serial.insert(item["serial_no"], item)

        apply_search()

    details_panel, show_item = create_item_details_panel(
        db_path, refresh_items
    )

    splitter = QtWidgets.QSplitter()
    splitter.addWidget(table)
    splitter.addWidget(details_panel)
    splitter.setSizes([700, 350])
    layout.addWidget(splitter)

    table.itemSelectionChanged.connect(update_details)
    search_input.textChanged.connect(apply_search)

    def add_inventory_item() -> None:
        if open_add_item_dialog(window, db_path):
            refresh_items()

    add_item_button.clicked.connect(add_inventory_item)

    refresh_items()
    return window
