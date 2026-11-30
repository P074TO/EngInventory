"""Exercise the isolated presentation fixture with the real storage API."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.accounts_db import authenticate
from src.demo import DEMO_PASSWORD, create_presentation_database
from src.inventory_db import list_items
from src.loans_db import list_active_loans
from src.waitlist_db import list_ready_requests


class DemoTests(unittest.TestCase):
    """Check demo size, roles, and representative lending data."""

    def test_seed_contains_catalog_accounts_and_ready_hold(self) -> None:
        with TemporaryDirectory() as folder:
            database = Path(folder) / "inventory.db"
            create_presentation_database(database)
            rows = list_items(database)
            self.assertEqual(len(rows), 30)
            self.assertLessEqual(max(row["quantity"] for row in rows), 50)

            for login, role in (
                ("demo-admin", "Admin"),
                ("demo-student", "Student"),
                ("demo-faculty", "Faculty"),
            ):
                account = authenticate(database, login, DEMO_PASSWORD)
                assert account is not None
                self.assertEqual(account.role, role)

            self.assertEqual(len(list_active_loans(database)), 2)
            self.assertEqual(
                [
                    row["borrower_name"]
                    for row in list_ready_requests(database, 1)
                ],
                ["Demo Student"],
            )
