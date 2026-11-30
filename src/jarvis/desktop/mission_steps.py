"""Mission step widgets: markers, rows and the step timeline."""

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QWidget,
)

from jarvis.desktop.presentation import (
    mission_timeline,
)

EXPANDED_STATES = {
    "queued",
    "waiting_dependency",
    "paused",
    "running",
    "cancelling",
    "needs_confirmation",
    "needs_clarification",
}


def caption(name=None):
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    if name:
        label.setObjectName(name)
    return label


STEP_COLORS = {
    "done": "#7fd1a6",
    "error": "#ee99b9",
    "running": "#87d2ff",
    "waiting": "#f6cf88",
    "idle": "#5f7a92",
}


class StepMarker(QWidget):
    """Painted state dot of one step, joined to its neighbours by a thin rail."""

    def __init__(self):
        super().__init__()
        self.kind, self.first, self.last, self.angle = "idle", True, True, 0
        self.setFixedWidth(18)
        self.setMinimumHeight(22)
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.advance)

    def advance(self):
        self.angle = (self.angle + 24) % 360
        self.update()

    def configure(self, kind, first, last, motion):
        self.kind, self.first, self.last = kind, first, last
        self.motion = motion
        self.sync()
        self.update()

    def sync(self):
        spinning = self.kind == "running" and getattr(self, "motion", False) and self.isVisible()
        if spinning != self.timer.isActive():
            self.timer.start() if spinning else self.timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self.sync()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(STEP_COLORS[self.kind])
        cx, cy, r = self.width() / 2, self.height() / 2, 6
        p.setPen(QPen(QColor(95, 122, 146, 120), 1))
        if not self.first:
            p.drawLine(int(cx), 0, int(cx), int(cy - r - 2))
        if not self.last:
            p.drawLine(int(cx), int(cy + r + 2), int(cx), self.height())
        box = QRectF(cx - r, cy - r, 2 * r, 2 * r)
        if self.kind == "done":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawEllipse(box)
            p.setPen(
                QPen(
                    QColor("#0b1825"),
                    1.6,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            p.drawPolyline(
                [
                    box.center() + QPointF(-3, 0),
                    box.center() + QPointF(-1, 2.2),
                    box.center() + QPointF(3, -2.4),
                ]
            )
        elif self.kind == "error":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawEllipse(box)
            p.setPen(QPen(QColor("#0b1825"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(box.center() + QPointF(-2.3, -2.3), box.center() + QPointF(2.3, 2.3))
            p.drawLine(box.center() + QPointF(-2.3, 2.3), box.center() + QPointF(2.3, -2.3))
        elif self.kind == "running":
            faint = QColor(color)
            faint.setAlpha(70)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(faint, 2))
            p.drawEllipse(box)
            p.setPen(QPen(color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(box, -self.angle * 16, 110 * 16)
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color, 1.6))
            p.drawEllipse(box.adjusted(1, 1, -1, -1))
        p.end()


class StepRow(QWidget):
    """One line of the mission timeline: a state marker and its plain-text label."""

    def __init__(self, selectable=False):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.marker = StepMarker()
        self.label = caption()
        if selectable:
            self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(self.marker)
        row.addWidget(self.label, 1)

    def text(self):
        return self.label.text()

    def show_step(self, step, first=True, last=True, motion=False):
        self.label.setText(step["text"])
        self.label.setStyleSheet(
            "color: #efb0bd;"
            if step["kind"] == "error"
            else "color: #dce8f6;"
            if step["kind"] in {"running", "waiting"}
            else "color: #91a9c1;"
        )
        self.marker.configure(step["kind"], first, last, motion)


def timeline(task, motion=False, selectable=False):
    """Full static timeline of a mission, for the Activity page."""
    rows = mission_timeline(task)
    widgets = []
    for index, step in enumerate(rows):
        row = StepRow(selectable)
        row.show_step(step, index == 0, index == len(rows) - 1, motion)
        widgets.append(row)
    return widgets
