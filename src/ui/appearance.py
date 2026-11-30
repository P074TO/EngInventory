"""Apply an accessible Qt dark palette and restore the desktop appearance."""

from collections.abc import Callable
from typing import cast

from PySide6 import QtCore, QtGui, QtWidgets


def make_theme_toggle() -> Callable[[bool], None]:
    """Capture the desktop style and return an O(1) toggle for this session."""
    instance = QtCore.QCoreApplication.instance()
    assert instance is not None
    app = cast(QtWidgets.QApplication, instance)
    desktop_style = app.style().name()
    desktop_palette = app.palette()

    def set_dark_mode(enabled: bool) -> None:
        if not enabled:
            app.setStyle(desktop_style)
            app.setPalette(desktop_palette)
            return

        app.setStyle("Fusion")
        palette = QtGui.QPalette()
        colors = QtGui.QPalette.ColorRole
        for role, value in (
            (colors.Window, "#222a33"),
            (colors.Base, "#18212a"),
            (colors.AlternateBase, "#25313c"),
            (colors.Button, "#303c48"),
            (colors.Text, "#eef2f6"),
            (colors.WindowText, "#eef2f6"),
            (colors.ButtonText, "#eef2f6"),
            (colors.PlaceholderText, "#a9bacb"),
            (colors.Highlight, "#4477aa"),
            (colors.HighlightedText, "#ffffff"),
            (colors.ToolTipBase, "#303c48"),
            (colors.ToolTipText, "#eef2f6"),
            (colors.Link, "#96c5ff"),
        ):
            palette.setColor(role, QtGui.QColor(value))
        for role in (colors.Text, colors.WindowText, colors.ButtonText):
            palette.setColor(
                QtGui.QPalette.ColorGroup.Disabled,
                role,
                QtGui.QColor("#98a6b5"),
            )
        app.setPalette(palette)

    return set_dark_mode
