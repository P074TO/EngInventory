"""Smoke-test the application's Qt wiring with a temporary data directory."""

import os
import sqlite3
import sys
import unittest
from contextlib import closing, nullcontext
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from src.accounts_db import (
    Account,
    AccountDraft,
    authenticate,
    create_first_admin,
    first_admin_required,
    register_borrower,
)
from src.db import (
    ItemDraft,
    LoanDraft,
    add_item,
    borrow_item,
    init_db,
    return_item,
)
from src.inventory_db import list_items
from src.loans_db import list_active_loans, load_active_loan_list
from src.main import main
from src.waitlist_db import WaitlistDraft, join_waitlist, load_waitlist


class ApplicationTests(unittest.TestCase):
    """Drive the normal entry point and click the inventory actions."""

    @classmethod
    def setUpClass(cls) -> None:
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
            cls.app = QtWidgets.QApplication([])

    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory()))
        # Freeze the alert clock just past midnight in the Philippines.
        clock = self.enterContext(
            patch("src.ui.overdue_dialog.datetime", wraps=datetime)
        )
        instant = datetime(2026, 11, 24, 16, 1, tzinfo=UTC)
        clock.now.side_effect = lambda tz=None: instant.astimezone(tz or UTC)
        self.enterContext(patch.object(Path, "home", return_value=self.root))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "LOCALAPPDATA": str(self.root),
                    "XDG_DATA_HOME": str(self.root),
                },
            )
        )
        data_root = self.root
        if sys.platform == "darwin":
            data_root = self.root / "Library" / "Application Support"
        self.db_path = data_root / "EngInventory" / "inventory.db"

    def run_app(
        self,
        use_window,
        use_dialog,
        *,
        with_admin: bool = True,
        seed_samples: bool = False,
    ) -> None:
        dialog_errors = []

        def app_exec() -> int:
            window = next(
                widget
                for widget in self.app.topLevelWidgets()
                if widget.isVisible()
                and widget.windowTitle() == "EngInventory"
            )
            try:
                if with_admin:
                    self.app.processEvents()
                use_window(window)
            finally:
                window.close()
                window.deleteLater()
                QtCore.QCoreApplication.sendPostedEvents(
                    window, QtCore.QEvent.Type.DeferredDelete
                )
            return 0

        def dialog_exec(dialog) -> int:
            # Qt catches Python exceptions raised by connected callbacks.
            try:
                use_dialog(dialog)
            except Exception as error:  # noqa: BLE001
                dialog_errors.append(error)
                dialog.reject()
            return dialog.result()

        sign_in = (
            patch(
                "src.ui.inventory_window.open_sign_in_dialog",
                return_value=Account(
                    1, "lab-admin", "Test Admin", "Admin", None
                ),
            )
            if with_admin
            else nullcontext()
        )
        sample_setup = (
            nullcontext()
            if seed_samples
            else patch("src.main.create_demo_database", side_effect=init_db)
        )
        with (
            sign_in,
            sample_setup,
            patch.object(QtWidgets, "QApplication", return_value=self.app),
            patch.object(self.app, "exec", side_effect=app_exec),
            patch.object(QtWidgets.QDialog, "exec", dialog_exec),
        ):
            self.assertEqual(main(), 0)
        if dialog_errors:
            raise dialog_errors[0]

    def assert_inventory_is_locked(self, window) -> None:
        """Check the shell has headers and no session data."""
        table = window.findChild(QtWidgets.QTableWidget)
        self.assertEqual(table.horizontalHeaderItem(2).text(), "Name")
        self.assertEqual(table.rowCount(), 0)
        self.assertFalse(table.isEnabled())
        search = window.findChild(QtWidgets.QLineEdit)
        self.assertEqual(search.text(), "")
        self.assertFalse(search.isEnabled())
        panel = window.findChild(QtWidgets.QSplitter).widget(1)
        photo, details = panel.findChildren(QtWidgets.QLabel)
        self.assertTrue(photo.pixmap().isNull())
        self.assertEqual(details.text(), "")
        self.assertEqual(panel.findChild(QtWidgets.QListWidget).count(), 0)
        self.assertEqual(panel.findChild(QtWidgets.QComboBox).count(), 0)

    def test_second_instance_exits_and_normal_exit_releases_lock(self) -> None:
        self.db_path.parent.mkdir(parents=True)
        lock = QtCore.QLockFile(str(self.db_path.parent / "enginventory.lock"))
        self.assertTrue(lock.tryLock(0))
        try:
            with (
                patch.object(QtWidgets, "QApplication", return_value=self.app),
                patch.object(QtWidgets.QMessageBox, "warning") as warning,
            ):
                self.assertEqual(main(), 1)
            warning.assert_called_once_with(
                None, "EngInventory", "EngInventory is already open."
            )
            self.assertFalse(self.db_path.exists())
        finally:
            lock.unlock()
        self.run_app(lambda _: None, lambda dialog: dialog.reject())
        self.assertTrue(lock.tryLock(0))
        lock.unlock()

    def test_first_run_seeds_samples_once(self) -> None:
        def check_samples(window) -> None:
            table = window.findChild(QtWidgets.QTableWidget)
            names = {
                table.item(row, 2).text() for row in range(table.rowCount())
            }
            self.assertEqual(
                names,
                {"Digital Multimeter", "Soldering Station", "Torque Wrench"},
            )
            self.assertEqual(len(list_items(self.db_path)), 3)

        self.assertFalse(self.db_path.exists())
        self.run_app(
            check_samples, lambda dialog: dialog.reject(), seed_samples=True
        )
        self.run_app(
            check_samples, lambda dialog: dialog.reject(), seed_samples=True
        )

        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("DELETE FROM items")
            connection.commit()

        def check_empty(window) -> None:
            self.assertEqual(
                window.findChild(QtWidgets.QTableWidget).rowCount(), 0
            )

        self.run_app(
            check_empty, lambda dialog: dialog.reject(), seed_samples=True
        )

    def test_first_admin_setup_only_loads_items_after_success(self) -> None:
        self.seed_multimeter_loan(quantity=1)
        sample_password = "first admin test passphrase"

        def use_window(window) -> None:
            self.assert_inventory_is_locked(window)
            self.app.processEvents()
            table = window.findChild(QtWidgets.QTableWidget)
            self.assertEqual(table.rowCount(), 1)
            self.assertTrue(table.isEnabled())
            self.assertFalse(first_admin_required(self.db_path))

        def use_dialog(dialog) -> None:
            self.assertEqual(dialog.windowTitle(), "Create Admin")
            self.assert_inventory_is_locked(dialog.parentWidget())
            saved_items.assert_not_called()
            active_loans.assert_not_called()
            login, display_name, password, confirmation = dialog.findChildren(
                QtWidgets.QLineEdit
            )
            self.assertEqual(
                password.echoMode(), QtWidgets.QLineEdit.EchoMode.Password
            )
            login.setText("lab-admin")
            display_name.setText("Test Admin")
            password.setText(sample_password)
            box = dialog.findChild(QtWidgets.QDialogButtonBox)
            submit = box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
            submit.click()
            self.assertTrue(first_admin_required(self.db_path))
            self.assertTrue(
                any(
                    label.text() == "The passwords must match."
                    for label in dialog.findChildren(QtWidgets.QLabel)
                )
            )
            confirmation.setText(sample_password)
            submit.click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
            )

        with (
            patch(
                "src.ui.inventory_window.list_items", wraps=list_items
            ) as saved_items,
            patch(
                "src.ui.inventory_window.load_active_loan_list",
                wraps=load_active_loan_list,
            ) as active_loans,
        ):
            self.run_app(use_window, use_dialog, with_admin=False)
        saved_items.assert_called_once_with(self.db_path)
        active_loans.assert_called_once_with(self.db_path)

    def test_sign_out_locks_inventory_and_borrower_roles_can_browse(
        self,
    ) -> None:
        self.seed_multimeter_loan(quantity=1)
        password_text = "sample account test passphrase"
        admin = create_first_admin(
            self.db_path,
            login_name="lab-admin",
            display_name="Test Admin",
            password=password_text,
        )
        for role, school_id in (("Student", "00123"), ("Faculty", "00456")):
            register_borrower(
                self.db_path,
                admin,
                AccountDraft(role.lower(), role, role, school_id),
                password_text,
            )
        logins = iter(("lab-admin", "student", "faculty"))

        def use_window(window) -> None:
            self.app.processEvents()
            table = window.findChild(QtWidgets.QTableWidget)
            table.selectRow(0)
            panel = window.findChild(QtWidgets.QSplitter).widget(1)
            loans = panel.findChild(QtWidgets.QListWidget)
            self.assertEqual(loans.count(), 1)
            controls = {
                button.text(): button
                for button in window.findChildren(QtWidgets.QPushButton)
            }
            admin_controls = [
                controls[name]
                for name in (
                    "Add Item",
                    "Reports",
                    "Undo Last Return",
                    "Overdue",
                    "Accounts",
                )
            ]
            self.assertTrue(
                all(button.isVisible() for button in admin_controls)
            )
            search = window.findChild(QtWidgets.QLineEdit)
            search.setText("mul")
            self.assertEqual(table.rowCount(), 1)

            for _ in range(2):
                controls["Sign Out"].click()
                self.assert_inventory_is_locked(window)
                self.assertTrue(
                    all(not button.isEnabled() for button in admin_controls)
                )
                self.app.processEvents()
                self.assertEqual(table.rowCount(), 1)
                self.assertTrue(search.isEnabled())
                self.assertTrue(
                    all(not button.isVisible() for button in admin_controls)
                )
                table.selectRow(0)
                self.assertEqual(loans.count(), 0)
                self.assertIn(
                    "Multimeter",
                    panel.findChildren(QtWidgets.QLabel)[1].text(),
                )
                controls["Reports"].menu().actions()[0].trigger()
                controls["Accounts"].menu().actions()[0].trigger()

        def use_dialog(dialog) -> None:
            self.assertEqual(dialog.windowTitle(), "Sign In")
            self.assert_inventory_is_locked(dialog.parentWidget())
            name = next(logins)
            login, password = dialog.findChildren(QtWidgets.QLineEdit)
            login.setText(name)
            box = dialog.findChild(QtWidgets.QDialogButtonBox)
            submit = box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
            if name == "lab-admin":
                password.setText("wrong password")
                submit.click()
                self.assert_inventory_is_locked(dialog.parentWidget())
                self.assertTrue(
                    any(
                        label.text() == "Login name or password is incorrect."
                        for label in dialog.findChildren(QtWidgets.QLabel)
                    )
                )
            password.setText(password_text)
            submit.click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
            )

        with patch(
            "src.ui.inventory_window.load_active_loan_list",
            wraps=load_active_loan_list,
        ) as active_loans:
            self.run_app(use_window, use_dialog, with_admin=False)
        self.assertEqual(active_loans.call_count, 3)
        self.assertEqual(active_loans.call_args_list[0].kwargs, {})
        self.assertTrue(
            all(
                call.kwargs["owner_account_id"]
                for call in active_loans.call_args_list[1:]
            )
        )

    def test_admin_registers_borrowers_and_sees_duplicate_school_id(
        self,
    ) -> None:
        init_db(self.db_path)
        secret = "sample registration passphrase"
        admin = create_first_admin(
            self.db_path,
            login_name="admin",
            display_name="Admin",
            password=secret,
        )
        drafts = iter(
            (
                ("student", "00123", "Student"),
                ("faculty", "00456", "Faculty"),
                ("duplicate", "00123", "Faculty"),
            )
        )

        def use_window(window) -> None:
            self.app.processEvents()
            button = next(
                child
                for child in window.findChildren(QtWidgets.QPushButton)
                if child.text() == "Accounts"
            )
            self.assertTrue(button.isVisible())
            action = button.menu().actions()[0]
            for _ in range(3):
                action.trigger()

        def use_dialog(dialog) -> None:
            self.assertEqual(dialog.windowTitle(), "Register Borrower")
            username, school, role = next(drafts)
            fields = dialog.findChildren(QtWidgets.QLineEdit)
            for field, value in zip(
                fields,
                (username.title(), school, username, secret, secret),
                strict=True,
            ):
                field.setText(value)
            self.assertEqual(
                fields[-1].echoMode(), QtWidgets.QLineEdit.EchoMode.Password
            )
            dialog.findChild(QtWidgets.QComboBox).setCurrentText(role)
            box = dialog.findChild(QtWidgets.QDialogButtonBox)
            box.button(QtWidgets.QDialogButtonBox.StandardButton.Save).click()
            if username == "duplicate":
                self.assertTrue(
                    any(
                        label.text() == "This School ID is already registered."
                        for label in dialog.findChildren(QtWidgets.QLabel)
                    )
                )
                dialog.reject()
            else:
                self.assertEqual(
                    dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
                )

        with (
            patch(
                "src.ui.inventory_window.open_sign_in_dialog",
                return_value=admin,
            ),
            patch.object(QtWidgets.QMessageBox, "information") as saved,
        ):
            self.run_app(use_window, use_dialog, with_admin=False)
        self.assertEqual(saved.call_count, 2)
        for login, school in (("student", "00123"), ("faculty", "00456")):
            account = authenticate(self.db_path, login, secret)
            assert account is not None
            self.assertEqual(account.school_id, school)
        self.assertIsNone(authenticate(self.db_path, "duplicate", secret))

    def test_dismissing_sign_in_closes_the_empty_window(self) -> None:
        self.seed_multimeter_loan(quantity=1)

        def use_window(window) -> None:
            self.app.processEvents()
            self.assertFalse(window.isVisible())
            self.assert_inventory_is_locked(window)

        self.run_app(
            use_window, lambda dialog: dialog.reject(), with_admin=False
        )

    def test_reports_menu_saves_both_csvs_and_cancel_skips_export(
        self,
    ) -> None:
        self.seed_multimeter_loan(quantity=1)
        inventory = self.root / "saved-inventory.csv"
        history = self.root / "saved-history.csv"
        cancelled = self.root / "cancelled.csv"
        destinations = iter(
            ((inventory, True), (history, True), (cancelled, False))
        )

        def use_window(window) -> None:
            button = next(
                child
                for child in window.findChildren(QtWidgets.QPushButton)
                if child.text() == "Reports"
            )
            inventory_report, loan_report, _ = button.menu().actions()
            inventory_report.trigger()
            loan_report.trigger()
            inventory_report.trigger()

        def use_dialog(dialog) -> None:
            self.assertIsInstance(dialog, QtWidgets.QFileDialog)
            self.assertEqual(dialog.defaultSuffix(), "csv")
            destination, accept = next(destinations)
            dialog.selectFile(str(destination))
            if accept:
                dialog.accept()
            else:
                dialog.reject()

        with (
            patch.object(QtWidgets.QMessageBox, "warning") as warning,
            patch.object(QtWidgets.QMessageBox, "information") as saved,
        ):
            self.run_app(use_window, use_dialog)

        warning.assert_not_called()
        self.assertEqual(saved.call_count, 2)
        self.assertTrue(
            inventory.read_text(encoding="utf-8-sig").startswith(
                "Item ID,Name,"
            )
        )
        self.assertTrue(
            history.read_text(encoding="utf-8-sig").startswith(
                "Loan ID,Item ID,"
            )
        )
        self.assertFalse(cancelled.exists())

    def test_reports_date_form_validates_saves_and_cancels(self) -> None:
        _, loan_id = self.seed_multimeter_loan(quantity=1)
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(
                "UPDATE loans SET borrowed_at = ? WHERE loan_id = ?",
                ("2026-11-24 16:00:00", loan_id),
            )
            connection.commit()

        destination = self.root / "date-filtered.csv"
        displayed_forms = []

        def use_window(window) -> None:
            button = next(
                child
                for child in window.findChildren(QtWidgets.QPushButton)
                if child.text() == "Reports"
            )
            action = button.menu().actions()[2]
            action.trigger()
            action.trigger()

        def use_dialog(dialog) -> None:
            if isinstance(dialog, QtWidgets.QFileDialog):
                self.assertEqual(displayed_forms, ["dates"])
                dialog.selectFile(str(destination))
                dialog.accept()
                return

            self.assertEqual(dialog.windowTitle(), "Loan history dates (PHT)")
            displayed_forms.append("dates")
            box = dialog.findChild(QtWidgets.QDialogButtonBox)
            if len(displayed_forms) == 2:
                box.button(
                    QtWidgets.QDialogButtonBox.StandardButton.Cancel
                ).click()
                return

            first, last = dialog.findChildren(QtWidgets.QDateEdit)
            first.setDate(QtCore.QDate(2026, 11, 26))
            last.setDate(QtCore.QDate(2026, 11, 25))
            ok_button = box.button(
                QtWidgets.QDialogButtonBox.StandardButton.Ok
            )
            ok_button.click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Rejected
            )
            first.setDate(last.date())
            ok_button.click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
            )

        with (
            patch.object(QtWidgets.QMessageBox, "warning") as warning,
            patch.object(QtWidgets.QMessageBox, "information") as saved,
        ):
            self.run_app(use_window, use_dialog)

        warning.assert_called_once()
        self.assertIn("From date", warning.call_args.args[2])
        saved.assert_called_once()
        csv_text = destination.read_text(encoding="utf-8-sig")
        self.assertIn("2026-11-24 16:00:00", csv_text)
        self.assertEqual(displayed_forms, ["dates", "dates"])

    def test_overdue_alert_opens_at_launch_and_refreshes_on_demand(
        self,
    ) -> None:
        init_db(self.db_path)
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
                quantity=3,
                date_acquired=date(2026, 11, 22),
            ),
        )
        draft = LoanDraft(
            item_id=item_id,
            borrower_id="00123",
            borrower_name="Example Borrower",
            borrower_role="Student",
            purpose="Lab",
            due_date=date(2026, 11, 24),
        )
        later_id = borrow_item(self.db_path, draft)
        earlier_id = borrow_item(
            self.db_path, replace(draft, due_date=date(2026, 11, 23))
        )
        borrow_item(self.db_path, replace(draft, due_date=date(2026, 11, 25)))
        alert_rows: list[list[tuple[str, str]]] = []

        def use_window(window) -> None:
            self.app.processEvents()
            self.assertEqual(
                alert_rows, [[(str(earlier_id), "2"), (str(later_id), "1")]]
            )

            return_item(self.db_path, earlier_id, "Good")
            overdue_button = next(
                button
                for button in window.findChildren(QtWidgets.QPushButton)
                if button.text() == "Overdue"
            )
            overdue_button.click()
            self.assertEqual(alert_rows[-1], [(str(later_id), "1")])
            self.assertEqual(len(alert_rows), 2)

        def use_dialog(dialog) -> None:
            self.assertEqual(dialog.windowTitle(), "Overdue loans")
            table = dialog.findChild(QtWidgets.QTableWidget)
            self.assertIsNotNone(table)
            alert_rows.append(
                [
                    (table.item(row, 0).text(), table.item(row, 4).text())
                    for row in range(table.rowCount())
                ]
            )
            buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
            buttons.button(
                QtWidgets.QDialogButtonBox.StandardButton.Close
            ).click()

        self.run_app(use_window, use_dialog)

    def test_empty_overdue_alert_only_opens_on_demand(self) -> None:
        messages: list[str] = []

        def use_window(window) -> None:
            self.app.processEvents()
            self.assertEqual(messages, [])
            overdue_button = next(
                button
                for button in window.findChildren(QtWidgets.QPushButton)
                if button.text() == "Overdue"
            )
            overdue_button.click()
            self.assertEqual(messages, ["No overdue loans."])

        def use_dialog(dialog) -> None:
            messages.append(dialog.findChild(QtWidgets.QLabel).text())
            dialog.reject()

        self.run_app(use_window, use_dialog)

    def test_add_refreshes_table_and_selection_updates_details_panel(self):
        photo_path = self.root / "meter.png"
        photo = QtGui.QImage(120, 80, QtGui.QImage.Format.Format_RGB32)
        photo.fill(QtCore.Qt.GlobalColor.red)
        self.assertTrue(photo.save(str(photo_path)))
        titles = []

        def add_and_select(window) -> None:
            add_button = window.findChild(QtWidgets.QPushButton)
            splitter = window.findChild(QtWidgets.QSplitter)
            table = splitter.widget(0)
            panel = splitter.widget(1)
            photo_label, details_label = panel.findChildren(QtWidgets.QLabel)
            prompt = "Select an item to view its details."
            self.assertEqual(details_label.text(), prompt)

            add_button.click()
            self.assertEqual(table.rowCount(), 1)
            self.assertEqual(table.item(0, 2).text(), "Multimeter")
            self.assertFalse(table.item(0, 0).icon().isNull())
            add_button.click()
            self.assertEqual(table.rowCount(), 2)
            self.assertTrue(table.item(0, 0).icon().isNull())

            table.selectRow(1)
            self.assertTrue(details_label.text().startswith("Multimeter"))
            self.assertFalse(photo_label.pixmap().isNull())
            table.selectRow(0)
            self.assertEqual(
                details_label.text().splitlines(),
                [
                    "<b>Caliper</b>",
                    "Quantity: 1",
                    "Available: 1",
                    "Condition: Good",
                    "Storage location: Cabinet A",
                ],
            )
            self.assertEqual(
                details_label.textFormat(), QtCore.Qt.TextFormat.PlainText
            )
            self.assertEqual(photo_label.text(), "No photo available.")
            self.assertTrue(photo_label.pixmap().isNull())
            borrow_button = panel.findChild(QtWidgets.QPushButton)
            self.assertTrue(borrow_button.isEnabled())
            table.clearSelection()
            self.assertFalse(borrow_button.isEnabled())
            self.assertEqual(details_label.text(), prompt)
            self.assertEqual(photo_label.text(), "")

        def use_dialog(dialog) -> None:
            title = dialog.windowTitle()
            self.assertEqual(title, "Add Item")
            titles.append(title)
            with_photo = len(titles) == 1
            name = "Multimeter" if with_photo else "<b>Caliper</b>"
            serial = f"DEMO-{len(titles)}"
            fields = dialog.findChildren(QtWidgets.QLineEdit)
            for field, value in zip(
                fields,
                (name, "Test", "Demo", "DM", serial, "Cabinet A"),
                strict=False,
            ):
                field.setText(value)
            if with_photo:
                choose_photo = dialog.findChild(QtWidgets.QPushButton)
                with patch.object(
                    QtWidgets.QFileDialog,
                    "getOpenFileName",
                    return_value=(str(photo_path), "Images"),
                ):
                    choose_photo.click()
            buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
            buttons.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            ).click()

        self.run_app(add_and_select, use_dialog)
        self.assertEqual(titles, ["Add Item", "Add Item"])
        with closing(sqlite3.connect(self.db_path)) as connection:
            rows = connection.execute(
                "SELECT image_filename FROM items ORDER BY item_id"
            ).fetchall()
        self.assertIsNotNone(rows[0][0])
        self.assertIsNone(rows[1][0])
        self.assertTrue(
            (self.db_path.parent / "thumbnails" / rows[0][0]).is_file()
        )

    def test_borrow_cancel_then_save_refreshes_availability(self):
        def borrow_from_panel(window) -> None:
            splitter = window.findChild(QtWidgets.QSplitter)
            table = splitter.widget(0)
            panel = splitter.widget(1)
            borrow_button = panel.findChild(QtWidgets.QPushButton)
            active_loans = panel.findChild(QtWidgets.QListWidget)
            self.assertFalse(borrow_button.isEnabled())
            window.findChild(QtWidgets.QPushButton).click()
            table.selectRow(0)
            self.assertTrue(borrow_button.isEnabled())
            _, details_label = panel.findChildren(QtWidgets.QLabel)

            borrow_button.click()
            self.assertEqual(table.item(0, 3).text(), "1")
            self.assertEqual(active_loans.count(), 0)
            self.assertIn("Available: 1", details_label.text().splitlines())
            self.assertTrue(borrow_button.isEnabled())
            self.assertTrue(table.item(0, 1).isSelected())

            borrow_button.click()
            self.assertEqual(table.item(0, 3).text(), "0")
            self.assertEqual(active_loans.count(), 1)
            self.assertIn("Example Borrower", active_loans.item(0).text())
            details = details_label.text().splitlines()
            self.assertIn("Quantity: 1", details)
            self.assertIn("Available: 0", details)
            self.assertFalse(borrow_button.isEnabled())
            self.assertTrue(table.item(0, 1).isSelected())

        borrow_attempts = []

        def use_dialog(dialog) -> None:
            title = dialog.windowTitle()
            fields = dialog.findChildren(QtWidgets.QLineEdit)
            buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
            if title == "Add Item":
                values = (
                    "Multimeter",
                    "Test",
                    "Demo",
                    "DM",
                    "DEMO-1",
                    "Cabinet A",
                )
            else:
                self.assertEqual(title, "Borrow · Multimeter")
                self.assertEqual(
                    dialog.parentWidget().windowTitle(), "EngInventory"
                )
                borrow_attempts.append(title)
                if len(borrow_attempts) == 1:
                    buttons.button(
                        QtWidgets.QDialogButtonBox.StandardButton.Cancel
                    ).click()
                    self.assertEqual(
                        dialog.result(), QtWidgets.QDialog.DialogCode.Rejected
                    )
                    return
                values = ("00123", "Example Borrower", "Lab")

            for field, value in zip(fields, values, strict=False):
                field.setText(value)
            buttons.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            ).click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
            )

        with (
            patch.object(QtWidgets.QMessageBox, "warning") as warning,
            patch(
                "src.ui.inventory_window.load_active_loan_list",
                wraps=load_active_loan_list,
            ) as load_loans,
        ):
            self.run_app(borrow_from_panel, use_dialog)

        self.assertEqual(load_loans.call_count, 2)
        self.assertEqual(len(borrow_attempts), 2)
        warning.assert_not_called()
        with closing(sqlite3.connect(self.db_path)) as connection:
            rows = connection.execute(
                "SELECT item_id, borrower_id FROM loans"
            ).fetchall()
        self.assertEqual(rows, [(1, "00123")])

    def test_damaged_return_closes_loan_without_releasing_stock(self) -> None:
        init_db(self.db_path)
        equipment = ItemDraft(
            name="Multimeter",
            category="Measurement",
            manufacturer="Demo",
            model="DM-100",
            serial_no="DEMO-001",
            condition="Good",
            storage_location="Cabinet A",
            quantity=1,
            date_acquired=date(2026, 11, 22),
        )
        item_id = add_item(self.db_path, equipment)
        other_item_id = add_item(
            self.db_path,
            replace(equipment, name="Caliper", serial_no="DEMO-002"),
        )
        draft = LoanDraft(
            item_id=item_id,
            borrower_id="00123",
            borrower_name="Example Borrower",
            borrower_role="Student",
            purpose="Lab",
            due_date=date(2026, 11, 30),
        )
        other_loan_id = borrow_item(
            self.db_path,
            replace(
                draft, item_id=other_item_id, borrower_name="Other Borrower"
            ),
        )
        loan_id = borrow_item(self.db_path, draft)
        return_attempts = []

        def use_window(window) -> None:
            splitter = window.findChild(QtWidgets.QSplitter)
            table = splitter.widget(0)
            panel = splitter.widget(1)
            _, details_label = panel.findChildren(QtWidgets.QLabel)
            loans_group = panel.findChild(
                QtWidgets.QGroupBox, "active_loan_group"
            )
            loan_list = loans_group.findChild(QtWidgets.QListWidget)
            return_button = loans_group.findChild(QtWidgets.QPushButton)
            borrow_button = panel.findChild(QtWidgets.QPushButton)
            waitlist_button = next(
                button
                for button in panel.findChildren(QtWidgets.QPushButton)
                if button.text() == "Join Waitlist"
            )
            search_input = window.findChild(QtWidgets.QLineEdit)
            search_input.setText("DEMO-001")
            category_filter = window.findChild(QtWidgets.QComboBox)
            category_index = category_filter.findData("measurement")
            category_filter.setCurrentIndex(category_index)
            self.assertEqual(table.rowCount(), 1)
            row_index = next(
                index
                for index in range(table.rowCount())
                if table.item(index, 1).text() == str(item_id)
            )
            table.selectRow(row_index)

            self.assertEqual(loan_list.count(), 1)
            self.assertIn("Example Borrower", loan_list.item(0).text())
            self.assertFalse(return_button.isEnabled())
            self.assertFalse(borrow_button.isEnabled())
            self.assertEqual(table.item(row_index, 3).text(), "0")
            loan_list.setCurrentRow(0)
            self.assertTrue(return_button.isEnabled())

            return_button.click()
            self.assertEqual(loan_list.count(), 1)
            self.assertTrue(return_button.isEnabled())
            self.assertEqual(table.item(row_index, 3).text(), "0")
            self.assertIn("Available: 0", details_label.text().splitlines())

            return_button.click()
            self.assertEqual(loan_list.count(), 0)
            self.assertFalse(return_button.isEnabled())
            self.assertFalse(borrow_button.isEnabled())
            self.assertTrue(waitlist_button.isEnabled())
            self.assertEqual(table.item(row_index, 3).text(), "0")
            self.assertIn("Available: 0", details_label.text().splitlines())
            self.assertTrue(table.item(row_index, 1).isSelected())
            self.assertEqual(table.rowCount(), 2)
            self.assertEqual(table.item(row_index, 4).text(), "Good")
            self.assertEqual(table.item(row_index, 5).text(), "0")
            self.assertEqual(table.item(1, 4).text(), "Damaged")
            self.assertEqual(table.item(1, 5).text(), "1")
            self.assertEqual(search_input.text(), "DEMO-001")
            self.assertEqual(category_filter.currentData(), "measurement")

            search_input.setText("DEMO-002")
            table.selectRow(0)
            self.assertEqual(loan_list.count(), 1)
            self.assertIn("Other Borrower", loan_list.item(0).text())

        def use_dialog(dialog) -> None:
            title = dialog.windowTitle()
            self.assertEqual(title, f"Return loan #{loan_id}")
            self.assertEqual(
                dialog.parentWidget().windowTitle(), "EngInventory"
            )
            return_attempts.append(title)
            buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
            if len(return_attempts) == 1:
                buttons.button(
                    QtWidgets.QDialogButtonBox.StandardButton.Cancel
                ).click()
                self.assertEqual(
                    dialog.result(), QtWidgets.QDialog.DialogCode.Rejected
                )
                return

            condition = dialog.findChild(QtWidgets.QComboBox)
            condition.setCurrentText("Damaged")
            buttons.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            ).click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
            )

        with (
            patch.object(QtWidgets.QMessageBox, "warning") as warning,
            patch(
                "src.ui.inventory_window.load_active_loan_list",
                wraps=load_active_loan_list,
            ) as load_loans,
        ):
            self.run_app(use_window, use_dialog)

        load_loans.assert_called_once_with(self.db_path)
        self.assertEqual(len(return_attempts), 2)
        warning.assert_not_called()
        self.assertEqual(list_active_loans(self.db_path, item_id), [])
        other_loans = list_active_loans(self.db_path, other_item_id)
        self.assertEqual(
            [loan["loan_id"] for loan in other_loans], [other_loan_id]
        )
        with closing(sqlite3.connect(self.db_path)) as connection:
            returned = connection.execute(
                "SELECT return_condition, returned_at FROM loans WHERE loan_id = ?",
                (loan_id,),
            ).fetchone()
        self.assertEqual(returned[0], "Damaged")
        self.assertIsNotNone(returned[1])

    def seed_multimeter_loan(self, quantity: int) -> tuple[LoanDraft, int]:
        """Create one loan on an item with the requested quantity."""
        init_db(self.db_path)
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
                quantity=quantity,
                date_acquired=date(2026, 11, 22),
            ),
        )
        draft = LoanDraft(
            item_id=item_id,
            borrower_id="00123",
            borrower_name="Example Borrower",
            borrower_role="Student",
            purpose="Lab",
            due_date=date(2026, 11, 30),
        )
        return draft, borrow_item(self.db_path, draft)

    def test_undo_targets_the_latest_return_and_refreshes_the_panel(
        self,
    ) -> None:
        draft, latest_return_id = self.seed_multimeter_loan(quantity=2)
        older_return_id = borrow_item(
            self.db_path, replace(draft, borrower_name="Other Borrower")
        )
        request_id = join_waitlist(
            self.db_path,
            WaitlistDraft(draft.item_id, "00456", "First Waiter", "Student"),
        )
        conditions = iter(("Damaged", "Good"))
        buttons = QtWidgets.QMessageBox.StandardButton

        def use_window(window) -> None:
            undo_button = next(
                button
                for button in window.findChildren(QtWidgets.QPushButton)
                if button.text() == "Undo Last Return"
            )
            splitter = window.findChild(QtWidgets.QSplitter)
            table = splitter.widget(0)
            panel = splitter.widget(1)
            loan_group = panel.findChild(
                QtWidgets.QGroupBox, "active_loan_group"
            )
            return_button = loan_group.findChild(QtWidgets.QPushButton)
            loan_list = loan_group.findChild(QtWidgets.QListWidget)
            ready_requests = panel.findChild(QtWidgets.QComboBox)

            self.assertFalse(undo_button.isEnabled())
            table.selectRow(0)
            loan_list.setCurrentRow(1)
            self.assertTrue(
                loan_list.item(1).text().startswith(f"#{older_return_id}")
            )
            return_button.click()
            self.assertTrue(undo_button.isEnabled())
            loan_list.setCurrentRow(0)
            return_button.click()
            self.assertEqual(loan_list.count(), 0)
            self.assertTrue(ready_requests.isVisible())

            with patch.object(
                QtWidgets.QMessageBox,
                "question",
                side_effect=(buttons.Cancel, buttons.Yes),
            ) as confirmation:
                undo_button.click()
                self.assertTrue(undo_button.isEnabled())
                self.assertEqual(loan_list.count(), 0)
                self.assertTrue(ready_requests.isVisible())

                undo_button.click()
                self.assertFalse(undo_button.isEnabled())
                self.assertEqual(loan_list.count(), 1)
                self.assertTrue(
                    loan_list.item(0).text().startswith(f"#{latest_return_id}")
                )
                self.assertFalse(ready_requests.isVisible())
                self.assertTrue(table.item(0, 1).isSelected())
                self.assertEqual(table.item(0, 3).text(), "0")
                self.assertEqual(table.item(1, 4).text(), "Damaged")
                self.assertEqual(confirmation.call_count, 2)
                self.assertIn(
                    f"#{latest_return_id}", confirmation.call_args.args[2]
                )
            self.assertEqual(
                load_waitlist(self.db_path, draft.item_id).front()[
                    "request_id"
                ],
                request_id,
            )

        def save_return(dialog) -> None:
            condition = dialog.findChild(QtWidgets.QComboBox)
            condition.setCurrentText(next(conditions))
            button_box = dialog.findChild(QtWidgets.QDialogButtonBox)
            button_box.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            ).click()

        self.run_app(use_window, save_return)

    def test_blocked_undo_keeps_the_candidate(self) -> None:
        draft, loan_id = self.seed_multimeter_loan(quantity=1)
        buttons = QtWidgets.QMessageBox.StandardButton

        def use_window(window) -> None:
            undo_button = next(
                button
                for button in window.findChildren(QtWidgets.QPushButton)
                if button.text() == "Undo Last Return"
            )
            table = window.findChild(QtWidgets.QTableWidget)
            table.selectRow(0)
            loans_group = window.findChild(
                QtWidgets.QGroupBox, "active_loan_group"
            )
            loans_group.findChild(QtWidgets.QListWidget).setCurrentRow(0)
            loans_group.findChild(QtWidgets.QPushButton).click()
            self.assertTrue(undo_button.isEnabled())

            replacement = borrow_item(self.db_path, draft)
            with (
                patch.object(
                    QtWidgets.QMessageBox, "question", return_value=buttons.Yes
                ),
                patch.object(QtWidgets.QMessageBox, "warning") as warning,
            ):
                undo_button.click()
                warning.assert_called_once()
                self.assertIn("no unit available", warning.call_args.args[2])
                self.assertTrue(undo_button.isEnabled())
                self.assertEqual(
                    [
                        row["loan_id"]
                        for row in list_active_loans(self.db_path)
                    ],
                    [replacement],
                )
                return_item(self.db_path, replacement, "Good")
                undo_button.click()
                self.assertFalse(undo_button.isEnabled())
                self.assertEqual(
                    [
                        row["loan_id"]
                        for row in list_active_loans(self.db_path)
                    ],
                    [loan_id],
                )

        def save_return(dialog) -> None:
            button_box = dialog.findChild(QtWidgets.QDialogButtonBox)
            button_box.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            ).click()

        self.run_app(use_window, save_return)

    def test_exact_search_shows_all_conditions_and_keeps_selected_row(
        self,
    ) -> None:
        init_db(self.db_path)
        equipment = ItemDraft(
            name="Multimeter",
            category="Measurement",
            manufacturer="Demo",
            model="DM-100",
            serial_no="DEMO-001",
            condition="Good",
            storage_location="Cabinet A",
            quantity=3,
            date_acquired=date(2026, 11, 22),
        )
        item_id = add_item(self.db_path, equipment)
        add_item(
            self.db_path,
            replace(equipment, name="Caliper", serial_no="DEMO-002"),
        )
        draft = LoanDraft(
            item_id=item_id,
            borrower_id="00123",
            borrower_name="Example Borrower",
            borrower_role="Student",
            purpose="Lab",
            due_date=date(2026, 11, 30),
        )
        for condition in ("Damaged", "Lost"):
            loan_id = borrow_item(self.db_path, draft)
            return_item(self.db_path, loan_id, condition)

        def use_window(window) -> None:
            splitter = window.findChild(QtWidgets.QSplitter)
            table = splitter.widget(0)
            panel = splitter.widget(1)
            _, details_label = panel.findChildren(QtWidgets.QLabel)
            borrow_button = next(
                button
                for button in panel.findChildren(QtWidgets.QPushButton)
                if button.text() == "Borrow"
            )
            waitlist_button = next(
                button
                for button in panel.findChildren(QtWidgets.QPushButton)
                if button.text() == "Join Waitlist"
            )
            search_input = window.findChild(QtWidgets.QLineEdit)
            search_input.setText(str(item_id))

            self.assertEqual(table.rowCount(), 3)
            self.assertEqual(
                [
                    (
                        table.item(row, 1).text(),
                        table.item(row, 3).text(),
                        table.item(row, 4).text(),
                        table.item(row, 5).text(),
                    )
                    for row in range(table.rowCount())
                ],
                [
                    (str(item_id), "1", "Good", "1"),
                    (str(item_id), "0", "Damaged", "1"),
                    (str(item_id), "0", "Lost", "1"),
                ],
            )
            table.selectRow(0)
            self.assertTrue(borrow_button.isVisible())
            table.selectRow(2)
            self.assertFalse(borrow_button.isVisible())
            self.assertFalse(waitlist_button.isVisible())
            self.assertIn("Condition: Lost", details_label.text().splitlines())

            search_input.clear()
            self.assertEqual(table.rowCount(), 4)
            self.assertTrue(table.item(3, 4).isSelected())
            self.assertIn("Condition: Lost", details_label.text().splitlines())

        self.run_app(use_window, lambda _: self.fail("Unexpected dialog"))

    def test_scan_selects_only_the_id_and_dark_mode_is_reversible(
        self,
    ) -> None:
        init_db(self.db_path)
        draft = ItemDraft(
            "Multimeter",
            "Measurement",
            "Demo",
            "DM-100",
            "OTHER-SERIAL",
            "Good",
            "Rack A",
            1,
            date(2026, 11, 26),
        )
        item_id = add_item(self.db_path, draft)
        add_item(
            self.db_path,
            replace(draft, name="Caliper", serial_no=str(item_id)),
        )

        def use_window(window) -> None:
            tools_button = next(
                button
                for button in window.findChildren(QtWidgets.QPushButton)
                if button.text() == "Tools"
            )
            actions = {
                action.text(): action
                for action in tools_button.menu().actions()
            }
            actions["Scan Item ID…"].trigger()
            table = window.findChild(QtWidgets.QTableWidget)
            self.assertEqual(table.rowCount(), 1)
            self.assertEqual(table.item(0, 2).text(), "Multimeter")
            self.assertTrue(table.item(0, 2).isSelected())

            window.findChild(QtWidgets.QLineEdit).clear()
            self.assertEqual(table.rowCount(), 2)

            theme = actions["Dark Mode"]
            previous = self.app.palette()
            try:
                theme.setChecked(True)
                self.assertEqual(
                    self.app.palette().window().color().name(), "#222a33"
                )
            finally:
                theme.setChecked(False)
            self.assertEqual(self.app.palette(), previous)

        def use_dialog(dialog) -> None:
            self.assertEqual(dialog.windowTitle(), "Scan Item ID")
            field = dialog.findChild(QtWidgets.QLineEdit)
            find = dialog.findChild(QtWidgets.QDialogButtonBox).button(
                QtWidgets.QDialogButtonBox.StandardButton.Ok
            )
            for invalid, message in (
                ("x-1", "Enter a positive, numeric Item ID."),
                ("777", "No item matches that ID."),
            ):
                field.setText(invalid)
                find.click()
                self.assertEqual(
                    dialog.result(), QtWidgets.QDialog.DialogCode.Rejected
                )
                self.assertIn(
                    message,
                    [
                        label.text()
                        for label in dialog.findChildren(QtWidgets.QLabel)
                    ],
                )
            field.setText(f"000{item_id}")
            find.click()

        self.run_app(use_window, use_dialog)

    def test_exact_search_matches_ids_serials_and_new_items(self) -> None:
        init_db(self.db_path)
        equipment = ItemDraft(
            name="Multimeter",
            category="Measurement",
            manufacturer="Demo",
            model="DM-100",
            serial_no="LAB-001",
            condition="Good",
            storage_location="Cabinet A",
            quantity=1,
            date_acquired=date(2026, 11, 22),
        )
        meter_id = add_item(self.db_path, equipment)
        caliper_id = add_item(
            self.db_path,
            replace(equipment, name="Caliper", serial_no=str(meter_id)),
        )
        supply_id = add_item(
            self.db_path,
            replace(equipment, name="Power Supply", serial_no="3"),
        )

        def use_window(window) -> None:
            table = window.findChild(QtWidgets.QTableWidget)
            search_input = window.findChild(QtWidgets.QLineEdit)
            no_matches = next(
                label
                for label in window.findChildren(QtWidgets.QLabel)
                if label.text() == "No matching items."
            )

            def displayed_ids() -> list[int]:
                return [
                    int(table.item(row, 1).text())
                    for row in range(table.rowCount())
                ]

            self.assertEqual(table.rowCount(), 3)
            self.assertFalse(no_matches.isVisible())

            caliper_row = displayed_ids().index(caliper_id)
            table.selectRow(caliper_row)
            search_input.setText(str(caliper_id))
            self.assertEqual(displayed_ids(), [caliper_id])
            self.assertTrue(table.item(0, 1).isSelected())

            search_input.setText(" LAB-001 ")
            self.assertEqual(displayed_ids(), [meter_id])
            self.assertEqual(table.selectedItems(), [])
            search_input.setText(str(meter_id))
            self.assertEqual(displayed_ids(), [meter_id, caliper_id])
            search_input.setText(str(supply_id))
            self.assertEqual(displayed_ids(), [supply_id])

            search_input.setText("NEW-001")
            self.assertEqual(table.rowCount(), 0)
            self.assertTrue(no_matches.isVisible())
            window.findChild(QtWidgets.QPushButton).click()
            self.assertEqual(table.rowCount(), 1)
            self.assertEqual(table.item(0, 2).text(), "Lab stand")
            self.assertFalse(no_matches.isVisible())
            category_filter = window.findChild(QtWidgets.QComboBox)
            self.assertGreater(category_filter.findData("lab"), 0)

            search_input.setText("lab st")
            self.assertEqual(table.rowCount(), 1)
            self.assertEqual(table.item(0, 2).text(), "Lab stand")
            search_input.clear()
            self.assertEqual(table.rowCount(), 4)
            self.assertFalse(no_matches.isVisible())

            log = self.db_path.parent / "logs" / "search.log"
            samples = log.read_text(encoding="utf-8").splitlines()
            self.assertIn("catalog_items=4 visible_rows=1", samples[-2])
            self.assertRegex(
                samples[-1],
                r"catalog_items=4 visible_rows=4 elapsed_ms=\d+\.\d{3}$",
            )
            self.assertNotIn("LAB-001", "\n".join(samples))
            self.assertNotIn("lab st", "\n".join(samples))

        def use_dialog(dialog) -> None:
            self.assertEqual(dialog.windowTitle(), "Add Item")
            fields = dialog.findChildren(
                QtWidgets.QLineEdit,
                options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly,
            )
            for field, value in zip(
                fields,
                ("Lab stand", "Lab", "Demo", "ST-1", "NEW-001", "Shelf A"),
                strict=True,
            ):
                field.setText(value)

            buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
            buttons.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            ).click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
            )

        self.run_app(use_window, use_dialog)

    def test_avl_browse_sorts_and_combines_category_with_search(self) -> None:
        init_db(self.db_path)
        equipment = ItemDraft(
            name="z meter",
            category="Measurement",
            manufacturer="Demo",
            model="LAB",
            serial_no="MEAS-001",
            condition="Good",
            storage_location="Cabinet A",
            quantity=1,
            date_acquired=date(2026, 11, 22),
        )
        meter = add_item(self.db_path, equipment)
        supply = add_item(
            self.db_path,
            replace(
                equipment,
                name="Bench supply",
                category="Power",
                serial_no="PWR-001",
            ),
        )
        first_caliper = add_item(
            self.db_path,
            replace(
                equipment,
                name="caliper",
                category="measurement",
                serial_no="MEAS-002",
            ),
        )
        second_caliper = add_item(
            self.db_path,
            replace(equipment, name="Caliper", serial_no="MEAS-003"),
        )
        soldering_iron = add_item(
            self.db_path,
            replace(
                equipment,
                name="Soldering iron",
                category="Power tools",
                serial_no="TOOL-001",
            ),
        )

        def use_window(window) -> None:
            table = window.findChild(QtWidgets.QTableWidget)
            category_filter = window.findChild(QtWidgets.QComboBox)
            search_input = window.findChild(QtWidgets.QLineEdit)

            def displayed_ids() -> list[int]:
                return [
                    int(table.item(row, 1).text())
                    for row in range(table.rowCount())
                ]

            all_items = [
                supply,
                first_caliper,
                second_caliper,
                soldering_iron,
                meter,
            ]
            self.assertEqual(displayed_ids(), all_items)
            self.assertEqual(
                [
                    category_filter.itemData(i)
                    for i in range(category_filter.count())
                ],
                [None, "measurement", "power", "power tools"],
            )

            category_filter.setCurrentIndex(category_filter.findData("power"))
            self.assertEqual(displayed_ids(), [supply])
            search_input.setText("TOOL-001")
            self.assertEqual(displayed_ids(), [])
            search_input.setText("PWR-001")
            self.assertEqual(displayed_ids(), [supply])

            search_input.clear()
            category_filter.setCurrentIndex(
                category_filter.findData("measurement")
            )
            self.assertEqual(
                displayed_ids(), [first_caliper, second_caliper, meter]
            )
            search_input.setText(str(second_caliper))
            self.assertEqual(displayed_ids(), [second_caliper])
            table.selectRow(0)
            search_input.clear()
            self.assertTrue(table.item(1, 1).isSelected())
            category_filter.setCurrentIndex(0)
            self.assertEqual(displayed_ids(), all_items)
            self.assertTrue(table.item(2, 1).isSelected())

        def unexpected_dialog(dialog) -> None:
            self.fail(f"Unexpected dialog: {dialog.windowTitle()}")

        self.run_app(use_window, unexpected_dialog)

    def test_prefix_search_and_autocomplete_with_exact_and_category(
        self,
    ) -> None:
        init_db(self.db_path)
        equipment = ItemDraft(
            name="Laboratory clamp",
            category="Holders",
            manufacturer="Demo",
            model="LAB",
            serial_no="lab",
            condition="Good",
            storage_location="Cabinet A",
            quantity=1,
            date_acquired=date(2026, 11, 22),
        )
        clamp = add_item(self.db_path, equipment)
        install_stand = replace(
            equipment,
            name="Lab stand",
            category="Fixtures",
            serial_no="LAB-001",
        )
        first_stand = add_item(self.db_path, install_stand)
        second_stand = add_item(
            self.db_path,
            replace(install_stand, name="LAB STAND", serial_no="LAB-002"),
        )
        add_item(
            self.db_path,
            replace(equipment, name="Multimeter", serial_no="MEAS-001"),
        )

        def use_window(window) -> None:
            table = window.findChild(QtWidgets.QTableWidget)
            search_input = window.findChild(QtWidgets.QLineEdit)
            category_filter = window.findChild(QtWidgets.QComboBox)
            completer = search_input.findChild(QtWidgets.QCompleter)
            popup = completer.popup()
            model = completer.model()

            def displayed_ids() -> list[int]:
                return [
                    int(table.item(row, 1).text())
                    for row in range(table.rowCount())
                ]

            search_input.setFocus()
            self.app.processEvents()
            QtTest.QTest.keyClicks(search_input, "lab")
            self.app.processEvents()

            # The exact serial hit is first even though its name sorts later.
            self.assertEqual(
                displayed_ids(), [clamp, first_stand, second_stand]
            )
            self.assertEqual(
                model.stringList(), ["Lab stand", "Laboratory clamp"]
            )
            self.assertTrue(popup.isVisible())

            popup.setCurrentIndex(popup.model().index(1, 0))
            self.assertEqual(search_input.text(), "lab")
            QtTest.QTest.keyClick(popup, QtCore.Qt.Key.Key_Return)
            self.assertEqual(search_input.text(), "Laboratory clamp")
            self.assertEqual(displayed_ids(), [clamp])
            self.assertFalse(popup.isVisible())

            search_input.setText("LAB")
            self.assertEqual(
                displayed_ids(), [first_stand, second_stand, clamp]
            )
            category_filter.setCurrentIndex(
                category_filter.findData("fixtures")
            )
            self.assertEqual(displayed_ids(), [first_stand, second_stand])
            self.assertEqual(model.stringList(), ["Lab stand"])

            visible_cell = table.item(0, 1)
            search_input.clear()
            self.assertEqual(model.stringList(), [])
            self.assertEqual(displayed_ids(), [first_stand, second_stand])
            self.assertIs(table.item(0, 1), visible_cell)

        def unexpected_dialog(dialog) -> None:
            self.fail(f"Unexpected dialog: {dialog.windowTitle()}")

        self.run_app(use_window, unexpected_dialog)

    def test_join_waitlist_only_at_zero_and_updates_count_after_save(
        self,
    ) -> None:
        init_db(self.db_path)
        equipment = ItemDraft(
            name="Multimeter",
            category="Measurement",
            manufacturer="Demo",
            model="DM-100",
            serial_no="DEMO-001",
            condition="Good",
            storage_location="Cabinet A",
            quantity=1,
            date_acquired=date(2026, 11, 22),
        )
        item_id = add_item(self.db_path, equipment)
        available_item_id = add_item(
            self.db_path,
            replace(equipment, name="Caliper", serial_no="DEMO-002"),
        )
        borrow_item(
            self.db_path,
            LoanDraft(
                item_id=item_id,
                borrower_id="00001",
                borrower_name="Current Borrower",
                borrower_role="Student",
                purpose="Lab",
                due_date=date(2026, 11, 30),
            ),
        )
        attempts = []

        def use_window(window) -> None:
            splitter = window.findChild(QtWidgets.QSplitter)
            table = splitter.widget(0)
            panel = splitter.widget(1)
            buttons = {
                button.text(): button
                for button in panel.findChildren(QtWidgets.QPushButton)
            }
            borrow_button = buttons["Borrow"]
            join_button = buttons["Join Waitlist"]
            _, details_label = panel.findChildren(QtWidgets.QLabel)

            def select_item(selected_id: int) -> int:
                row = next(
                    index
                    for index in range(table.rowCount())
                    if table.item(index, 1).text() == str(selected_id)
                )
                table.selectRow(row)
                return row

            self.assertFalse(join_button.isVisible())
            select_item(available_item_id)
            self.assertTrue(borrow_button.isEnabled())
            self.assertFalse(join_button.isVisible())

            row = select_item(item_id)
            self.assertFalse(borrow_button.isVisible())
            self.assertTrue(join_button.isVisible())
            self.assertIn("Waiting: 0", details_label.text().splitlines())

            join_button.click()
            self.assertIn("Waiting: 0", details_label.text().splitlines())
            self.assertTrue(load_waitlist(self.db_path, item_id).is_empty())

            join_button.click()
            self.assertIn("Waiting: 1", details_label.text().splitlines())
            self.assertEqual(table.item(row, 3).text(), "0")
            self.assertTrue(table.item(row, 1).isSelected())
            self.assertEqual(panel.findChild(QtWidgets.QListWidget).count(), 1)

        def use_dialog(dialog) -> None:
            self.assertEqual(
                dialog.windowTitle(), "Join Waitlist · Multimeter"
            )
            self.assertEqual(
                dialog.parentWidget().windowTitle(), "EngInventory"
            )
            attempts.append(dialog.windowTitle())
            buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
            if len(attempts) == 1:
                buttons.button(
                    QtWidgets.QDialogButtonBox.StandardButton.Cancel
                ).click()
                self.assertEqual(
                    dialog.result(), QtWidgets.QDialog.DialogCode.Rejected
                )
                return

            save_button = buttons.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            )
            save_button.click()
            borrower_id, borrower_name = dialog.findChildren(
                QtWidgets.QLineEdit
            )
            borrower_id.setText("00234")
            borrower_name.setText("Example Waiter")
            dialog.findChild(QtWidgets.QComboBox).setCurrentText("Student")
            save_button.click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
            )

        with patch.object(QtWidgets.QMessageBox, "warning") as warning:
            self.run_app(use_window, use_dialog)

        self.assertEqual(len(attempts), 2)
        warning.assert_called_once()
        self.assertIn("Borrower id is required.", warning.call_args.args[2])
        request = load_waitlist(self.db_path, item_id).front()
        self.assertEqual(request["borrower_id"], "00234")
        self.assertEqual(request["borrower_name"], "Example Waiter")
        self.assertEqual(request["borrower_role"], "Student")
        self.assertTrue(
            load_waitlist(self.db_path, available_item_id).is_empty()
        )

    def test_ready_pickup_cancels_or_creates_a_loan_for_matching_id(
        self,
    ) -> None:
        init_db(self.db_path)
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
        original_loan = borrow_item(
            self.db_path,
            LoanDraft(
                item_id=item_id,
                borrower_id="00123",
                borrower_name="First Borrower",
                borrower_role="Student",
                purpose="Lab",
                due_date=date(2026, 11, 30),
            ),
        )
        request_id = join_waitlist(
            self.db_path,
            WaitlistDraft(item_id, "00234", "Example Waiter", "Faculty"),
        )
        return_item(self.db_path, original_loan, "Good")
        attempts = []

        def use_window(window) -> None:
            splitter = window.findChild(QtWidgets.QSplitter)
            table = splitter.widget(0)
            panel = splitter.widget(1)
            pickup_button = next(
                button
                for button in panel.findChildren(QtWidgets.QPushButton)
                if button.text() == "Pick Up"
            )
            ready = panel.findChild(QtWidgets.QComboBox)
            active = panel.findChild(QtWidgets.QListWidget)
            self.assertFalse(pickup_button.isVisible())

            table.selectRow(0)
            self.assertTrue(pickup_button.isVisible())
            self.assertEqual(ready.currentData(), request_id)
            self.assertIn("Example Waiter", ready.currentText())
            self.assertEqual(table.item(0, 3).text(), "0")

            pickup_button.click()
            self.assertTrue(pickup_button.isVisible())
            self.assertEqual(active.count(), 0)

            pickup_button.click()
            self.assertFalse(pickup_button.isVisible())
            self.assertEqual(active.count(), 1)
            self.assertIn("Example Waiter", active.item(0).text())
            self.assertEqual(table.item(0, 3).text(), "0")
            self.assertTrue(table.item(0, 1).isSelected())

        def use_dialog(dialog) -> None:
            self.assertEqual(dialog.windowTitle(), "Pick Up · Multimeter")
            self.assertEqual(
                dialog.parentWidget().windowTitle(), "EngInventory"
            )
            attempts.append(dialog.windowTitle())
            box = dialog.findChild(QtWidgets.QDialogButtonBox)
            if len(attempts) == 1:
                box.button(
                    QtWidgets.QDialogButtonBox.StandardButton.Cancel
                ).click()
                self.assertEqual(
                    dialog.result(), QtWidgets.QDialog.DialogCode.Rejected
                )
                return

            borrower_id, purpose = dialog.findChildren(
                QtWidgets.QLineEdit,
                options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly,
            )
            borrower_id.setText("00000")
            purpose.setText("Lab session")
            save_button = box.button(
                QtWidgets.QDialogButtonBox.StandardButton.Save
            )
            save_button.click()
            self.assertEqual(list_active_loans(self.db_path, item_id), [])

            borrower_id.setText("00234")
            save_button.click()
            self.assertEqual(
                dialog.result(), QtWidgets.QDialog.DialogCode.Accepted
            )

        with patch.object(QtWidgets.QMessageBox, "warning") as warning:
            self.run_app(use_window, use_dialog)

        self.assertEqual(len(attempts), 2)
        warning.assert_called_once()
        self.assertIn("Borrower ID does not match", warning.call_args.args[2])
