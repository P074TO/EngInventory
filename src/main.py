"""Launch the EngInventory desktop application."""

import sys

from PySide6 import QtCore, QtWidgets

from .app_paths import get_database_path
from .audit import sync_audit_log
from .bootstrap import create_demo_database
from .db import init_db
from .demo import create_presentation_database
from .ui.inventory_window import create_inventory_window


def main(*, demo: bool = False) -> int:
    """Open the inventory window and return the Qt exit code."""
    app = QtWidgets.QApplication([arg for arg in sys.argv if arg != "--demo"])

    db_path = get_database_path()
    if demo:
        db_path = db_path.parent.with_name("EngInventory-demo") / db_path.name
    db_path.parent.mkdir(parents=True, exist_ok=True)
    lock = QtCore.QLockFile(str(db_path.parent / "enginventory.lock"))
    # Keep the lock valid for the full session, including long lab shifts.
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        message = (
            "EngInventory is already open."
            if lock.error() == QtCore.QLockFile.LockError.LockFailedError
            else "Could not lock the EngInventory data folder."
        )
        QtWidgets.QMessageBox.warning(None, "EngInventory", message)
        return 1

    try:
        if db_path.exists():
            init_db(db_path)
        elif demo:
            create_presentation_database(db_path)
        else:
            create_demo_database(db_path)
        sync_audit_log(db_path)
        window = create_inventory_window(db_path, demo=demo)
        if demo:
            window.setWindowTitle("EngInventory — Demo")
        window.show()
        return app.exec()
    finally:
        lock.unlock()


if __name__ == "__main__":
    raise SystemExit(main(demo="--demo" in sys.argv[1:]))
