"""Read and record inventory loans and returns."""

import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path

from .accounts_db import Account, borrower_account, borrower_scope
from .audit import record_event, sync_audit_log
from .dsa.linked_list import LinkedList
from .dsa.min_heap import MinHeap
from .inventory_db import get_available_quantity, get_stock_balance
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


@dataclass
class PickupDraft:
    """Hold the confirmation and loan details for a Ready request."""

    request_id: int
    borrower_id: str
    purpose: str
    due_date: date


def borrow_item(
    db_path: Path, draft: LoanDraft, *, actor: Account | None = None
) -> int:
    """
    Record a loan for one available unit and return its ID.

    Raise ValueError for invalid input, a missing item, or no stock.
    With bounded input lengths, this takes O(log n + m) time for n items
    and m loans. Counting unavailable units scans the loans table.
    """
    with closing(sqlite3.connect(db_path)) as connection:
        # SQLite's foreign-key setting applies per connection.
        connection.execute("PRAGMA foreign_keys = ON")
        # Lock before checking stock to protect the last available unit.
        connection.execute("BEGIN IMMEDIATE")
        owner = borrower_account(
            connection, actor, draft.borrower_id, draft.borrower_role
        )
        if owner is not None:
            draft = replace(
                draft,
                borrower_id=owner.school_id or "",
                borrower_name=owner.display_name,
                borrower_role=owner.role,
            )
        values = _loan_values(draft)
        values["owner_account_id"] = (
            owner.account_id if owner is not None else None
        )

        available = get_available_quantity(connection, draft.item_id)
        if available is None:
            raise ValueError("Item not found.")
        if available <= 0:
            raise ValueError("No units are available for this item.")

        loan_id = _insert_loan(connection, values)
        record_event(connection, actor, "borrow", loan_id)

        connection.commit()

    sync_audit_log(db_path)
    return loan_id


def pick_up_waitlist_request(
    db_path: Path, draft: PickupDraft, *, actor: Account | None = None
) -> int:
    """Convert one Ready hold to a loan for the matching borrower ID."""
    if type(draft.request_id) is not int or draft.request_id <= 0:
        raise ValueError("Request ID must be a positive whole number.")

    borrower_id = (
        draft.borrower_id.strip() if isinstance(draft.borrower_id, str) else ""
    )
    owner_id = borrower_scope(actor)
    if owner_id is None and not borrower_id:
        raise ValueError("Borrower ID is required.")

    select_sql = """
        SELECT item_id, borrower_id, borrower_name, borrower_role, owner_account_id
        FROM waitlist_requests
        WHERE request_id = ?
          AND promotion_loan_id IS NOT NULL AND pickup_loan_id IS NULL
    """
    update_sql = """
        UPDATE waitlist_requests
        SET pickup_loan_id = ?
        WHERE request_id = ? AND pickup_loan_id IS NULL
    """

    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        # Protect the hold from a second pickup while creating the loan.
        connection.execute("BEGIN IMMEDIATE")
        request = connection.execute(
            select_sql, (draft.request_id,)
        ).fetchone()
        if request is None or (
            owner_id is not None and request["owner_account_id"] != owner_id
        ):
            raise ValueError("This request is no longer ready for pickup.")
        if owner_id is None and borrower_id != request["borrower_id"]:
            raise ValueError("Borrower ID does not match this ready request.")

        # Older reservations can exceed the Good units still in circulation.
        available_for_pickup = get_available_quantity(
            connection, request["item_id"], include_reserved=True
        )
        if not available_for_pickup:
            raise ValueError("No Good units are available for this pickup.")

        loan = LoanDraft(
            item_id=request["item_id"],
            borrower_id=request["borrower_id"],
            borrower_name=request["borrower_name"],
            borrower_role=request["borrower_role"],
            purpose=draft.purpose,
            due_date=draft.due_date,
        )
        values = _loan_values(loan)
        values["owner_account_id"] = request["owner_account_id"]
        loan_id = _insert_loan(connection, values)
        cursor = connection.execute(update_sql, (loan_id, draft.request_id))
        if cursor.rowcount != 1:
            raise RuntimeError("The pickup could not be recorded.")
        record_event(connection, actor, "borrow", loan_id)
        connection.commit()

    sync_audit_log(db_path)
    return loan_id


def _loan_values(draft: LoanDraft) -> dict[str, object]:
    """Validate loan inputs and prepare values for SQLite."""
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
    return values


def _insert_loan(
    connection: sqlite3.Connection, values: dict[str, object]
) -> int:
    """Insert a validated loan on the caller's connection."""
    insert_sql = """
        INSERT INTO loans (
            item_id, borrower_id, borrower_name, purpose, borrower_role,
            due_date, owner_account_id
        )
        VALUES (
            :item_id, :borrower_id, :borrower_name, :purpose, :borrower_role,
            :due_date, :owner_account_id
        )
        """
    cursor = connection.execute(insert_sql, values)
    loan_id = cursor.lastrowid
    if loan_id is None:
        raise RuntimeError("SQLite did not return a new loan ID.")
    return loan_id


