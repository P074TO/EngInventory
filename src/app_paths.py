"""Resolve where EngInventory keeps its local data."""

import os
import sys
from pathlib import Path


def get_database_path() -> Path:
    """Return the inventory database path for the current platform."""
    if sys.platform == "win32":
        data_root = Path(os.environ["LOCALAPPDATA"])
    elif sys.platform == "darwin":
        data_root = Path.home() / "Library" / "Application Support"
    else:
        data_root = Path.home() / ".local" / "share"
        xdg_data_home = Path(os.environ.get("XDG_DATA_HOME", ""))
        if xdg_data_home.is_absolute():
            data_root = xdg_data_home

    return data_root / "EngInventory" / "inventory.db"
