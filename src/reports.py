"""Export inventory and loan history to CSV."""

import csv
from datetime import UTC, date, datetime, time, timedelta
from operator import itemgetter
from pathlib import Path
from sqlite3 import Row
from tempfile import NamedTemporaryFile

from .app_time import PHILIPPINE_TIME
from .dsa.binary_search import lower_bound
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


def export_loan_history_csv(
    db_path: Path,
    destination: Path,
    *,
    date_range: tuple[date, date] | None = None,
) -> None:
    """Write loans in timestamp order, optionally within inclusive PHT dates.

    Sorting n rows takes O(n log n) time and O(n) space. Locating the
    range after sorting takes O(log n), then k selected rows are copied
    in O(k) time. Database reads and writing the CSV have separate costs.
    """
    if date_range is not None and date_range[0] > date_range[1]:
        raise ValueError(
            "The From date must be on or before the Through date."
        )

    rows = merge_sort(
        list_loan_history(db_path),
        key=lambda row: (row["borrowed_at"], row["loan_id"]),
    )
    if date_range is not None:
        first_day, last_day = date_range
        rows = _loans_in_date_range(rows, first_day, last_day)
    _save_csv(destination, _LOAN_COLUMNS, rows)


def _loans_in_date_range(
    rows: list[Row], first_day: date, last_day: date
) -> list[Row]:
    """Find the half-open UTC interval matching the selected PHT dates."""
    borrowed_at = itemgetter("borrowed_at")
    first_index = 0
    if first_day > date.min:
        first_utc = datetime.combine(
            first_day, time.min, PHILIPPINE_TIME
        ).astimezone(UTC)
        first_index = lower_bound(
            rows, _sqlite_timestamp(first_utc), key=borrowed_at
        )

    # Advance in UTC so even the last representable PHT day works.
    last_utc = datetime.combine(
        last_day, time.max, PHILIPPINE_TIME
    ).astimezone(UTC)
    end_utc = last_utc + timedelta(microseconds=1)
    end_index = lower_bound(rows, _sqlite_timestamp(end_utc), key=borrowed_at)
    return rows[first_index:end_index]


def _sqlite_timestamp(utc_time: datetime) -> str:
    """Format a UTC boundary like SQLite's stored borrowing timestamps."""
    return utc_time.replace(tzinfo=None).isoformat(" ", timespec="seconds")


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
