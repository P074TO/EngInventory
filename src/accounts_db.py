"""Create local accounts and verify passwords for offline sign-in."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from pathlib import Path
from secrets import token_bytes

_PASSWORD_ITERATIONS = 600_000
_MIN_PASSWORD_LENGTH = 15
_MAX_PASSWORD_BYTES = 1024


@dataclass(frozen=True, slots=True)
class Account:
    """Hold the identity and role returned by account operations."""

    account_id: int
    login_name: str
    display_name: str
    role: str
    school_id: str | None


@dataclass(frozen=True, slots=True)
class AccountDraft:
    """Hold the fields needed to create an account."""

    login_name: str
    display_name: str
    role: str
    school_id: str | None = None


def first_admin_required(db_path: Path) -> bool:
    """Check whether initial Admin setup is needed in O(1) row reads."""
    with closing(sqlite3.connect(db_path)) as connection:
        return (
            connection.execute("SELECT 1 FROM accounts LIMIT 1").fetchone()
            is None
        )


def borrower_account(
    connection: sqlite3.Connection,
    actor: Account | None,
    school_id: object,
    role: object,
) -> Account | None:
    """Resolve a borrower inside a write transaction using indexed lookup."""
    cursor = connection.cursor()
    cursor.row_factory = sqlite3.Row
    if actor is not None and actor.role != "Admin":
        row = cursor.execute(
            "SELECT account_id, login_name, display_name, role, school_id "
            "FROM accounts WHERE account_id = ? AND login_name = ? "
            "AND role IN ('Student', 'Faculty')",
            (actor.account_id, actor.login_name),
        ).fetchone()
        if row is None:
            raise ValueError("This borrower account is unavailable.")
    elif isinstance(school_id, str) and isinstance(role, str):
        row = cursor.execute(
            "SELECT account_id, login_name, display_name, role, school_id "
            "FROM accounts WHERE school_id = ? AND role = ?",
            (school_id.strip(), role.strip()),
        ).fetchone()
    else:
        return None
    return Account(*row) if row is not None else None


def borrower_scope(actor: Account | None) -> int | None:
    """Return the owner ID for a borrower session in O(1) time."""
    return (
        actor.account_id
        if actor is not None and actor.role != "Admin"
        else None
    )


def create_first_admin(
    db_path: Path, *, login_name: str, display_name: str, password: str
) -> Account:
    """Create the initial Admin if no account exists.

    Setup takes O(i) hashing work and O(1) row reads for i iterations.
    """
    draft = AccountDraft(login_name, display_name, "Admin")
    return _register_account(db_path, draft, password, admin=None)


def register_borrower(
    db_path: Path, admin: Account, draft: AccountDraft, password: str
) -> Account:
    """Create a Student or Faculty account for a signed-in Admin.

    Take O(log n + i) time for n accounts and i hashing iterations.
    """
    if admin.role != "Admin":
        raise PermissionError(
            "An Admin account is required to register a borrower."
        )
    if draft.role not in ("Student", "Faculty"):
        raise ValueError("Borrower roles must be Student or Faculty.")
    return _register_account(db_path, draft, password, admin=admin)


def authenticate(
    db_path: Path, login_name: str, password: str
) -> Account | None:
    """Verify a login and return its account, or None for invalid credentials.

    Take O(log n + i) time for n accounts and i hashing iterations.
    """
    login = login_name.strip().casefold()
    if not login or len(password) > _MAX_PASSWORD_BYTES:
        return None
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > _MAX_PASSWORD_BYTES:
        return None

    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            """
            SELECT account_id, login_name, display_name, role, school_id,
                   password_salt, password_hash, password_iterations
            FROM accounts
            WHERE login_name = ?
            """,
            (login,),
        ).fetchone()

    # Run PBKDF2 for unknown logins as well as wrong passwords.
    salt = row["password_salt"] if row is not None else bytes(16)
    iterations = (
        row["password_iterations"] if row is not None else _PASSWORD_ITERATIONS
    )
    expected = row["password_hash"] if row is not None else bytes(32)
    derived = pbkdf2_hmac("sha256", password_bytes, salt, iterations)
    if not compare_digest(derived, expected) or row is None:
        return None

    return Account(
        row["account_id"],
        row["login_name"],
        row["display_name"],
        row["role"],
        row["school_id"],
    )


def _register_account(
    db_path: Path, draft: AccountDraft, password: str, *, admin: Account | None
) -> Account:
    """Validate the draft and save a salted password hash."""
    login = draft.login_name.strip().casefold()
    display_name = draft.display_name.strip()
    school_id = (draft.school_id or "").strip() or None
    if not login or not display_name:
        raise ValueError("Login name and display name are required.")
    if draft.role != "Admin" and school_id is None:
        raise ValueError("School ID is required for a borrower account.")
    if len(password) < _MIN_PASSWORD_LENGTH:
        raise ValueError("Use a password with at least 15 characters.")
    if len(password) > _MAX_PASSWORD_BYTES:
        raise ValueError("The password is too long.")
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > _MAX_PASSWORD_BYTES:
        raise ValueError("The password is too long.")

    salt = token_bytes(16)
    password_hash = pbkdf2_hmac(
        "sha256", password_bytes, salt, _PASSWORD_ITERATIONS
    )

    with closing(sqlite3.connect(db_path)) as connection:
        # Check setup status or the saved role under the same write lock as the insert.
        connection.execute("BEGIN IMMEDIATE")
        if admin is None:
            if connection.execute("SELECT 1 FROM accounts LIMIT 1").fetchone():
                raise ValueError("Initial Admin setup is already complete.")
        elif not connection.execute(
            """
            SELECT 1 FROM accounts
            WHERE account_id = ? AND login_name = ? AND role = 'Admin'
            """,
            (admin.account_id, admin.login_name),
        ).fetchone():
            raise PermissionError(
                "An Admin account is required to register a borrower."
            )

        cursor = connection.execute(
            """
            INSERT INTO accounts (
                login_name, display_name, role, school_id,
                password_salt, password_hash, password_iterations
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT DO NOTHING
            """,
            (
                login,
                display_name,
                draft.role,
                school_id,
                salt,
                password_hash,
                _PASSWORD_ITERATIONS,
            ),
        )
        if cursor.rowcount == 0:
            if connection.execute(
                "SELECT 1 FROM accounts WHERE login_name = ?", (login,)
            ).fetchone():
                raise ValueError("This login name is already in use.")
            raise ValueError("This School ID is already registered.")
        account_id = cursor.lastrowid
        assert account_id is not None
        connection.commit()

    return Account(account_id, login, display_name, draft.role, school_id)
