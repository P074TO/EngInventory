"""Build the inventory details panel and its loan actions."""

from collections.abc import Callable
from pathlib import Path
from sqlite3 import Row

from PySide6 import QtCore, QtGui, QtWidgets

from ..accounts_db import Account, borrower_scope
from ..waitlist_db import count_waitlist_requests, list_ready_requests
from .borrow_dialog import open_borrow_dialog
from .pickup_dialog import open_pickup_dialog
from .return_dialog import open_return_dialog
from .waitlist_dialog import open_waitlist_dialog


def create_item_details_panel(
    db_path: Path,
    active_loans_for_item: Callable[[int], list[Row]],
    on_loan_changed: Callable[[int | None], None],
    current_account: Callable[[], Account | None],
) -> tuple[QtWidgets.QWidget, Callable[[Row | None, str | None], None]]:
    """Build the details panel and return its item display callback.

    Pass the returned loan ID to on_loan_changed after saving a return.
    Pass None after saving a borrow or pickup so loans reload in order.
    """
    selection_prompt = "Select an item to view its details."
    panel = QtWidgets.QWidget()
    details_layout = QtWidgets.QVBoxLayout(panel)
    photo_label = QtWidgets.QLabel()
    details_label = QtWidgets.QLabel(selection_prompt)
    # Display saved text literally, including angle brackets.
    details_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)

    borrow_button = QtWidgets.QPushButton("Borrow")
    borrow_button.setEnabled(False)
    join_waitlist_button = QtWidgets.QPushButton("Join Waitlist")
    join_waitlist_button.hide()

    loans_group = QtWidgets.QGroupBox("Active loans")
    loans_group.setObjectName("active_loan_group")
    loans_layout = QtWidgets.QVBoxLayout(loans_group)
    loan_list = QtWidgets.QListWidget()
    return_button = QtWidgets.QPushButton("Return")
    return_button.setEnabled(False)
    loans_layout.addWidget(loan_list)
    loans_layout.addWidget(return_button)
    loans_group.hide()

    ready_group = QtWidgets.QGroupBox("Ready for pickup")
    ready_layout = QtWidgets.QHBoxLayout(ready_group)
    ready_requests = QtWidgets.QComboBox()
    ready_requests.setAccessibleName("Ready requests")
    ready_requests.setSizeAdjustPolicy(
        QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    ready_requests.setMinimumContentsLength(12)
    pickup_button = QtWidgets.QPushButton("Pick Up")
    ready_layout.addWidget(ready_requests, stretch=1)
    ready_layout.addWidget(pickup_button)
    ready_group.hide()

    details_layout.addWidget(photo_label)
    details_layout.addWidget(details_label)
    details_layout.addWidget(borrow_button)
    details_layout.addWidget(join_waitlist_button)
    details_layout.addWidget(ready_group)
    details_layout.addWidget(loans_group, stretch=1)
    details_layout.addStretch()

    selected_item: Row | None = None
    loan_id_role = QtCore.Qt.ItemDataRole.UserRole

    def show_active_loans(item_id: int | None) -> None:
        """Replace the listed loans and clear any previous loan selection."""
        loan_list.clear()
        return_button.setEnabled(False)
        loans_group.setVisible(item_id is not None)
        if item_id is None:
            return

        loans = active_loans_for_item(item_id)
        loans_group.setTitle(f"Active loans ({len(loans)})")
        for loan in loans:
            loan_id = loan["loan_id"]
            entry = QtWidgets.QListWidgetItem(
                f"#{loan_id} · {loan['borrower_name']}\nDue {loan['due_date']}"
            )
            # Keep the database ID separate from the text users see.
            entry.setData(loan_id_role, loan_id)
            loan_list.addItem(entry)

    def show_ready_requests(item_id: int | None) -> None:
        """Show available pickups for the item and clear stale selections."""
        ready_requests.clear()
        requests = (
            list_ready_requests(
                db_path,
                item_id,
                owner_account_id=borrower_scope(current_account()),
            )
            if item_id is not None
            else []
        )
        for request in requests:
            request_id = request["request_id"]
            ready_requests.addItem(
                f"#{request_id} · {request['borrower_name']}", request_id
            )
        ready_group.setVisible(bool(requests))

    def show_details(item: Row, condition: str) -> None:
        """Show stock for one condition and the Good row's waiting count."""
        quantity = item[f"{condition.lower()}_quantity"]
        available = item["available_quantity"] if condition == "Good" else 0
        details = (
            f"{item['name']}\n"
            f"Quantity: {quantity}\n"
            f"Available: {available}\n"
            f"Condition: {condition}\n"
            f"Storage location: {item['storage_location']}"
        )
        if condition == "Good" and selected_item is not None:
            waiting = count_waitlist_requests(db_path, item["item_id"])
            if waiting or available <= 0:
                details += f"\nWaiting: {waiting}"
        details_label.setText(details)

    def show_item(item: Row | None, condition: str | None) -> None:
        """Display the selected condition or reset the panel."""
        nonlocal selected_item
        account = current_account()
        selected_item = (
            item if condition == "Good" and account is not None else None
        )
        out_of_stock = (
            selected_item is not None
            and selected_item["available_quantity"] <= 0
        )
        can_borrow = selected_item is not None and not out_of_stock
        borrow_button.setEnabled(can_borrow)
        borrow_button.setVisible(can_borrow)
        join_waitlist_button.setEnabled(out_of_stock)
        join_waitlist_button.setVisible(out_of_stock)
        item_id = (
            selected_item["item_id"] if selected_item is not None else None
        )
        show_active_loans(item_id)
        show_ready_requests(item_id)

        if item is None or condition is None:
            photo_label.clear()
            details_label.setText(
                selection_prompt if account is not None else ""
            )
            return

        show_details(item, condition)

        # Scale the original photo for the panel preview.
        image_filename = item["image_filename"]
        if image_filename:
            image_path = db_path.parent / "images" / image_filename
            pixmap = QtGui.QPixmap(str(image_path))

            if not pixmap.isNull():
                preview = pixmap.scaled(
                    280, 180, QtCore.Qt.AspectRatioMode.KeepAspectRatio
                )
                photo_label.setPixmap(preview)
                return

        photo_label.setText("No photo available.")

    def borrow_selected_item() -> None:
        actor = current_account()
        if (
            actor is not None
            and selected_item is not None
            and selected_item["available_quantity"] > 0
        ):
            saved = open_borrow_dialog(
                panel.window(),
                db_path,
                selected_item["item_id"],
                selected_item["name"],
                actor,
            )
            if saved:
                on_loan_changed(None)

    def join_selected_waitlist() -> None:
        item = selected_item
        actor = current_account()
        if (
            actor is not None
            and item is not None
            and open_waitlist_dialog(
                panel.window(), db_path, item["item_id"], item["name"], actor
            )
        ):
            show_details(item, "Good")

    def pick_up_selected_request() -> None:
        item = selected_item
        actor = current_account()
        request_id = ready_requests.currentData()
        if (
            actor is not None
            and item is not None
            and type(request_id) is int
            and open_pickup_dialog(
                panel.window(), db_path, request_id, item["name"], actor
            )
        ):
            on_loan_changed(None)

    def update_return_button() -> None:
        return_button.setEnabled(bool(loan_list.selectedItems()))

    def return_selected_loan() -> None:
        selection = loan_list.selectedItems()
        actor = current_account()
        if actor is None or not selection:
            return

        loan_id = selection[0].data(loan_id_role)
        if open_return_dialog(panel.window(), db_path, loan_id, actor):
            on_loan_changed(loan_id)

    borrow_button.clicked.connect(borrow_selected_item)
    join_waitlist_button.clicked.connect(join_selected_waitlist)
    pickup_button.clicked.connect(pick_up_selected_request)
    loan_list.itemSelectionChanged.connect(update_return_button)
    return_button.clicked.connect(return_selected_loan)
    return panel, show_item
