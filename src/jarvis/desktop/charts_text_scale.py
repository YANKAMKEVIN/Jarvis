"""« Taille des textes » (Jarvis au quotidien) applied to the dashboards.

Every font-size of their style sheets grows by ``TEXT_SCALE["delta"]`` pixels.
"""

from __future__ import annotations

import re

from PySide6.QtWidgets import QMainWindow, QWidget

TEXT_SCALE = {"delta": 0}
_FONT_SIZE = re.compile(r"font-size:\s*(\d+)px")


def set_text_delta(delta: int) -> None:
    TEXT_SCALE["delta"] = max(0, min(int(delta or 0), 12))


def scaled_style(style: str, delta: int | None = None) -> str:
    delta = TEXT_SCALE["delta"] if delta is None else delta
    if not delta or not style:
        return style
    return _FONT_SIZE.sub(lambda m: f"font-size: {int(m.group(1)) + delta}px", style)


def apply_text_scale(root: QWidget) -> QWidget:
    """Rescale the font sizes of `root` and its children from their original style."""
    for widget in (root, *root.findChildren(QWidget)):
        if not hasattr(widget, "_jarvis_unscaled_style"):
            widget._jarvis_unscaled_style = widget.styleSheet()  # type: ignore[attr-defined]
        if widget._jarvis_unscaled_style:  # type: ignore[attr-defined]
            widget.setStyleSheet(scaled_style(widget._jarvis_unscaled_style))  # type: ignore[attr-defined]
    return root


class TextScaledWindow(QMainWindow):
    """Dashboard page whose rebuilt content always follows the text size."""

    def setCentralWidget(self, widget):  # noqa: N802 - Qt API
        super().setCentralWidget(apply_text_scale(widget))
