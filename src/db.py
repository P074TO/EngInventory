"""SQLite setup and inventory item storage."""

import shutil
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from uuid import uuid4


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


@dataclass
class LoanDraft:
    """Hold the inputs for borrowing one unit of equipment."""

    item_id: int
    borrower_id: str
    borrower_name: str
    purpose: str
    borrower_role: str
    due_date: date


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


def borrow_item(db_path: Path, draft: LoanDraft) -> int:
    """
    Record a loan for one available unit and return its ID.

    Raise ValueError for invalid input, a missing item, or no stock.
    With bounded input lengths, this takes O(log n + m) time for n items
    and m loans. The active-loan count scans the table.
    """
    item_id = draft.item_id

    if type(item_id) is not int or item_id <= 0:
        raise ValueError("Item ID must be a positive whole number")

    values = asdict(draft)

    text_fields = [
        "borrower_id",
        "borrower_name",
        "purpose",
        "borrower_role",
    ]

    for key in text_fields:
        value = values[key]
        cleaned = value.strip() if isinstance(value, str) else ""

        if not cleaned:
            label = key.replace("_", " ").capitalize()
            raise ValueError(f"{label} is required.")

        values[key] = cleaned

    borrower_roles = ["Faculty", "Student"]

    if values["borrower_role"] not in borrower_roles:
        raise ValueError("Borrower Role must be Faculty or Student")

    if type(draft.due_date) is date:
        values["due_date"] = draft.due_date.isoformat()
    else:
        raise ValueError("Due date must be a valid date.")

    stock_sql = """
        SELECT quantity
        FROM items
        WHERE item_id = ?
        """

    active_loans_sql = """
        SELECT COUNT(*)
        FROM loans
        WHERE item_id = ? AND returned_at IS NULL
        """

    insert_sql = """
        INSERT INTO loans (
            item_id, borrower_id, borrower_name, purpose, borrower_role,
            due_date
        )
        VALUES (
            :item_id, :borrower_id, :borrower_name, :purpose, :borrower_role,
            :due_date
        )
        """

    with closing(sqlite3.connect(db_path)) as connection:
        # SQLite's foreign-key setting applies per connection.
        cursor = connection.execute("PRAGMA foreign_keys = ON")
        # Lock before checking stock to protect the last available unit.
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute(stock_sql, (item_id,))
        stock_row = cursor.fetchone()
        if stock_row is None:
            raise ValueError("Item not found.")
        else:
            total_stock = stock_row[0]

        cursor.execute(active_loans_sql, (item_id,))
        active_loans_row = cursor.fetchone()
        active_loans = active_loans_row[0]

        available = total_stock - active_loans
        if available <= 0:
            raise ValueError("No units are available for this item.")

        cursor.execute(insert_sql, values)
        loan_id = cursor.lastrowid
        if loan_id is None:
            raise RuntimeError("SQLite did not return a new loan ID.")

        connection.commit()

    return loan_id


def return_item(db_path: Path, loan_id: int, return_condition: str) -> None:
    """
    Mark an active loan as returned and record its condition.

    Raise ValueError for invalid input or a loan that is not active.
    The primary-key update takes O(log m) time for m loans.
    """
    if type(loan_id) is not int or loan_id <= 0:
        raise ValueError("Loan ID must be a positive whole number")

    return_conditions = ["Good", "Damaged", "Lost"]
    condition = (
        return_condition.strip() if isinstance(return_condition, str) else ""
    )

    if condition not in return_conditions:
        raise ValueError("Return condition must be Good, Damaged, or Lost.")

    # Preserve the original return record if the loan is already closed.
    update_sql = """
        UPDATE loans
        SET returned_at = datetime('now'), return_condition = ?
        WHERE loan_id = ? AND returned_at IS NULL
    """

    with closing(sqlite3.connect(db_path)) as connection:
        cursor = connection.execute(update_sql, (condition, loan_id))
        if cursor.rowcount == 0:
            raise ValueError("Active loan not found.")

        connection.commit()
