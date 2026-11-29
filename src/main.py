"""Launch the EngInventory desktop application."""

import sys

from PySide6 import QtWidgets

from .app_paths import get_database_path
from .db import init_db
from .ui.inventory_window import create_inventory_window


def main() -> int:
    """Open the inventory window and return the Qt exit code."""
    app = QtWidgets.QApplication(sys.argv)

    db_path = get_database_path()
    init_db(db_path)

    window = create_inventory_window(db_path)
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