def list_active_loans(
    db_path: Path,
    item_id: int | None = None,
    *,
    owner_account_id: int | None = None,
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
    if owner_account_id is not None:
        select_sql += " AND owner_account_id = ?"
        parameters += (owner_account_id,)
    select_sql += " ORDER BY due_date, loan_id"

    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(select_sql, parameters).fetchall()


def list_loan_history(db_path: Path) -> list[sqlite3.Row]:
    """Read active and returned loans with item names for export.

    For m loans and n items, the query takes O(m log n) time with
    primary-key lookups and uses O(m) space for the result.
    """
    select_sql = """
        SELECT loans.loan_id, loans.item_id, items.name AS item_name,
               loans.borrower_id, loans.borrower_name, loans.borrower_role,
               loans.purpose, loans.borrowed_at, loans.due_date,
               loans.returned_at, loans.return_condition,
               CASE WHEN loans.returned_at IS NULL THEN 'Active'
                    ELSE 'Returned' END AS status
        FROM loans
        LEFT JOIN items ON items.item_id = loans.item_id
    """
    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(select_sql).fetchall()


def list_overdue_loans(db_path: Path, today: date) -> list[sqlite3.Row]:
    """Return open loans due before today, earliest due date first.

    Scan m loans with the current schema and join matching items by
    primary key. Heap ordering k matches takes O(k log k) time
    and O(k) space.
    """
    select_sql = """
        SELECT loans.loan_id, items.name AS item_name, loans.borrower_name,
               loans.due_date,
               CAST(julianday(:today) - julianday(loans.due_date) AS INTEGER)
                   AS days_overdue
        FROM loans
        JOIN items ON items.item_id = loans.item_id
        WHERE loans.returned_at IS NULL
          AND loans.due_date < :today
          -- A malformed legacy date cannot establish that a loan is overdue.
          AND date(loans.due_date, '+0 days') = loans.due_date
    """
    heap = MinHeap[tuple[str, int], sqlite3.Row]()
    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(select_sql, {"today": today.isoformat()})
        # ISO due dates sort in chronological order as text.
        heap.heapify(((row["due_date"], row["loan_id"]), row) for row in rows)

    ordered: list[sqlite3.Row] = []
    while not heap.is_empty():
        ordered.append(heap.extract_min())
    return ordered


def load_active_loan_list(
    db_path: Path, *, owner_account_id: int | None = None
) -> LinkedList[sqlite3.Row]:
    """Load a linked list of saved open loans in due-date order."""
    active_loans = LinkedList[sqlite3.Row]()
    for loan in list_active_loans(db_path, owner_account_id=owner_account_id):
        active_loans.insert(loan["loan_id"], loan)
    return active_loans


def return_item(
    db_path: Path,
    loan_id: int,
    return_condition: str,
    *,
    actor: Account | None = None,
) -> None:
    """
    Record a return and promote the first waiter if a Good unit is free.

    Raise ValueError for invalid input or a loan that is not active.
    Damaged and Lost returns stay out of available stock. A Good return
    and any resulting waitlist promotion commit together.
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
          AND (? IS NULL OR owner_account_id = ?)
    """

    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        # Keep the returned unit from being borrowed before promotion.
        connection.execute("BEGIN IMMEDIATE")
        owner_id = borrower_scope(actor)
        cursor = connection.execute(
            update_sql, (condition, loan_id, owner_id, owner_id)
        )
        if cursor.rowcount == 0:
            raise ValueError("Active loan not found.")

        if condition == "Good":
            returned_loan = connection.execute(
                "SELECT item_id FROM loans WHERE loan_id = ?", (loan_id,)
            ).fetchone()
            assert returned_loan is not None
            promote_next_request(connection, returned_loan[0], loan_id)

        record_event(connection, actor, "return", loan_id)
        connection.commit()

    sync_audit_log(db_path)


def undo_return(
    db_path: Path, loan_id: int, *, actor: Account | None = None
) -> None:
    """Reopen a closed loan and restore any uncollected hold to the queue.

    Raise ValueError if the return cannot be reversed safely. The caller
    selects which return to undo. The stock check scans O(m) loans with
    the current schema and reads the item's waitlist records.
    """
    if actor is not None and actor.role != "Admin":
        raise ValueError("An Admin account is required to undo a return.")
    if type(loan_id) is not int or loan_id <= 0:
        raise ValueError("Loan ID must be a positive whole number.")

    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        # Keep pickup and borrowing from changing stock during the reversal.
        connection.execute("BEGIN IMMEDIATE")
        returned = connection.execute(
            "SELECT item_id FROM loans "
            "WHERE loan_id = ? AND returned_at IS NOT NULL",
            (loan_id,),
        ).fetchone()
        if returned is None:
            raise ValueError("This loan has no return to undo.")
        item_id = returned[0]

        promotions = connection.execute(
            "SELECT request_id, pickup_loan_id FROM waitlist_requests "
            "WHERE item_id = ? AND promotion_loan_id = ?",
            (item_id, loan_id),
        ).fetchmany(2)
        if len(promotions) > 1:
            raise ValueError("This return has conflicting waitlist records.")
        if promotions:
            request_id, pickup_loan_id = promotions[0]
            if pickup_loan_id is not None:
                raise ValueError(
                    "The reservation from this return was already picked up."
                )
            # Retaining the request ID restores its original FIFO position.
            connection.execute(
                "UPDATE waitlist_requests SET promotion_loan_id = NULL "
                "WHERE request_id = ?",
                (request_id,),
            )

        connection.execute(
            "UPDATE loans SET returned_at = NULL, return_condition = NULL "
            "WHERE loan_id = ?",
            (loan_id,),
        )
        # Reopening also clears any Damaged or Lost deduction in the stock query.
        balance = get_stock_balance(connection, item_id)
        if balance is None or balance < 0:
            raise ValueError("There is no unit available to reopen this loan.")

        record_event(connection, actor, "undo_return", loan_id)
        connection.commit()
    sync_audit_log(db_path)
