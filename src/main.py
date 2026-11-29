"""Launch the EngInventory desktop application."""

import sys

from PySide6 import QtCore, QtWidgets

from .app_paths import get_database_path
from .db import init_db
from .ui.inventory_window import create_inventory_window
from .ui.overdue_dialog import open_overdue_dialog


def main() -> int:
    """Open the inventory window and return the Qt exit code."""
    app = QtWidgets.QApplication(sys.argv)

    db_path = get_database_path()
    init_db(db_path)

    window = create_inventory_window(db_path)
    window.show()
    QtCore.QTimer.singleShot(
        0,
        window,
        lambda: open_overdue_dialog(window, db_path, only_if_overdue=True),
    )

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
