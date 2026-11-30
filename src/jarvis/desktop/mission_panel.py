"""Glanceable mission state beside the assistant, using its shared controller."""

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvis.desktop.presentation import (
    MISSION_GUIDANCE,
    TASK_TEXT,
    mission_progress,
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


class MissionPanel(QFrame):
    def __init__(self, controller, compact=False):
        super().__init__()
        self.controller, self.compact = controller, compact
        self.identity = None
        self.expanded = False
        self.bound_task = None
        self.dense = False
        self.setObjectName("missionPanel")
        self.setAccessibleName("Suivi de la mission en cours")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(9)
        self.heading = caption("eyebrow")
        self.objective = caption()
        self.objective.setStyleSheet("font-size: 18px; font-weight: 500;")
        self.state = caption()
        self.steps = [StepRow() for _ in range(3)]
        self.current = StepRow()
        self.guidance = caption("subtitle")
        self.rail = QVBoxLayout()
        self.rail.setSpacing(0)
        for widget in (*self.steps, self.current):
            self.rail.addWidget(widget)
        for widget in (self.heading, self.objective, self.state):
            layout.addWidget(widget)
        layout.addLayout(self.rail)
        layout.addWidget(self.guidance)
        self.summary = QPushButton()
        self.summary.setObjectName("missionSummary")
        self.summary.clicked.connect(self.open_details)
        layout.addWidget(self.summary)
        buttons = QHBoxLayout()
        self.details = QPushButton("Détails →")
        self.details.clicked.connect(self.open_details)
        self.cancel = QPushButton("Annuler la mission")
        self.cancel.setObjectName("cancelMission")
        self.cancel.setToolTip(
            "Demander l’arrêt de la mission. Une action déjà lancée peut se terminer."
        )
        self.pressed_task_id = None
        self.cancel.pressed.connect(self.capture_cancel_target)
        self.cancel.clicked.connect(
            lambda: controller.cancel_task(self.pressed_task_id) if self.pressed_task_id else None
        )
        self.dismiss = QPushButton("Masquer")
        self.dismiss.clicked.connect(self.dismiss_bilan)
        for widget in (self.details, self.cancel, self.dismiss):
            buttons.addWidget(widget)
        self.learn = QPushButton("Retenir la dernière réussite…")
        self.learn.setAccessibleName("Mémoriser la dernière mission réussie comme procédure")
        self.learn.clicked.connect(lambda: controller.experience.history().learn())
        buttons.addWidget(self.learn)
        self.buttons = buttons
        layout.addLayout(buttons)
        self.opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self.fade = QPropertyAnimation(self.opacity, b"opacity", self)
        self.fade.setDuration(220)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setVisible(False)

    def dismiss_bilan(self):
        task = self.bound_task
        if task and task["status"] not in EXPANDED_STATES:
            self.controller.hidden_mission_bilan = task["id"]
            self.controller.changed.emit()

    def capture_cancel_target(self):
        self.pressed_task_id = self.bound_task["id"] if self.bound_task else None

    def open_details(self):
        if self.bound_task:
            self.controller.select_mission(self.bound_task["id"])
        self.controller.mission_details_requested.emit()

    def render(self, task=None, dense=False):
        c = self.controller
        task = task if task is not None else c.task
        self.bound_task, self.dense = task, dense
        shown = bool(task and task["id"] != c.hidden_mission_bilan)
        if not shown:
            self.fade.stop()
            self.opacity.setOpacity(1)
            self.identity = None
            self.expanded = False
            self.hide()
            return False
        status = task["status"]
        self.expanded = status in EXPANDED_STATES
        objective = " ".join((task.get("objective") or "Votre mission").split())
        state = TASK_TEXT.get(status, TASK_TEXT["unknown"])
        color = (
            "#ee99b9"
            if status in {"failed", "unknown", "budget_exceeded"}
            else "#c5adff"
            if c.voice_state in {"thinking", "speaking"}
            else "#87d2ff"
        )
        self.setStyleSheet(
            "QFrame#missionPanel { background: rgba(22, 40, 57, 195); border: 1px solid #2b455c; "
            "border-left: 2px solid " + color + "; border-radius: 14px; } "
            "QPushButton#missionSummary { text-align: left; background: transparent; border: 0; padding: 0; }"
        )
        heading = (
            "EN PAUSE"
            if status == "paused"
            else "EN ATTENTE"
            if status in {"queued", "waiting_dependency"}
            else "MISSION EN COURS"
            if status in {"running", "cancelling"}
            else "VOTRE ACCORD VOCAL"
            if status == "needs_confirmation"
            else "PRÉCISION DEMANDÉE"
        )
        self.heading.setText(
            heading + " · " + mission_progress(task).upper()
            if task["step_count"] or status in {"running", "cancelling"}
            else heading
        )
        available = max(150, self.width() - 36)
        self.objective.setText(
            self.objective.fontMetrics().elidedText(
                objective,
                Qt.TextElideMode.ElideRight,
                int(available * (1.7 if self.expanded and not dense else 1)),
            )
        )
        self.objective.setToolTip(objective)
        self.state.setText(state)
        current = task.get("current", "")
        motion = not c.reduced_motion
        rows = mission_timeline(task, limit=1 if dense else 3)
        under_way = (
            rows.pop()
            if rows and rows[-1]["kind"] == "running" and status in {"running", "cancelling"}
            else None
        )
        last_steps = [row for row in rows if row["kind"] in {"done", "error"}]
        for index, widget in enumerate(self.steps):
            shown = not self.compact and self.expanded and index < len(last_steps)
            if index < len(last_steps):
                widget.show_step(
                    last_steps[index],
                    index == 0,
                    index == len(last_steps) - 1 and under_way is None,
                    motion,
                )
            widget.setVisible(shown)
        self.current.show_step(
            under_way or {"text": "En cours · " + current if current else "", "kind": "running"},
            not last_steps,
            True,
            motion,
        )
        self.guidance.setText(MISSION_GUIDANCE.get(status, MISSION_GUIDANCE["unknown"]))
        for widget in (self.heading, self.current, self.guidance):
            widget.setVisible(
                not self.compact and not dense and self.expanded and bool(widget.text())
            )
        self.objective.setVisible(not self.compact)
        self.state.setVisible(not self.compact)
        self.summary.setVisible(self.compact)
        short = self.fontMetrics().elidedText(
            objective, Qt.TextElideMode.ElideRight, max(150, self.width() - 36)
        )
        stage = ("En cours · " + current) if current and status == "running" else state
        stage = self.fontMetrics().elidedText(
            stage, Qt.TextElideMode.ElideRight, max(150, self.width() - 36)
        )
        if dense:
            self.state.setText(stage)
        self.summary.setText(short + "\n" + stage)
        self.summary.setToolTip(objective + "\n" + state + "\nOuvrir les détails de la mission")
        self.summary.setAccessibleName(
            "Mission : " + objective + ". " + state + ". Ouvrir les détails."
        )
        self.details.setVisible(not self.compact)
        self.cancel.setVisible(
            not self.compact
            and status in {"queued", "waiting_dependency", "paused", "running", "cancelling"}
        )
        self.cancel.setText(
            "Annulation demandée…"
            if status == "cancelling"
            else "Annuler"
            if dense
            else "Annuler la mission"
        )
        self.cancel.setAccessibleName("Annuler la mission : " + objective)
        self.cancel.setEnabled(
            status in {"queued", "waiting_dependency", "paused", "running"}
            and c.voice_worker is not None
            and c.voice_state not in {"starting", "stopping", "error"}
            and not c.demo
        )
        self.dismiss.setVisible(not self.compact and not self.expanded)
        self.learn.setVisible(
            not self.compact and status == "completed" and hasattr(c, "experience")
        )
        self.learn.setEnabled(
            c.voice_worker is not None
            and c.voice_state in {"listening", "speaking", "thinking", "muted"}
            and not c.demo
        )
        self.layout().setContentsMargins(
            12 if dense else 16, 10 if dense else 14, 12 if dense else 16, 10 if dense else 14
        )
        self.layout().setSpacing(5 if dense else 9)
        self.cancel.setStyleSheet("padding: 7px 10px;" if dense else "")
        self.details.setStyleSheet("padding: 7px 10px;" if dense else "")
        identity = (task["id"], self.expanded)
        self.show()
        if c.reduced_motion or not self.isVisible():
            self.fade.stop()
            self.opacity.setOpacity(1)
        elif identity != self.identity:
            self.fade.stop()
            self.fade.setStartValue(0.0)
            self.fade.setEndValue(1.0)
            self.fade.start()
        self.identity = identity
        return True

    def hideEvent(self, event):
        self.fade.stop()
        self.opacity.setOpacity(1)
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "fade") and self.bound_task is not None:
            self.render(self.bound_task, self.dense)


