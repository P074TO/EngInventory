"""Store and retrieve inventory items and their photo filenames."""

import shutil
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from uuid import uuid4

# A damaged or lost unit stays unavailable after its loan closes.
_UNAVAILABLE_LOAN_SQL = (
    "(returned_at IS NULL OR return_condition IN ('Damaged', 'Lost'))"
)

_AVAILABLE_QUANTITY_SQL = f"""
    MAX(0, items.quantity - (
        SELECT COUNT(*)
        FROM loans
        WHERE loans.item_id = items.item_id AND {_UNAVAILABLE_LOAN_SQL}
    ) - (
        SELECT COUNT(*)
        FROM waitlist_requests
        WHERE waitlist_requests.item_id = items.item_id
          AND promotion_loan_id IS NOT NULL AND pickup_loan_id IS NULL
    ))
"""


@dataclass
class ItemDraft:
    """Hold item details and an optional source path for a photo."""

    name: str
    category: str
    manufacturer: str
    model: str
    serial_no: str
    condition: str
    storage_location: str
    quantity: int
    date_acquired: date
    photo_path: Path | None = None


def add_item(db_path: Path, draft: ItemDraft) -> int:
    """
    Save an inventory item and return its generated ID.

    If a photo is supplied, copy it and store its filename. Remove the
    new copy if the save fails. Raise ValueError for invalid fields or
    a duplicate serial number.

    Validation is linear in the input text length. For bounded field
    lengths, database work takes O(log n) time for n items.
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

    created_image_path: Path | None = None

    with closing(sqlite3.connect(db_path)) as connection:
        try:
            cursor = connection.execute(insert_sql, values)
            row_count = cursor.rowcount
            # A duplicate serial skips this insert, so rowcount is zero.
            if row_count == 0:
                raise ValueError(
                    "An item with this serial number already exists."
                )
            item_id = cursor.lastrowid
            if item_id is None:
                raise RuntimeError("SQLite did not return a new item ID")
            if draft.photo_path:
                images_dir = db_path.parent / "images"
                file_suffix = draft.photo_path.suffix.lower()
                image_filename = f"{item_id}_{uuid4().hex[:8]}{file_suffix}"
                image_path = images_dir / image_filename
                images_dir.mkdir(parents=True, exist_ok=True)
                with (
                    open(draft.photo_path, "rb") as src,
                    open(image_path, "xb") as dst,
                ):
                    # Track this file only after exclusive creation.
                    created_image_path = image_path
                    shutil.copyfileobj(src, dst)
                connection.execute(
                    "UPDATE items SET image_filename = ? WHERE item_id = ?",
                    (image_filename, item_id),
                )
            connection.commit()
        except Exception:
            if created_image_path:
                created_image_path.unlink(missing_ok=True)
            raise

    return item_id


def list_items(db_path: Path) -> list[sqlite3.Row]:
    """Return browse rows with category, serial, availability, and photo data.

    Count unavailable units and Ready holds by item before joining them
    to the inventory. Without a supporting index, grouping m loan
    records can take O(m log m) time. Fetching n rows uses O(n)
    Python space.
    """
    select_sql = f"""
        SELECT
            items.item_id,
            items.name,
            items.quantity,
            items.condition,
            items.storage_location,
            items.image_filename,
            MAX(0, items.quantity
                - COALESCE(unavailable_loans.loan_count, 0)
                - COALESCE(ready_requests.ready_count, 0)
            ) AS available_quantity,
            items.serial_no,
            items.category
        FROM items
        LEFT JOIN (
            SELECT item_id, COUNT(*) AS loan_count
            FROM loans
            WHERE {_UNAVAILABLE_LOAN_SQL}
            GROUP BY item_id
        ) AS unavailable_loans ON unavailable_loans.item_id = items.item_id
        LEFT JOIN (
            SELECT item_id, COUNT(*) AS ready_count
            FROM waitlist_requests
            WHERE promotion_loan_id IS NOT NULL AND pickup_loan_id IS NULL
            GROUP BY item_id
        ) AS ready_requests ON ready_requests.item_id = items.item_id
    """

    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()
        cursor.execute(select_sql)
        return cursor.fetchall()


def get_available_quantity(
    connection: sqlite3.Connection, item_id: int
) -> int | None:
    """Read availability on the caller's connection, or None if missing."""
    select_sql = f"""
        SELECT {_AVAILABLE_QUANTITY_SQL}
        FROM items
        WHERE items.item_id = ?
    """
    row = connection.execute(select_sql, (item_id,)).fetchone()
    return row[0] if row is not None else None


def get_item(db_path: Path, item_id: int) -> sqlite3.Row | None:
    """
    Return an item with its available quantity, or None if missing.

    Subtract active loans, damaged and lost returns, and Ready holds.
    The item and waitlist lookups use indexes. Counting unavailable
    units scans the loans table with the current schema.
    """
    select_sql = f"""
        SELECT
            items.item_id,
            items.name,
            items.quantity,
            items.condition,
            items.storage_location,
            items.image_filename,
            {_AVAILABLE_QUANTITY_SQL} AS available_quantity
        FROM items
        WHERE items.item_id = ?
    """
    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()
        cursor.execute(select_sql, (item_id,))
        return cursor.fetchone()
