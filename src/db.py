"""SQLiite setup and inventory item storage."""

import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path


@dataclass
class ItemDraft:
    """Hold the input fields for a new inventory item."""

    name: str
    category: str
    manufacturer: str
    model: str
    serial_no: str
    condition: str
    storage_location: str
    quantity: int
    date_acquired: date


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


def add_item(db_path: Path, draft: ItemDraft) -> int:
    """
    Validate and save an inventory item, then return its generated ID.

    Raise ValueError for invalid fields or a duplicate serial number.
    Validation is linear in the length of the input text. With bounded field
    lengths, the indexed SQLite insert takes O(log n) time for n stored items.
    """
    quantity = draft.quantity

    if type(quantity) is not int or quantity < 0:
        raise ValueError("Quantity must be a whole number of 0 or more.")

    values = asdict(draft)

    text_fields = [
        "name",
        "category",
        "manufacturer",
        "model",
        "serial_no",
        "condition",
        "storage_location",
    ]

    for key in text_fields:
        value = values[key]
        cleaned = value.strip() if isinstance(value, str) else ""

        if not cleaned:
            label = key.replace("_", " ").capitalize()
            raise ValueError(f"{label} is required.")

        values[key] = cleaned

    conditions = ["Good", "Damaged", "Lost"]

    if values["condition"] not in conditions:
        raise ValueError("Condition must be Good, Damaged, or Lost.")

    if type(draft.date_acquired) is date:
        values["date_acquired"] = draft.date_acquired.isoformat()
    else:
        raise ValueError("Date acquired must be a valid date.")

    insert_sql = """
        INSERT INTO items (
            name, category, manufacturer, model, serial_no,
            quantity, condition, storage_location, date_acquired
        )
        VALUES (
            :name, :category, :manufacturer, :model, :serial_no,
            :quantity, :condition, :storage_location, :date_acquired
        )
        ON CONFLICT (serial_no) DO NOTHING
    """

    with closing(sqlite3.connect(db_path)) as connection:
        cursor = connection.execute(insert_sql, values)
        row_count = cursor.rowcount
        # A duplicate serial skips this insert, so rowcount is zero.
        if row_count == 0:
            raise ValueError("An item with this serial number already exists.")
        item_id = cursor.lastrowid
        if item_id is None:
            raise RuntimeError("SQLite did not return a new item ID")
        connection.commit()

    return item_id


def list_items(db_path: Path) -> list[sqlite3.Row]:
    """
    Return saved items for display in the inventory table.

    Fetching n items takes O(n) time and O(n) space.
    """
    select_sql = """
        SELECT item_id, name, quantity, condition,
        storage_location
        FROM items
    """

    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()
        cursor.execute(select_sql)
        return cursor.fetchall()
