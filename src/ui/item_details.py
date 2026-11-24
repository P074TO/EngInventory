"""Build the inventory details panel and its Borrow action."""

from collections.abc import Callable
from pathlib import Path
from sqlite3 import Row

from PySide6 import QtCore, QtGui, QtWidgets

from .borrow_dialog import open_borrow_dialog


def create_item_details_panel(
    db_path: Path, on_borrowed: Callable[[], None]
) -> tuple[QtWidgets.QWidget, Callable[[Row | None], None]]:
    """Build the details panel and return its item display callback.

    Call on_borrowed after the Borrow dialog saves a loan.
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

    details_layout.addWidget(photo_label)
    details_layout.addWidget(details_label)
    details_layout.addWidget(borrow_button)
    details_layout.addStretch()

    selected_item: Row | None = None

    def show_item(item: Row | None) -> None:
        """Display the item or reset the panel on empty selection."""
        nonlocal selected_item
        selected_item = item
        borrow_button.setEnabled(
            item is not None and item["available_quantity"] > 0
        )

        if item is None:
            photo_label.clear()
            details_label.setText(selection_prompt)
            return

        details_label.setText(
            f"{item['name']}\n"
            f"Quantity: {item['quantity']}\n"
            f"Available: {item['available_quantity']}\n"
            f"Condition: {item['condition']}\n"
            f"Storage location: {item['storage_location']}"
        )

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
        if selected_item is not None:
            saved = open_borrow_dialog(
                panel.window(),
                db_path,
                selected_item["item_id"],
                selected_item["name"],
            )
            if saved:
                on_borrowed()

    borrow_button.clicked.connect(borrow_selected_item)
    return panel, show_item
