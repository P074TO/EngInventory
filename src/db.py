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
        # Keep two app launches from racing to add the photo column.
        connection.execute("BEGIN IMMEDIATE")
        column_rows = connection.execute("PRAGMA table_info(items)").fetchall()
        column_names = [row[1] for row in column_rows]
        if "image_filename" not in column_names:
            connection.execute(
                "ALTER TABLE items ADD COLUMN image_filename TEXT"
            )
        connection.commit()
