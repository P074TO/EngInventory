"""Save waitlist requests and rebuild an item's FIFO queue."""

import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path

from .dsa.queue import Queue
from .inventory_db import get_available_quantity


@dataclass
class WaitlistDraft:
    """Hold the item and borrower details for one waitlist request."""

    item_id: int
    borrower_id: str
    borrower_name: str
    borrower_role: str


def join_waitlist(db_path: Path, draft: WaitlistDraft) -> int:
    """Save a request for an unavailable item and return its request ID.

    Check stock and insert on the same connection with a write lock.
    The active-loan count scans the loans table with the current schema.
    """
    if type(draft.item_id) is not int or draft.item_id <= 0:
        raise ValueError("Item ID must be a positive whole number.")

    values = asdict(draft)
    for field in ("borrower_id", "borrower_name", "borrower_role"):
        value = values[field]
        cleaned = value.strip() if isinstance(value, str) else ""
        if not cleaned:
            label = field.replace("_", " ").capitalize()
            raise ValueError(f"{label} is required.")
        values[field] = cleaned

    if values["borrower_role"] not in ("Faculty", "Student"):
        raise ValueError("Borrower role must be Faculty or Student.")

    insert_sql = """
        INSERT INTO waitlist_requests (
            item_id, borrower_id, borrower_name, borrower_role
        )
        VALUES (:item_id, :borrower_id, :borrower_name, :borrower_role)
    """

    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        # Borrow and Return must finish before this stock check can proceed.
        connection.execute("BEGIN IMMEDIATE")

        available = get_available_quantity(connection, draft.item_id)
        if available is None:
            raise ValueError("Item not found.")
        if available > 0:
            raise ValueError("This item is available to borrow.")

        cursor = connection.execute(insert_sql, values)
        request_id = cursor.lastrowid
        if request_id is None:
            raise RuntimeError("SQLite did not return a waitlist request ID.")

        connection.commit()
        return request_id


def load_waitlist(db_path: Path, item_id: int) -> Queue[sqlite3.Row]:
    """Build an item's queue from saved requests in arrival order.

    The index finds the item in O(log n) time for n saved requests.
    Enqueuing k matches takes O(k) time and space.
    """
    select_sql = """
        SELECT request_id, item_id, borrower_id, borrower_name,
               borrower_role, requested_at
        FROM waitlist_requests
        WHERE item_id = ?
        ORDER BY request_id
    """

    waitlist = Queue[sqlite3.Row]()
    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        for request in connection.execute(select_sql, (item_id,)):
            waitlist.enqueue(request)
    return waitlist


def count_waitlist_requests(db_path: Path, item_id: int) -> int:
    """Count the saved requests for one item using its waitlist index."""
    select_sql = "SELECT COUNT(*) FROM waitlist_requests WHERE item_id = ?"
    with closing(sqlite3.connect(db_path)) as connection:
        row = connection.execute(select_sql, (item_id,)).fetchone()
    assert row is not None
    return row[0]
