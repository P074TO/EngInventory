"""Read and record inventory loans and returns."""

import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from .dsa.linked_list import LinkedList
from .inventory_db import get_available_quantity
from .waitlist_db import promote_next_request


@dataclass
class LoanDraft:
    """Hold the inputs for borrowing one unit of equipment."""

    item_id: int
    borrower_id: str
    borrower_name: str
    purpose: str
    borrower_role: str
    due_date: date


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
        connection.execute("PRAGMA foreign_keys = ON")
        # Lock before checking stock to protect the last available unit.
        connection.execute("BEGIN IMMEDIATE")

        available = get_available_quantity(connection, item_id)
        if available is None:
            raise ValueError("Item not found.")
        if available <= 0:
            raise ValueError("No units are available for this item.")

        cursor = connection.execute(insert_sql, values)
        loan_id = cursor.lastrowid
        if loan_id is None:
            raise RuntimeError("SQLite did not return a new loan ID.")

        connection.commit()

    return loan_id


def list_active_loans(
    db_path: Path, item_id: int | None = None
) -> list[sqlite3.Row]:
    """Return open loans ordered by due date, then loan ID.

    When item_id is provided, return only that item's open loans.
    Without a supporting index, SQLite scans m loans and sorts k matches
    in O(m + k log k) time. Fetching the rows uses O(k) Python space.
    """
    select_sql = """
        SELECT loan_id, borrower_id, borrower_name, due_date, item_id
        FROM loans
        WHERE returned_at IS NULL
    """
    parameters: tuple[int, ...] = ()
    if item_id is not None:
        select_sql += " AND item_id = ?"
        parameters = (item_id,)
    select_sql += " ORDER BY due_date, loan_id"

    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(select_sql, parameters).fetchall()


def load_active_loan_list(db_path: Path) -> LinkedList[sqlite3.Row]:
    """Load a linked list of saved open loans in due-date order."""
    active_loans = LinkedList[sqlite3.Row]()
    for loan in list_active_loans(db_path):
        active_loans.insert(loan["loan_id"], loan)
    return active_loans


def return_item(db_path: Path, loan_id: int, return_condition: str) -> None:
    """
    Record a return and promote the first waiter if a Good unit is free.

    Raise ValueError for invalid input or a loan that is not active.
    The return and any promotion commit together.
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
        connection.execute("PRAGMA foreign_keys = ON")
        # Keep the returned unit from being borrowed before promotion.
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute(update_sql, (condition, loan_id))
        if cursor.rowcount == 0:
            raise ValueError("Active loan not found.")

        if condition == "Good":
            returned_loan = connection.execute(
                "SELECT item_id FROM loans WHERE loan_id = ?", (loan_id,)
            ).fetchone()
            assert returned_loan is not None
            promote_next_request(connection, returned_loan[0], loan_id)

        connection.commit()
