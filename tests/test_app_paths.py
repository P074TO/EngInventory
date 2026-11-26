"""Check the established data directories for each supported platform."""

import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.app_paths import get_database_path


class AppPathsTests(unittest.TestCase):
    """Verify startup can find existing databases across platforms."""

    def test_data_directories(self) -> None:
        folder = Path(self.enterContext(TemporaryDirectory()))
        home = folder / "home"
        local_data = folder / "local"
        custom_xdg = folder / "xdg"
        cases = [
            ("win32", "", local_data),
            ("darwin", "", home / "Library" / "Application Support"),
            ("linux", str(custom_xdg), custom_xdg),
            ("linux", "", home / ".local" / "share"),
            ("linux", "relative", home / ".local" / "share"),
        ]
        for platform, xdg_value, expected_root in cases:
            with (
                self.subTest(platform=platform, xdg_value=xdg_value),
                patch.object(sys, "platform", platform),
                patch.object(Path, "home", return_value=home),
                patch.dict(
                    os.environ,
                    {
                        "LOCALAPPDATA": str(local_data),
                        "XDG_DATA_HOME": xdg_value,
                    },
                ),
            ):
                self.assertEqual(
                    get_database_path(),
                    expected_root / "EngInventory" / "inventory.db",
                )
