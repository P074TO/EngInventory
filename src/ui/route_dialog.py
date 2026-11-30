"""Display a walking route and the item's final shelf or bin label."""

from pathlib import Path

from PySide6 import QtCore, QtWidgets

from ..storage_layout import load_layout


def show_storage_route(
    parent: QtWidgets.QWidget,
    db_path: Path,
    storage_location: str,
    *,
    demo: bool,
) -> None:
    """Open directions from the layout configured for this data directory."""
    layout_path = db_path.parent / "storage_layout.json"
    sample_layout = demo and not layout_path.is_file()
    if sample_layout:
        layout_path = Path(__file__).parents[1] / "demo_layout.json"

    title = "Storage Route"
    try:
        layout = load_layout(layout_path)
    except FileNotFoundError:
        QtWidgets.QMessageBox.information(
            parent,
            title,
            "Add storage_layout.json to the inventory data folder.",
        )
        return
    except (OSError, TypeError, ValueError) as error:
        QtWidgets.QMessageBox.warning(parent, title, str(error))
        return

    waypoints = layout.route_to(storage_location)
    if waypoints is None:
        QtWidgets.QMessageBox.information(
            parent, title, "There is no mapped route to this storage location."
        )
        return

    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(
        "Storage Route — Sample Lab" if sample_layout else title
    )
    dialog.resize(390, 300)
    content = QtWidgets.QVBoxLayout(dialog)
    summary = QtWidgets.QLabel(f"Pickup location: {storage_location}")
    summary.setTextFormat(QtCore.Qt.TextFormat.PlainText)
    summary.setWordWrap(True)
    content.addWidget(summary)
    stops = QtWidgets.QListWidget()
    for index, waypoint in enumerate(waypoints, 1):
        stops.addItem(f"{index}. {waypoint}")
    content.addWidget(stops)
    close = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.StandardButton.Close
    )
    close.rejected.connect(dialog.reject)
    content.addWidget(close)
    dialog.exec()
