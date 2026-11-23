"""SQLiite setup and inventory item storage."""

from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
import sqlite3
from uuid import uuid4
import shutil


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
    """
    Return saved items for display in the inventory table.

    Fetching n items takes O(n) time and O(n) space. The returned
    rows include the optional photo filename.
    """
    select_sql = """
        SELECT item_id, name, quantity, condition,
        storage_location, image_filename
        FROM items
    """

    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()
        cursor.execute(select_sql)
        return cursor.fetchall()


def get_item(db_path: Path, item_id: int) -> sqlite3.Row | None:
    """
    Return an inventory item by ID, or None if it is missing.

    The indexed primary-key lookup takes O(log n) time for n items.
    """
    select_sql = """
        SELECT item_id, name, quantity, condition,
        storage_location, image_filename
        FROM items
        WHERE item_id = ?
    """

    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()
        cursor.execute(select_sql, (item_id,))
        return cursor.fetchone()
