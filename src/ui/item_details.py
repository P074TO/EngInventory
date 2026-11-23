"""Display a saved item and give access to borrowing it."""

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ..inventory_db import get_item
from .borrow_dialog import open_borrow_dialog


def open_item_details(
    parent: QtWidgets.QWidget, db_path: Path, item_id: int
) -> None:
    """Open the detail dialog for the given item ID."""
    row = get_item(db_path, item_id)
    if row is None:
        return
    name = row["name"]
    image_filename = row["image_filename"]
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(f"Item {item_id} · {name}")
    details_layout = QtWidgets.QVBoxLayout(dialog)
    photo_label = QtWidgets.QLabel("No photo available.")
    details_layout.addWidget(photo_label)
    # Use the original image for the larger detail preview.
    if image_filename:
        image_path = db_path.parent / "images" / image_filename
        pixmap = QtGui.QPixmap(str(image_path))
        if pixmap.isNull() is False:
            detail_pixmap = pixmap.scaled(
                480, 320, QtCore.Qt.AspectRatioMode.KeepAspectRatio
            )
            photo_label.setPixmap(detail_pixmap)

    borrow_button = QtWidgets.QPushButton("Borrow")
    details_layout.addWidget(borrow_button)

    def borrow_selected_item() -> None:
        open_borrow_dialog(dialog, db_path, item_id, name)

    borrow_button.clicked.connect(borrow_selected_item)

    dialog.exec()
