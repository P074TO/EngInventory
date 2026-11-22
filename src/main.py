"""Launch the EngInventory desktop application."""

import os
import sys
from pathlib import Path

from PySide6 import QtWidgets

from .db import init_db, list_items


def main() -> int:
    """
    Open the inventory window and return the Qt exit code.

    Populating the inventory table takes O(n) time and space
    for n items with bounded-field lengths.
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
    items = list_items(db_path)

    window = QtWidgets.QWidget()

    window.setWindowTitle("EngInventory")
    window.resize(760, 440)

    table = QtWidgets.QTableWidget(len(items), 5)
    # Keep the table read only so edits cannot bypass SQLite validation.
    table.setEditTriggers(
        QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers
    )

    headers = ["ID", "Name", "Quantity", "Condition", "Location"]
    # Keep the database keys in the same order as visible headers.
    field_names = [
        "item_id",
        "name",
        "quantity",
        "condition",
        "storage_location",
    ]

    table.setHorizontalHeaderLabels(headers)
    for row_index, item in enumerate(items):
        for column_index, field_name in enumerate(field_names):
            table.setItem(
                row_index,
                column_index,
                QtWidgets.QTableWidgetItem(str(item[field_name])),
            )

    layout = QtWidgets.QVBoxLayout(window)
    layout.addWidget(table)

    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
