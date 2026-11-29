"""Initialize SQLite and preserve the existing storage imports."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .inventory_db import ItemDraft, add_item, get_item, list_items
from .loans_db import LoanDraft, borrow_item, return_item

__all__ = [
    "ItemDraft",
    "LoanDraft",
    "add_item",
    "borrow_item",
    "get_item",
    "init_db",
    "list_items",
    "return_item",
]


def init_db(db_path: Path) -> None:
    """
    Create the SQLite database and apply the bundled schema.

    Create missing parent directories and preserve saved items.
    With a fixed schema, initialization takes O(1) time for
    n stored items.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)

    schema_path = Path(__file__).with_name("schema.sql")
    schema_sql = schema_path.read_text(encoding="utf-8")

    with closing(sqlite3.connect(db_path)) as connection:
        connection.executescript(schema_sql)
        # Serialize column migrations when two app launches open older data.
        connection.execute("BEGIN IMMEDIATE")
        column_rows = connection.execute("PRAGMA table_info(items)").fetchall()
        column_names = [row[1] for row in column_rows]
        if "image_filename" not in column_names:
            connection.execute(
                "ALTER TABLE items ADD COLUMN image_filename TEXT"
            )
        waitlist_columns = connection.execute(
            "PRAGMA table_info(waitlist_requests)"
        ).fetchall()
        waitlist_column_names = [row[1] for row in waitlist_columns]
        if "promotion_loan_id" not in waitlist_column_names:
            connection.execute(
                "ALTER TABLE waitlist_requests ADD COLUMN "
                "promotion_loan_id INTEGER REFERENCES loans(loan_id)"
            )
        if "pickup_loan_id" not in waitlist_column_names:
            connection.execute(
                "ALTER TABLE waitlist_requests ADD COLUMN "
                "pickup_loan_id INTEGER REFERENCES loans(loan_id)"
            )
        # Leave pre-login records in the Admin workflow unless assigned explicitly.
        loan_columns = connection.execute(
            "PRAGMA table_info(loans)"
        ).fetchall()
        if not any(row[1] == "owner_account_id" for row in loan_columns):
            connection.execute(
                "ALTER TABLE loans ADD COLUMN owner_account_id "
                "INTEGER REFERENCES accounts(account_id)"
            )
        if "owner_account_id" not in waitlist_column_names:
            connection.execute(
                "ALTER TABLE waitlist_requests ADD COLUMN owner_account_id "
                "INTEGER REFERENCES accounts(account_id)"
            )
        connection.commit()
