"""Verify local account creation, role checks, and password verification."""

import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from src.accounts_db import (
    Account,
    AccountDraft,
    authenticate,
    create_first_admin,
    first_admin_required,
    register_borrower,
)
from src.db import ItemDraft, add_item, get_item, init_db

_ADMIN_PASSWORD = "first admin test passphrase"
_BORROWER_PASSWORD = " shared café test passphrase "


class AccountTests(unittest.TestCase):
    """Exercise the account store against disposable SQLite databases."""

    def setUp(self) -> None:
        folder = self.enterContext(TemporaryDirectory())
        self.db_path = Path(folder) / "inventory.db"
        init_db(self.db_path)
        self.student = AccountDraft(
            "student", "Sample Student", "Student", "00123"
        )
        self.faculty = AccountDraft(
            "faculty", "Sample Faculty", "Faculty", "FAC-002"
        )

    def create_admin(self, login_name: str = "lab-admin") -> Account:
        """Create the initial administrator in the test database."""
        return create_first_admin(
            self.db_path,
            login_name=login_name,
            display_name="Sample Admin",
            password=_ADMIN_PASSWORD,
        )

    def test_first_admin_can_only_be_created_once(self) -> None:
        self.assertTrue(first_admin_required(self.db_path))
        admin = self.create_admin()

        self.assertEqual(admin.role, "Admin")
        self.assertIsNone(admin.school_id)
        self.assertFalse(first_admin_required(self.db_path))
        with self.assertRaisesRegex(ValueError, "already complete"):
            self.create_admin("another-admin")

        init_db(self.db_path)
        self.assertEqual(
            authenticate(self.db_path, " LAB-ADMIN ", _ADMIN_PASSWORD), admin
        )
        self.assertIsNone(
            authenticate(self.db_path, "lab-admin", "wrong password")
        )
        self.assertIsNone(
            authenticate(self.db_path, "missing", _ADMIN_PASSWORD)
        )

    def test_simultaneous_setup_creates_only_one_admin(self) -> None:
        def attempt(login_name: str) -> Account | None:
            try:
                return self.create_admin(login_name)
            except ValueError as error:
                self.assertIn("already complete", str(error))
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, ("admin-a", "admin-b")))
        self.assertEqual(sum(account is not None for account in outcomes), 1)

    def test_admin_registers_student_and_faculty_with_different_salts(
        self,
    ) -> None:
        admin = self.create_admin()
        student = register_borrower(
            self.db_path, admin, self.student, _BORROWER_PASSWORD
        )
        faculty = register_borrower(
            self.db_path, admin, self.faculty, _BORROWER_PASSWORD
        )
        self.assertEqual(
            (student.role, student.school_id), ("Student", "00123")
        )
        self.assertEqual(
            (faculty.role, faculty.school_id), ("Faculty", "FAC-002")
        )
        self.assertEqual(
            authenticate(self.db_path, "student", _BORROWER_PASSWORD), student
        )
        self.assertEqual(
            authenticate(self.db_path, "faculty", _BORROWER_PASSWORD), faculty
        )
        self.assertIsNone(
            authenticate(self.db_path, "student", _BORROWER_PASSWORD.strip())
        )

        with closing(sqlite3.connect(self.db_path)) as connection:
            credentials = connection.execute(
                "SELECT password_salt, password_hash, password_iterations "
                "FROM accounts WHERE role IN ('Student', 'Faculty')"
            ).fetchall()
        self.assertEqual(len(credentials), 2)
        self.assertNotEqual(credentials[0][0], credentials[1][0])
        self.assertNotEqual(credentials[0][1], credentials[1][1])
        for salt, password_hash, iterations in credentials:
            self.assertIsInstance(password_hash, bytes)
            self.assertEqual(
                (len(salt), len(password_hash), iterations), (16, 32, 600_000)
            )
        saved_bytes = self.db_path.read_bytes()
        self.assertNotIn(_BORROWER_PASSWORD.encode("utf-8"), saved_bytes)
        self.assertNotIn(_ADMIN_PASSWORD.encode("utf-8"), saved_bytes)

    def test_registration_requires_saved_admin_and_a_borrower_role(
        self,
    ) -> None:
        admin = self.create_admin()
        student = register_borrower(
            self.db_path, admin, self.student, _BORROWER_PASSWORD
        )
        for actor in (student, replace(student, role="Admin")):
            with self.subTest(actor=actor), self.assertRaises(PermissionError):
                register_borrower(
                    self.db_path, actor, self.faculty, _BORROWER_PASSWORD
                )
        with self.assertRaisesRegex(ValueError, "Student or Faculty"):
            register_borrower(
                self.db_path,
                admin,
                replace(self.faculty, role="Admin"),
                _BORROWER_PASSWORD,
            )
        self.assertIsNone(
            authenticate(self.db_path, "faculty", _BORROWER_PASSWORD)
        )

    def test_duplicate_logins_and_school_ids_are_rejected(self) -> None:
        admin = self.create_admin()
        register_borrower(
            self.db_path, admin, self.faculty, _BORROWER_PASSWORD
        )
        duplicates = (
            (replace(self.student, login_name=" FACULTY "), "login name"),
            (replace(self.student, school_id="fac-002"), "School ID"),
        )
        for draft, message in duplicates:
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(ValueError, message),
            ):
                register_borrower(
                    self.db_path, admin, draft, _BORROWER_PASSWORD
                )

    def test_registration_validates_school_id_and_password_length(
        self,
    ) -> None:
        admin = self.create_admin()
        with self.assertRaisesRegex(ValueError, "School ID is required"):
            register_borrower(
                self.db_path,
                admin,
                replace(self.student, school_id=" "),
                _BORROWER_PASSWORD,
            )
        with self.assertRaisesRegex(ValueError, "at least 15"):
            register_borrower(self.db_path, admin, self.student, "short")
        with self.assertRaisesRegex(ValueError, "too long"):
            register_borrower(self.db_path, admin, self.student, "é" * 513)

    def test_init_adds_accounts_to_an_existing_inventory_database(
        self,
    ) -> None:
        item_id = add_item(
            self.db_path,
            ItemDraft(
                name="Multimeter",
                category="Measurement",
                manufacturer="Demo",
                model="DM-100",
                serial_no="DEMO-001",
                condition="Good",
                storage_location="Cabinet A",
                quantity=1,
                date_acquired=date(2026, 11, 22),
            ),
        )
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("DROP TABLE accounts")
            connection.commit()

        init_db(self.db_path)
        self.assertTrue(first_admin_required(self.db_path))
        self.create_admin()
        item = get_item(self.db_path, item_id)
        assert item is not None
        self.assertEqual(item["name"], "Multimeter")