class MissionDeck(QFrame):
    """Two visible full cards, one selectable compact card; all share real IDs."""

    def __init__(self, controller, compact=False):
        super().__init__()
        self.controller, self.compact = controller, compact
        self.expanded = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.count = QPushButton()
        self.count.setObjectName("quiet")
        self.count.clicked.connect(
            self.next_mission if compact else controller.mission_details_requested.emit
        )
        layout.addWidget(self.count)
        self.panels = [MissionPanel(controller, compact) for _ in range(1 if compact else 2)]
        for panel in self.panels:
            layout.addWidget(panel)
        self.hide()

    def __getattr__(self, name):
        panels = self.__dict__.get("panels")
        if panels and name in {
            "cancel",
            "current",
            "state",
            "summary",
            "dismiss",
            "steps",
            "opacity",
            "fade",
        }:
            return getattr(panels[0], name)
        raise AttributeError(name)

    def next_mission(self):
        missions = [m for m in self.controller.mission_list() if m["status"] in EXPANDED_STATES]
        if len(missions) > 1:
            current = next(
                (
                    i
                    for i, m in enumerate(missions)
                    if m["id"] == self.controller.selected_mission_id
                ),
                0,
            )
            self.controller.select_mission(missions[(current + 1) % len(missions)]["id"])

    def render(self):
        missions = self.controller.focus_missions()
        active = [m for m in missions if m["status"] in EXPANDED_STATES]
        count = len(active)
        self.count.setVisible(count > 1)
        self.count.setText(
            f"{count} missions actives · Suivante ›"
            if self.compact
            else f"{count} missions actives"
            + (f" · Voir les {count - 2} autres →" if count > 2 else " · Tout voir →")
        )
        self.expanded = bool(active)
        shown = False
        for index, panel in enumerate(self.panels):
            if index < len(missions):
                shown = panel.render(missions[index], dense=count > 1) or shown
            else:
                panel.hide()
        self.setVisible(shown)
        return shown
