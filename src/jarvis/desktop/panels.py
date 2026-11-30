"""Read-only context cards and real action/task progress. No conversation feed."""

from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from jarvis.desktop.mission_panel import timeline
from jarvis.desktop.presentation import (
    MISSION_GUIDANCE,
    STATUS_TEXT,
    TASK_TEXT,
    card_text,
    count_label,
    safe_url,
)


class ChipRow(QWidget):
    """Keeps chips on one line and wraps them when the card is too narrow."""

    spacing = 8

    def __init__(self):
        super().__init__()
        self.chips = []

    def add(self, chip):
        chip.setParent(self)
        self.chips.append(chip)
        self.setFixedHeight(self.arrange(self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # The height follows the width; a fixed height avoids height-for-width guesses.
        self.setFixedHeight(self.arrange(self.width()))

    def arrange(self, width):
        x = y = line = 0
        for chip in self.chips:
            hint = chip.sizeHint()
            if x and x + hint.width() > width:
                x, y, line = 0, y + line + self.spacing, 0
            chip.setGeometry(x, y, min(hint.width(), max(width, 1)), hint.height())
            x += hint.width() + self.spacing
            line = max(line, hint.height())
        return y + line


def text(value, name=None):
    widget = QLabel(value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if name:
        widget.setObjectName(name)
    return widget


def box():
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    return frame, layout


class DetailPanel(QWidget):
    def __init__(self, controller, activity=False):
        super().__init__()
        self.controller, self.activity = controller, activity
        self.signature = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        header.addWidget(text("Suivi des actions" if activity else "Vos cartes", "greeting"))
        header.addStretch()
        self.clear = QPushButton("Effacer l’activité" if activity else "Masquer les cartes")
        self.clear.clicked.connect(
            controller.clear_activity if activity else controller.clear_cards
        )
        header.addWidget(self.clear)
        layout.addLayout(header)
        layout.addWidget(
            text(
                "Actions et tâches de cette session"
                if activity
                else "Résultats d’outils · conservés uniquement dans cette session",
                "subtitle",
            )
        )
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.rows = QVBoxLayout(self.content)
        self.rows.setContentsMargins(0, 8, 4, 0)
        self.rows.setSpacing(12)
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll)
        controller.changed.connect(self.render)
        self.render()

    def copy_card(self, button, content):
        """Put the card on the clipboard and confirm on the button for two seconds."""
        QGuiApplication.clipboard().setText(content)
        button.setText("Copié ✓")
        timer = getattr(button, "restore", None)
        if timer is None:
            timer = button.restore = QTimer(button)  # dies with the button when cards re-render
            timer.setSingleShot(True)
            timer.setInterval(2000)
            timer.timeout.connect(lambda: button.setText("Copier"))
        timer.start()

    def render(self):
        c = self.controller
        can_cancel = bool(c.voice_worker) and c.voice_state not in {"starting", "stopping", "error"}
        signature = repr(
            (
                c.mission_list(),
                c.task,
                c.mission_history if self.activity else None,
                c.activity if self.activity else c.cards,
                can_cancel,
                c.reduced_motion,
            )
        )
        if signature == self.signature:
            return
        self.signature = signature
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                widget = item.widget()
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        active = [
            m
            for m in c.mission_list()
            if m["status"]
            in {
                "queued",
                "waiting_dependency",
                "paused",
                "running",
                "cancelling",
                "needs_confirmation",
                "needs_clarification",
            }
        ]
        completed = [m for m in c.mission_list() if m not in active]
        missions = (
            (active + list(reversed(completed))[:4])
            if self.activity and c.missions
            else ([c.task] if c.task else [])
            + (list(reversed(c.mission_history.values())) if self.activity else [])
        )
        for mission_index, task in enumerate(missions):
            frame, row = box()
            row.addWidget(
                text(
                    "MISSION ACTUELLE"
                    if mission_index == 0
                    else "MISSION PRÉCÉDENTE · CETTE SESSION",
                    "eyebrow",
                )
            )
            if task.get("objective"):
                row.addWidget(text(task["objective"], "greeting"))
            row.addWidget(text(TASK_TEXT.get(task["status"], TASK_TEXT["unknown"]), "wordmark"))
            row.addWidget(
                text(
                    count_label(task["step_count"], "étape traitée", "étapes traitées"), "subtitle"
                )
            )
            rail = QVBoxLayout()
            rail.setSpacing(0)
            for step in timeline(task, motion=not c.reduced_motion, selectable=True):
                rail.addWidget(step)
            row.addLayout(rail)
            if task["step_count"] > len(task["steps"]):
                row.addWidget(
                    text(
                        f"{len(task['steps'])} premières étapes affichées sur {task['step_count']}.",
                        "subtitle",
                    )
                )
            row.addWidget(
                text(MISSION_GUIDANCE.get(task["status"], MISSION_GUIDANCE["unknown"]), "subtitle")
            )
            if task["status"] in {
                "queued",
                "waiting_dependency",
                "paused",
                "running",
                "cancelling",
            }:
                row.addWidget(text("Une action déjà lancée peut finir avant l’arrêt.", "subtitle"))
                cancel = QPushButton(
                    "Annulation demandée…" if task["status"] == "cancelling" else "Annuler la tâche"
                )
                cancel.setObjectName("cancelTask")
                cancel.setEnabled(
                    task["status"] in {"queued", "waiting_dependency", "paused", "running"}
                    and can_cancel
                    and not c.demo
                )
                cancel.clicked.connect(
                    lambda checked=False, identifier=task["id"]: c.cancel_task(identifier)
                )
                row.addWidget(cancel)
            self.rows.addWidget(frame)
        entries = list(c.activity.values() if self.activity else c.cards.values())
        for entry in reversed(entries):
            frame, row = box()
            if self.activity:
                row.addWidget(text(entry["label"], "wordmark"))
                status = text(STATUS_TEXT.get(entry["status"], STATUS_TEXT["unknown"]))
                status.setStyleSheet(
                    "color: #efb0bd;" if entry["status"] == "error" else "color: #a7daef;"
                )
                row.addWidget(status)
                row.addWidget(text(entry["time"], "eyebrow"))
            else:
                head = QHBoxLayout()
                head.addWidget(text(entry["title"], "wordmark"), 1)
                copy = QPushButton("Copier")
                copy.setObjectName("copyCard")
                copy.setToolTip("Copier le texte et les sources de cette carte")
                copy.setAccessibleName("Copier la carte : " + entry["title"])
                content = card_text(entry)
                copy.clicked.connect(
                    lambda checked=False, button=copy, content=content: self.copy_card(
                        button, content
                    )
                )
                head.addWidget(copy, 0, Qt.AlignmentFlag.AlignTop)
                row.addLayout(head)
                row.addWidget(text("Résultat reçu à " + entry["time"], "eyebrow"))
                if entry["body"]:
                    row.addWidget(text(entry["body"]))
                for item in entry["items"]:
                    row.addWidget(text("•  " + item))
                chips = ChipRow()
                for index, source in enumerate(entry["sources"], 1):
                    url = safe_url(source["url"])
                    if not url:
                        continue
                    link = QPushButton(f"{index}. {urlsplit(url).hostname} ↗")
                    link.setObjectName("chip")
                    link.setToolTip(source["title"] + "\n" + url)
                    link.setAccessibleName("Ouvrir la source : " + source["title"])
                    link.clicked.connect(
                        lambda checked=False, target=url: QDesktopServices.openUrl(QUrl(target))
                    )
                    chips.add(link)
                if chips.chips:
                    row.addWidget(text("SOURCES", "eyebrow"))
                    row.addWidget(chips)
            self.rows.addWidget(frame)
        if not entries and not c.task:
            frame, row = box()
            row.addWidget(text("Tout commence par votre voix", "wordmark"))
            row.addWidget(
                text(
                    "Demandez votre agenda, vos rappels ou une recherche web. Les résultats disponibles apparaîtront ici."
                    if not self.activity
                    else "Les outils réellement utilisés et les étapes des tâches apparaîtront ici."
                )
            )
            self.rows.addWidget(frame)
        self.rows.addStretch()
        has_activity = (
            bool(entries or c.task or c.mission_history) if self.activity else bool(entries)
        )
        busy = self.activity and (
            any(e["status"] == "running" for e in entries)
            or any(
                m["status"] in {"queued", "waiting_dependency", "paused", "running", "cancelling"}
                for m in c.mission_list()
            )
        )
        self.clear.setEnabled(has_activity and (not self.activity or not busy))
