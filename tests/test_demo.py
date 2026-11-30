"""Exercise the isolated presentation fixture with the real storage API."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.accounts_db import authenticate
from src.demo import DEMO_PASSWORD, create_presentation_database
from src.inventory_db import list_items
from src.loans_db import list_active_loans
from src.statistics import read_inventory_statistics
from src.waitlist_db import list_pickup_board, list_ready_requests


class DemoTests(unittest.TestCase):
    """Check demo size, roles, and representative lending data."""

    def test_seed_contains_catalog_accounts_and_ready_hold(self) -> None:
        with TemporaryDirectory() as folder:
            database = Path(folder) / "inventory.db"
            create_presentation_database(database)
            rows = list_items(database)
            self.assertEqual(len(rows), 30)
            self.assertLessEqual(max(row["quantity"] for row in rows), 50)

            accounts = {}
            for login, role in (
                ("demo-admin", "Admin"),
                ("demo-student", "Student"),
                ("demo-faculty", "Faculty"),
            ):
                account = authenticate(database, login, DEMO_PASSWORD)
                assert account is not None
                self.assertEqual(account.role, role)
                accounts[role] = account

            self.assertEqual(len(list_active_loans(database)), 2)
            self.assertEqual(
                [
                    row["borrower_name"]
                    for row in list_ready_requests(database, 1)
                ],
                ["Demo Student"],
            )

            self.assertEqual(
                len(list_pickup_board(database, owner_account_id=None)), 1
            )
            self.assertEqual(
                len(
                    list_pickup_board(
                        database,
                        owner_account_id=accounts["Student"].account_id,
                    )
                ),
                1,
            )
            self.assertEqual(
                list_pickup_board(
                    database, owner_account_id=accounts["Faculty"].account_id
                ),
                [],
            )
            statistics = read_inventory_statistics(database)
            self.assertEqual(statistics.borrowed_units, 2)
            self.assertEqual(
                statistics.most_borrowed[0], ("Bench Power Supply", 2)
            )
            self.assertGreater(statistics.utilization or 0, 0)
