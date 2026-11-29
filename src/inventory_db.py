"""Store and retrieve inventory items and their photo filenames."""

import logging
import shutil
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from uuid import uuid4

from .accounts_db import Account
from .audit import record_event, sync_audit_log

# The item condition describes the stock at entry. Returns split Good stock.
# Use the same counts for browse, details, and lending decisions.
_STOCK_SQL = """
    WITH loan_counts AS (
        SELECT
            item_id,
            COUNT(*) FILTER (WHERE returned_at IS NULL) AS active_count,
            COUNT(*) FILTER (WHERE returned_at IS NOT NULL
                AND return_condition = 'Damaged') AS damaged_count,
            COUNT(*) FILTER (WHERE returned_at IS NOT NULL
                AND return_condition = 'Lost') AS lost_count
        FROM loans
        WHERE (returned_at IS NULL OR return_condition IN ('Damaged', 'Lost'))
        {related_filter}
        GROUP BY item_id
    ),
    ready_counts AS (
        SELECT item_id, COUNT(*) AS ready_count
        FROM waitlist_requests
        WHERE promotion_loan_id IS NOT NULL AND pickup_loan_id IS NULL
        {related_filter}
        GROUP BY item_id
    ),
    stock AS (
        SELECT
            items.item_id, items.name, items.quantity, items.condition,
            items.storage_location, items.image_filename, items.serial_no,
            items.category, items.manufacturer, items.model, items.date_acquired,
            COALESCE(loan_counts.active_count, 0) AS active_count,
            COALESCE(ready_counts.ready_count, 0) AS ready_count,
            CASE items.condition
                WHEN 'Damaged' THEN items.quantity
                WHEN 'Good' THEN COALESCE(loan_counts.damaged_count, 0)
                ELSE 0
            END AS damaged_count,
            CASE items.condition
                WHEN 'Lost' THEN items.quantity
                WHEN 'Good' THEN MIN(
                    items.quantity, COALESCE(loan_counts.lost_count, 0)
                )
                ELSE 0
            END AS lost_quantity
        FROM items
        LEFT JOIN loan_counts ON loan_counts.item_id = items.item_id
        LEFT JOIN ready_counts ON ready_counts.item_id = items.item_id
        {item_filter}
    ),
    condition_counts AS (
        -- Older loan histories may record more returns than acquired units.
        -- Count losses first, then damage, within the recorded quantity.
        SELECT *, MIN(damaged_count, quantity - lost_quantity)
            AS damaged_quantity
        FROM stock
    ),
    stock_balance AS (
        SELECT *,
            quantity - lost_quantity - damaged_quantity - active_count
                AS unloaned_good_quantity
        FROM condition_counts
    )
    SELECT
        item_id, name, quantity, condition, storage_location, image_filename,
        MAX(0, unloaned_good_quantity - ready_count) AS available_quantity,
        serial_no, category,
        quantity - lost_quantity - damaged_quantity AS good_quantity,
        damaged_quantity, lost_quantity, unloaned_good_quantity,
        unloaned_good_quantity - ready_count AS available_balance,
        manufacturer, model, date_acquired
    FROM stock_balance
"""

_CATALOG_STOCK_SQL = _STOCK_SQL.format(related_filter="", item_filter="")
_SINGLE_ITEM_STOCK_SQL = _STOCK_SQL.format(
    related_filter="AND item_id = :item_id",
    item_filter="WHERE items.item_id = :item_id",
)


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


def add_item(
    db_path: Path, draft: ItemDraft, *, actor: Account | None = None
) -> int:
    """
    Save an inventory item and return its generated ID.

    If a photo is supplied, copy it and store its filename. Remove the
    new copy if the save fails. Raise ValueError for invalid fields or
    a duplicate serial number.

    Validation is linear in the input text length. For bounded field
    lengths, database work takes O(log n) time for n items.
    """
    if actor is not None and actor.role != "Admin":
        raise ValueError("An Admin account is required to add an item.")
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
            record_event(connection, actor, "add", item_id)
            connection.commit()
        except Exception:
            if created_image_path:
                created_image_path.unlink(missing_ok=True)
            raise

    sync_audit_log(db_path)
    return item_id


def delete_item(db_path: Path, item_id: int, *, actor: Account) -> None:
    """Delete an unused catalog item and its files, preserving loan history."""
    if actor.role != "Admin":
        raise ValueError("An Admin account is required to delete an item.")

    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT image_filename FROM items WHERE item_id = ?", (item_id,)
        ).fetchone()
        if row is None:
            raise ValueError("Item not found.")
        try:
            connection.execute(
                "DELETE FROM items WHERE item_id = ?", (item_id,)
            )
        except sqlite3.IntegrityError as error:
            raise ValueError(
                "This item has loans or waitlist history."
            ) from error
        filename = row[0]
        shared_photo = connection.execute(
            "SELECT 1 FROM items WHERE image_filename = ? LIMIT 1", (filename,)
        ).fetchone()
        record_event(connection, actor, "delete", item_id)
        connection.commit()

    if (
        filename
        and not shared_photo
        and filename not in (".", "..")
        and not any(character in filename for character in ("/", "\\", ":"))
    ):
        for folder in ("images", "thumbnails"):
            try:
                (db_path.parent / folder / filename).unlink(missing_ok=True)
            except OSError as error:
                logging.getLogger(__name__).warning(
                    "Could not remove item photo: %s", error
                )
    sync_audit_log(db_path)


def list_items(db_path: Path) -> list[sqlite3.Row]:
    """Return one browse record per item with its condition counts.

    Build the stock counts before joining them to the inventory.
    Grouping m loan records can take O(m log m) time. Fetching n
    records uses O(n) Python space.
    """
    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(_CATALOG_STOCK_SQL).fetchall()


def get_available_quantity(
    connection: sqlite3.Connection,
    item_id: int,
    *,
    include_reserved: bool = False,
) -> int | None:
    """Read free Good stock or None if the item is missing.

    Pickup checks also count Good units already held for pickup.
    """
    balance = get_stock_balance(
        connection, item_id, include_reserved=include_reserved
    )
    return max(0, balance) if balance is not None else None


def get_stock_balance(
    connection: sqlite3.Connection,
    item_id: int,
    *,
    include_reserved: bool = False,
) -> int | None:
    """Read Good stock before clamping negative balances for display.

    Scan O(m) stored loans with the current schema. Expose a shortage
    to operations that must verify a proposed change before committing.
    """
    cursor = connection.cursor()
    cursor.row_factory = sqlite3.Row
    row = cursor.execute(
        _SINGLE_ITEM_STOCK_SQL, {"item_id": item_id}
    ).fetchone()
    column = (
        "unloaned_good_quantity" if include_reserved else "available_balance"
    )
    return row[column] if row is not None else None


def get_item(db_path: Path, item_id: int) -> sqlite3.Row | None:
    """
    Return an item with its condition counts, or None if missing.

    Good stock includes units on loan or held for pickup. Only free Good
    stock counts toward availability. With m loans and the current schema,
    counting this item's loans scans O(m) records.
    """
    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            _SINGLE_ITEM_STOCK_SQL, {"item_id": item_id}
        ).fetchone()
