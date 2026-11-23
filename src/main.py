"""Launch the EngInventory desktop application."""

import os
import sys
from pathlib import Path

from PySide6 import QtWidgets

from .db import init_db
from .ui.inventory_window import create_inventory_window


def main() -> int:
    """Open the inventory window and return the Qt exit code."""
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

    window = create_inventory_window(db_path)
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
