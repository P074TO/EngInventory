"""Build the inventory table and connect its actions."""

from pathlib import Path
from sqlite3 import Error as SQLiteError
from sqlite3 import Row
from time import perf_counter

from PySide6 import QtCore, QtGui, QtWidgets

from ..accounts_db import Account, borrower_scope
from ..dsa.avl_tree import AVLTree
from ..dsa.hash_table import HashTable
from ..dsa.linked_list import LinkedList
from ..dsa.stack import Stack
from ..dsa.trie import Trie
from ..inventory_db import delete_item, get_item, list_items
from ..loans_db import load_active_loan_list, undo_return
from ..photos import get_thumbnail_path
from ..search_metrics import record_search_timing
from .add_item_dialog import open_add_item_dialog
from .appearance import make_theme_toggle
from .backup_menu import create_backup_button
from .bonus_dialogs import open_pickup_board, open_scan_dialog, open_statistics
from .item_details import create_item_details_panel
from .overdue_dialog import open_overdue_dialog
from .register_dialog import open_register_dialog
from .reports_menu import create_reports_button
from .route_dialog import show_storage_route
from .sign_in_dialog import open_sign_in_dialog


def create_inventory_window(
    db_path: Path, *, demo: bool = False
) -> QtWidgets.QWidget:
    """Build the locked inventory window and load its catalog at sign-in.

    Building the AVL indexes takes O(n log n) time for bounded fields.
    Trie construction also depends on name lengths and duplicate counts.
    Rendering k matches takes O(k) time and space, with at most three
    condition rows per item, plus database access and image processing.
    """
    window = QtWidgets.QWidget()

    window.setWindowTitle("EngInventory")
    window.resize(1050, 540)
    active_account: Account | None = None

    def is_admin() -> bool:
        return active_account is not None and active_account.role == "Admin"

    add_item_button = QtWidgets.QPushButton("Add Item")
    delete_item_button = QtWidgets.QPushButton("Delete Item")
    overdue_button = QtWidgets.QPushButton("Overdue")
    undo_button = QtWidgets.QPushButton("Undo Last Return")
    reports_button = create_reports_button(window, db_path, is_admin)
    accounts_button = QtWidgets.QPushButton("Accounts")
    accounts_menu = QtWidgets.QMenu(accounts_button)
    register_action = accounts_menu.addAction("Register Borrower…")
    accounts_button.setMenu(accounts_menu)
    backup_button = create_backup_button(
        window, db_path, is_admin, lambda: sign_out()
    )
    tools_button = QtWidgets.QPushButton("Tools")
    tools_menu = QtWidgets.QMenu(tools_button)
    tools_button.setMenu(tools_menu)
    pickup_board_action = tools_menu.addAction("Ready for Pickup…")
    statistics_action = tools_menu.addAction("Inventory Statistics…")
    scan_action = tools_menu.addAction("Scan Item ID…")
    route_action = tools_menu.addAction("Storage Route…")
    dark_mode_action = tools_menu.addAction("Dark Mode")
    dark_mode_action.setCheckable(True)
    dark_mode_action.toggled.connect(make_theme_toggle())
    sign_out_button = QtWidgets.QPushButton("Sign Out")
    search_input = QtWidgets.QLineEdit()
    search_input.setPlaceholderText(
        "Search by name, item ID, or serial number"
    )
    search_input.setAccessibleName("Search inventory")
    search_input.setClearButtonEnabled(True)
    suggestion_model = QtCore.QStringListModel(search_input)
    completer = QtWidgets.QCompleter(suggestion_model, search_input)
    # Display the suggestions supplied by the trie in their existing order.
    completer.setCompletionMode(
        QtWidgets.QCompleter.CompletionMode.UnfilteredPopupCompletion
    )
    completer.setMaxVisibleItems(8)
    # Apply only accepted suggestions so moving through the popup keeps
    # the current search results in place.
    completer.setWidget(search_input)
    completion_popup = completer.popup()
    assert completion_popup is not None
    category_filter = QtWidgets.QComboBox()
    category_filter.setAccessibleName("Filter by category")
    category_filter.setMaximumWidth(230)
    no_matches_label = QtWidgets.QLabel("No matching items.")
    no_matches_label.hide()

    table = QtWidgets.QTableWidget()
    # Keep the table read only so edits cannot bypass SQLite validation.
    table.setEditTriggers(
        QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers
    )
    table.setSelectionBehavior(
        QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows
    )
    table.setSelectionMode(
        QtWidgets.QAbstractItemView.SelectionMode.SingleSelection
    )

    headers = [
        "Photo",
        "ID",
        "Name",
        "Available",
        "Condition",
        "Quantity",
        "Location",
    ]
    conditions = ("Good", "Damaged", "Lost")
    stock_key_role = QtCore.Qt.ItemDataRole.UserRole

    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setColumnWidth(1, 55)  # Item ID
    table.setColumnWidth(5, 80)  # Quantity
    table.verticalHeader().setDefaultSectionSize(70)
    table.setIconSize(QtCore.QSize(64, 64))

    layout = QtWidgets.QVBoxLayout(window)
    toolbar = QtWidgets.QHBoxLayout()
    toolbar.addWidget(search_input, stretch=1)
    toolbar.addWidget(category_filter)
    toolbar.addWidget(add_item_button)
    toolbar.addWidget(delete_item_button)
    toolbar.addWidget(overdue_button)
    toolbar.addWidget(undo_button)
    toolbar.addWidget(reports_button)
    toolbar.addWidget(accounts_button)
    toolbar.addWidget(backup_button)
    toolbar.addWidget(tools_button)
    toolbar.addWidget(sign_out_button)
    layout.addLayout(toolbar)
    layout.addWidget(no_matches_label)

    inventory: list[Row] = []
    displayed_items: list[Row] = []
    items_by_id = HashTable[str, Row]()
    items_by_serial = HashTable[str, Row]()
    items_by_category = AVLTree[tuple[str, str, int], Row]()
    names_by_prefix = Trie()
    active_loans = LinkedList[Row]()
    return_history = Stack[int]()
    scanned_item_id: int | None = None

    def selected_stock_key() -> tuple[int, str] | None:
        """Return the selected item's ID and condition, if any."""
        selected_cells = table.selectedItems()
        if not selected_cells:
            return None

        photo_cell = table.item(selected_cells[0].row(), 0)
        return (
            photo_cell.data(stock_key_role) if photo_cell is not None else None
        )

    def update_details() -> None:
        """Load current stock for the selected condition."""
        key = selected_stock_key() if active_account is not None else None
        delete_item_button.setEnabled(is_admin() and key is not None)
        route_action.setEnabled(key is not None)
        if key is None:
            show_item(None, None)
        else:
            item_id, condition = key
            show_item(get_item(db_path, item_id), condition)

    def render_items(items: list[Row]) -> None:
        """Render the condition rows and retain the exact selected row."""
        nonlocal displayed_items
        # A broad prefix can return the same rows in the same order.
        if items == displayed_items:
            update_details()
            return

        selected_key = selected_stock_key()
        # Keep the Good row at zero so staff can still see loans and waitlists.
        stock_rows = [
            (item, condition, item[f"{condition.lower()}_quantity"])
            for item in items
            for condition in conditions
            if condition in ("Good", item["condition"])
            or item[f"{condition.lower()}_quantity"] > 0
        ]
        # Replacing cells can emit intermediate selection changes.
        with QtCore.QSignalBlocker(table):
            table.clearSelection()
            table.setRowCount(len(stock_rows))

            for row_index, (item, condition, quantity) in enumerate(
                stock_rows
            ):
                stock_key = (item["item_id"], condition)
                image_filename = item["image_filename"]
                photo_cell = QtWidgets.QTableWidgetItem()
                photo_cell.setData(stock_key_role, stock_key)
                if image_filename:
                    thumbnail = get_thumbnail_path(db_path, image_filename)
                    if thumbnail:
                        photo_cell.setIcon(QtGui.QIcon(str(thumbnail)))
                table.setItem(row_index, 0, photo_cell)

                values = (
                    item["item_id"],
                    item["name"],
                    item["available_quantity"] if condition == "Good" else 0,
                    condition,
                    quantity,
                    item["storage_location"],
                )
                for column_index, value in enumerate(values, 1):
                    table.setItem(
                        row_index,
                        column_index,
                        QtWidgets.QTableWidgetItem(str(value)),
                    )

                if stock_key == selected_key:
                    table.selectRow(row_index)

        displayed_items = items
        update_details()

    def exact_matches(query: str) -> list[Row]:
        """Return an exact ID match and serial match, keeping each item once."""
        id_match = items_by_id.get(query)
        serial_match = items_by_serial.get(query)
        matches = [id_match] if id_match is not None else []

        if serial_match is not None and (
            id_match is None or serial_match["item_id"] != id_match["item_id"]
        ):
            matches.append(serial_match)

        return matches

    def refresh_categories() -> None:
        """Rebuild the dropdown and keep the selected category when possible."""
        selected_category = category_filter.currentData()
        with QtCore.QSignalBlocker(category_filter):
            category_filter.clear()
            category_filter.addItem("All categories", None)

            previous_key: str | None = None
            for item in items_by_category.in_order_traversal():
                label = item["category"]
                key = label.casefold()
                if key != previous_key:
                    category_filter.addItem(label, key)
                    previous_key = key

            selected_index = category_filter.findData(selected_category)
            category_filter.setCurrentIndex(max(0, selected_index))

    def name_suggestions(rows: list[Row], query: str) -> list[str]:
        """Return distinct names from the ordered prefix results."""
        suggestions: list[str] = []
        query_key = query.casefold()
        previous_key: str | None = None
        for item in rows:
            name = item["name"]
            key = name.casefold()
            if key != previous_key and key != query_key:
                suggestions.append(name)
                if len(suggestions) == completer.maxVisibleItems():
                    break
            previous_key = key
        return suggestions

    def search_items(query: str, category: str | None) -> list[Row]:
        """Return exact matches first, followed by distinct prefix matches."""
        exact = [
            item
            for item in exact_matches(query)
            if category is None or item["category"].casefold() == category
        ]
        exact_ids = [item["item_id"] for item in exact]
        prefix_rows: list[Row] = []

        for item_id in names_by_prefix.search_prefix(query):
            item = items_by_id.get(str(item_id))
            if item is not None and (
                category is None or item["category"].casefold() == category
            ):
                prefix_rows.append(item)

        suggestion_model.setStringList(name_suggestions(prefix_rows, query))
        return exact + [
            item for item in prefix_rows if item["item_id"] not in exact_ids
        ]

    def apply_filters() -> None:
        """Render rows satisfying the current search and category."""
        if active_account is None:
            no_matches_label.hide()
            suggestion_model.setStringList([])
            completion_popup.hide()
            render_items([])
            return

        query = search_input.text().strip()
        category = category_filter.currentData()

        if scanned_item_id is not None:
            item = items_by_id.get(str(scanned_item_id))
            items = (
                [item]
                if item is not None
                and (
                    category is None or item["category"].casefold() == category
                )
                else []
            )
            suggestion_model.setStringList([])
        elif query:
            items = search_items(query, category)
        elif category is None:
            items = inventory
        else:
            # A NUL after the category bounds the range to that exact key.
            items = items_by_category.range_query(
                (category, "", 0), (f"{category}\0", "", 0)
            )

        if not query:
            suggestion_model.setStringList([])

        no_matches_label.setVisible(bool(query or category) and not items)
        render_items(items)

        if search_input.hasFocus() and suggestion_model.rowCount():
            popup_rect = search_input.rect()
            popup_rect.setWidth(min(popup_rect.width(), 360))
            completer.complete(popup_rect)
        else:
            completion_popup.hide()

    def on_search_changed() -> None:
        """Time filtering through the synchronous table update."""
        nonlocal scanned_item_id
        scanned_item_id = None
        started = perf_counter()
        apply_filters()
        elapsed_ms = (perf_counter() - started) * 1000
        if active_account is not None:
            record_search_timing(
                db_path, len(inventory), table.rowCount(), elapsed_ms
            )

    def use_suggestion(name: str) -> None:
        search_input.setText(name)
        completion_popup.hide()

    def refresh_items() -> None:
        """Reload the inventory and its indexes after an item or loan saves."""
        nonlocal inventory, items_by_id, items_by_serial, items_by_category
        nonlocal names_by_prefix
        items_by_id = HashTable()
        items_by_serial = HashTable()
        items_by_name = AVLTree[tuple[str, int], Row]()
        items_by_category = AVLTree()
        names_by_prefix = Trie()

        rows = list_items(db_path) if active_account is not None else []
        for item in rows:
            item_id = item["item_id"]
            name = item["name"]
            name_key = name.casefold()
            category_key = item["category"].casefold()
            # The exact ID key matches the text in the visible ID column.
            items_by_id.insert(str(item_id), item)
            items_by_serial.insert(item["serial_no"], item)
            items_by_name.insert((name_key, item_id), item)
            items_by_category.insert((category_key, name_key, item_id), item)
            names_by_prefix.insert(name, item_id)

        inventory = items_by_name.in_order_traversal()
        refresh_categories()
        apply_filters()

    def active_loans_for_item(item_id: int) -> list[Row]:
        """Read one item's open loans from the shared list in due-date order."""
        return [
            loan
            for loan in active_loans.traverse()
            if loan["item_id"] == item_id
        ]

    def load_session_loans() -> LinkedList[Row]:
        if active_account is None:
            return LinkedList()
        if is_admin():
            return load_active_loan_list(db_path)
        return load_active_loan_list(
            db_path, owner_account_id=borrower_scope(active_account)
        )

    def refresh_after_loan_change(returned_loan_id: int | None) -> None:
        """Update the active list after a committed loan change."""
        nonlocal active_loans
        if returned_loan_id is not None and is_admin():
            # Keep one undo candidate for this session.
            if not return_history.is_empty():
                return_history.pop()
            return_history.push(returned_loan_id)
            undo_button.setEnabled(True)
        # A new loan can be due before loans already in the list.
        if returned_loan_id is None or not active_loans.remove(
            returned_loan_id
        ):
            active_loans = load_session_loans()
        refresh_items()

    def undo_last_return() -> None:
        """Confirm the reversal and clear the option after it commits."""
        if not is_admin() or return_history.is_empty():
            return

        loan_id = return_history.peek()
        buttons = QtWidgets.QMessageBox.StandardButton
        answer = QtWidgets.QMessageBox.question(
            window,
            "Undo last return",
            f"Reopen loan #{loan_id} and reverse its return?",
            buttons.Yes | buttons.Cancel,
            buttons.Cancel,
        )
        if answer != buttons.Yes:
            return

        try:
            undo_return(db_path, loan_id, actor=active_account)
        except ValueError as error:
            QtWidgets.QMessageBox.warning(
                window, "Undo unavailable", str(error)
            )
        except SQLiteError:
            QtWidgets.QMessageBox.warning(
                window,
                "Undo unavailable",
                "Could not undo the return. Try again.",
            )
        else:
            return_history.pop()
            undo_button.setEnabled(False)
            refresh_after_loan_change(None)

    details_panel, show_item = create_item_details_panel(
        db_path,
        active_loans_for_item,
        refresh_after_loan_change,
        lambda: active_account,
    )

    splitter = QtWidgets.QSplitter()
    splitter.addWidget(table)
    splitter.addWidget(details_panel)
    splitter.setSizes([700, 350])
    layout.addWidget(splitter)

    table.itemSelectionChanged.connect(update_details)
    search_input.textChanged.connect(on_search_changed)
    completer.activated.connect(use_suggestion)
    category_filter.currentIndexChanged.connect(apply_filters)

    def add_inventory_item() -> None:
        if (
            active_account is not None
            and is_admin()
            and open_add_item_dialog(window, db_path, active_account)
        ):
            refresh_items()

    def delete_inventory_item() -> None:
        key = selected_stock_key()
        if key is None or active_account is None or not is_admin():
            return
        item_id, _ = key
        buttons = QtWidgets.QMessageBox.StandardButton
        answer = QtWidgets.QMessageBox.question(
            window,
            "Delete item?",
            f"Delete item #{item_id} and its photo?",
            buttons.Yes | buttons.Cancel,
            buttons.Cancel,
        )
        if answer != buttons.Yes:
            return
        try:
            delete_item(db_path, item_id, actor=active_account)
        except (ValueError, SQLiteError) as error:
            QtWidgets.QMessageBox.warning(
                window, "Could not delete item", str(error)
            )
        else:
            refresh_items()

    def show_overdue() -> None:
        if is_admin():
            open_overdue_dialog(window, db_path)

    def register_account() -> None:
        if active_account is not None and is_admin():
            open_register_dialog(window, db_path, active_account)

    def show_pickup_board() -> None:
        if active_account is None:
            return
        try:
            open_pickup_board(window, db_path, active_account)
        except SQLiteError:
            QtWidgets.QMessageBox.warning(
                window, "Ready for Pickup", "Could not load reservations."
            )

    def show_statistics() -> None:
        if not is_admin():
            return
        try:
            open_statistics(window, db_path)
        except SQLiteError:
            QtWidgets.QMessageBox.warning(
                window, "Inventory Statistics", "Could not load statistics."
            )

    def scan_item() -> None:
        nonlocal scanned_item_id
        if active_account is None:
            return
        item_id = open_scan_dialog(
            window, lambda value: items_by_id.contains(str(value))
        )
        if item_id is None:
            return
        scanned_item_id = item_id
        with (
            QtCore.QSignalBlocker(search_input),
            QtCore.QSignalBlocker(category_filter),
        ):
            search_input.setText(str(item_id))
            category_filter.setCurrentIndex(0)
        apply_filters()
        if table.rowCount():
            table.selectRow(0)

    def open_route() -> None:
        key = selected_stock_key()
        if active_account is None or key is None:
            return
        item = items_by_id.get(str(key[0]))
        if item is not None:
            show_storage_route(
                window, db_path, item["storage_location"], demo=demo
            )

    def set_session(account: Account | None) -> None:
        """Replace session data and refresh the controls for this role."""
        nonlocal active_account, active_loans, return_history, scanned_item_id
        active_account = account
        scanned_item_id = None
        admin = is_admin()
        signed_in = account is not None
        active_loans = load_session_loans()
        return_history = Stack()
        with QtCore.QSignalBlocker(search_input):
            search_input.clear()
        for control in (search_input, category_filter, table, sign_out_button):
            control.setEnabled(signed_in)
        for control in (
            add_item_button,
            delete_item_button,
            overdue_button,
            undo_button,
            reports_button,
            accounts_button,
            backup_button,
        ):
            control.setVisible(admin or not signed_in)
            control.setEnabled(admin)
        tools_button.setEnabled(signed_in)
        statistics_action.setVisible(admin)
        undo_button.setEnabled(False)
        refresh_items()

    def request_sign_in() -> None:
        """Open sign-in over the visible shell and load the authorized view."""
        if not window.isVisible():
            return
        account = open_sign_in_dialog(window, db_path)
        if account is None:
            window.close()
            return
        set_session(account)
        if is_admin():
            open_overdue_dialog(window, db_path, only_if_overdue=True)

    def sign_out() -> None:
        if active_account is not None:
            set_session(None)
            QtCore.QTimer.singleShot(0, window, request_sign_in)

    add_item_button.clicked.connect(add_inventory_item)
    delete_item_button.clicked.connect(delete_inventory_item)
    overdue_button.clicked.connect(show_overdue)
    register_action.triggered.connect(register_account)
    pickup_board_action.triggered.connect(show_pickup_board)
    statistics_action.triggered.connect(show_statistics)
    scan_action.triggered.connect(scan_item)
    route_action.triggered.connect(open_route)
    undo_button.clicked.connect(undo_last_return)
    sign_out_button.clicked.connect(sign_out)

    set_session(None)
    QtCore.QTimer.singleShot(0, window, request_sign_in)
    return window
