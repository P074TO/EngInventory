"""Export inventory and loan history to CSV."""

import csv
from pathlib import Path
from sqlite3 import Row
from tempfile import NamedTemporaryFile

from .dsa.merge_sort import merge_sort
from .inventory_db import list_items
from .loans_db import list_loan_history

_INVENTORY_COLUMNS = (
    ("Item ID", "item_id"),
    ("Name", "name"),
    ("Category", "category"),
    ("Manufacturer", "manufacturer"),
    ("Model", "model"),
    ("Serial Number", "serial_no"),
    ("Quantity", "quantity"),
    ("Good", "good_quantity"),
    ("Damaged", "damaged_quantity"),
    ("Lost", "lost_quantity"),
    ("Available", "available_quantity"),
    ("Storage Location", "storage_location"),
    ("Date Acquired", "date_acquired"),
)

_LOAN_COLUMNS = (
    ("Loan ID", "loan_id"),
    ("Item ID", "item_id"),
    ("Item", "item_name"),
    ("Borrower ID", "borrower_id"),
    ("Borrower Name", "borrower_name"),
    ("Borrower Role", "borrower_role"),
    ("Purpose", "purpose"),
    ("Borrowed At (UTC)", "borrowed_at"),
    ("Due Date", "due_date"),
    ("Returned At (UTC)", "returned_at"),
    ("Return Condition", "return_condition"),
    ("Status", "status"),
)


def export_inventory_csv(db_path: Path, destination: Path) -> None:
    """Write the current inventory in case-insensitive name order.

    Sorting n rows takes O(n log n) time and O(n) space for bounded
    keys, plus database access and time proportional to the CSV size.
    """
    rows = merge_sort(
        list_items(db_path),
        key=lambda row: (row["name"].casefold(), row["item_id"]),
    )
    _save_csv(destination, _INVENTORY_COLUMNS, rows)


def export_loan_history_csv(db_path: Path, destination: Path) -> None:
    """Write all loans in borrowing timestamp order, earliest first.

    Sorting n rows takes O(n log n) time and O(n) space, plus
    database access and time proportional to the CSV size.
    """
    rows = merge_sort(
        list_loan_history(db_path),
        key=lambda row: (row["borrowed_at"], row["loan_id"]),
    )
    _save_csv(destination, _LOAN_COLUMNS, rows)


def _save_csv(
    destination: Path, columns: tuple[tuple[str, str], ...], rows: list[Row]
) -> None:
    """Replace the selected file after the complete CSV is written."""
    if destination.suffix.lower() != ".csv":
        raise ValueError("Choose a filename ending in .csv.")

    temporary_path: Path | None = None
    try:
        # A sibling file lets replace publish the CSV as one operation.
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            dir=destination.parent,
            prefix=".enginventory-",
            delete=False,
        ) as output:
            temporary_path = Path(output.name)
            writer = csv.writer(output)
            writer.writerow(label for label, _ in columns)
            for row in rows:
                writer.writerow(row[field] for _, field in columns)
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
