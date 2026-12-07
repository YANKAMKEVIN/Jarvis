"""VoicePanel: the orb, status, suggestions and error panel of the voice view."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLineEdit,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from jarvis.desktop.app_voice_render import VoicePanelRender
from jarvis.desktop.app_widgets import PeekCard, button, label
from jarvis.desktop.mission_panel import MissionDeck
from jarvis.desktop.presentation import count_label
from jarvis.desktop.surfaces import ControlDock
from jarvis.desktop.visuals import Orb


class VoicePanel(VoicePanelRender, QWidget):
    def __init__(self, controller, compact=False):
        super().__init__()
        self.controller = controller
        self.compact = compact
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addStretch(1)
        self.orb = Orb(220 if compact else 360)
        controller.audio_levels.connect(self.orb.set_levels)
        self.stage = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.stage.setSpacing(20 if not compact else 8)
        self.orb_slot = QWidget()
        orb_layout = QHBoxLayout(self.orb_slot) if compact else QVBoxLayout(self.orb_slot)
        orb_layout.setContentsMargins(0, 0, 0, 0)
        orb_layout.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignCenter)
        self.appearance_button = button("Apparence…", self.choose_appearance)
        self.appearance_button.setAccessibleName("Choisir une apparence de Jarvis")
        orb_layout.addWidget(self.appearance_button, 0, Qt.AlignmentFlag.AlignCenter)
        self.stage.addWidget(self.orb_slot, 1)
        self.mission = MissionDeck(controller, compact)
        self.stage.addWidget(self.mission, 1)
        layout.addLayout(self.stage)
        self.status = label("Votre assistant vocal", "greeting")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if compact:
            self.status.setStyleSheet("font-size: 21px;")
        # The title takes a hint of the orb's state colour and fades in when it changes.
        self.status_tint = self.status_shown = None
        self.status_opacity = QGraphicsOpacityEffect(self.status)
        self.status.setGraphicsEffect(self.status_opacity)
        self.status_fade = QPropertyAnimation(self.status_opacity, b"opacity", self)
        self.status_fade.setDuration(240)
        self.status_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        layout.addWidget(self.status)
        self.hint = label("Parlez-moi simplement.", "intro")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setMinimumHeight(40)
        self.hint_area = QStackedWidget()
        self.hint_area.addWidget(self.hint)
        self.details_button = button("Voir les détails →", controller.details_requested.emit)
        self.details_button.setObjectName("quiet")
        self.hint_area.addWidget(self.details_button)
        layout.addWidget(self.hint_area)
        self.suggestions = label("", "subtitle")
        self.suggestions.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.suggestions.setAccessibleName("Exemples de demandes à dire")
        self.suggestions.hide()
        layout.addWidget(self.suggestions)
        self.suggestion_tick = 0
        self.permission_snapshot = None
        self.suggestion_timer = QTimer(self)
        self.suggestion_timer.setInterval(7000)
        self.suggestion_timer.timeout.connect(self.next_suggestions)
        self.error_banner = QFrame()
        self.error_banner.setObjectName("errorBanner")
        self.error_banner.setAccessibleName("Problème vocal")
        banner = QHBoxLayout(self.error_banner)
        banner.setContentsMargins(14, 10, 10, 10)
        banner.setSpacing(12)
        icon = label("!", "errorIcon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(22, 22)
        banner.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self.error_text = label("", "errorText")
        banner.addWidget(self.error_text, 1)
        self.error_action = button("Réessayer", self.resolve_error)
        self.error_kind = "retry"
        banner.addWidget(self.error_action, 0, Qt.AlignmentFlag.AlignVCenter)
        self.error_banner.hide()
        layout.addWidget(self.error_banner)
        # A prepared outward action can be confirmed by a click as well as by voice.
        self.pending_card = QFrame()
        self.pending_card.setObjectName("pendingCard")
        self.pending_card.setAccessibleName("Action en attente de votre accord")
        pending = QHBoxLayout(self.pending_card)
        pending.setContentsMargins(14, 10, 10, 10)
        pending.setSpacing(10)
        self.pending_text = label("", "subtitle")
        self.pending_text.setWordWrap(True)
        pending.addWidget(self.pending_text, 1)
        self.pending_confirm = button("Confirmer", lambda: self.resolve_pending(True), True)
        self.pending_cancel = button("Annuler", lambda: self.resolve_pending(False))
        pending.addWidget(self.pending_confirm, 0, Qt.AlignmentFlag.AlignVCenter)
        pending.addWidget(self.pending_cancel, 0, Qt.AlignmentFlag.AlignVCenter)
        self.pending_card.hide()
        layout.addWidget(self.pending_card)
        self.peek = PeekCard()
        self.peek.clicked.connect(controller.details_requested.emit)
        layout.addWidget(self.peek)
        layout.addStretch(2)
        self.controls = ControlDock(controller)
        controls = QHBoxLayout(self.controls)
        controls.setContentsMargins(8, 8, 8, 8)
        controls.setSpacing(8)
        self.voice_button = button("Démarrer Jarvis", self.toggle_voice, True)
        self.voice_button.setAccessibleName("Démarrer ou arrêter l’assistant vocal")
        controls.addWidget(self.voice_button)
        self.mic_button = button("Couper le micro", controller.toggle_microphone)
        self.mic_button.setToolTip("Couper ou réactiver le micro · touche M")
        controls.addWidget(self.mic_button)
        self.interrupt_button = button("Interrompre · Échap", controller.interrupt_voice)
        self.interrupt_button.setAccessibleName("Interrompre la réponse")
        self.interrupt_button.setToolTip(
            "Couper la réponse orale pour reprendre la parole (touche Échap). Les actions système déjà lancées peuvent continuer."
        )
        controls.addWidget(self.interrupt_button)
        layout.addWidget(self.controls)
        # Typing replaces the microphone where one cannot speak. The demo keeps
        # no text input at all: it never reaches a session.
        self.text_input = None
        if not controller.demo:
            self.text_input = QLineEdit()
            self.text_input.setObjectName("typedMessage")
            self.text_input.setPlaceholderText("Écrire à Jarvis… (Entrée pour envoyer)")
            self.text_input.setAccessibleName("Écrire un message à Jarvis")
            self.text_input.setMaxLength(2000)
            self.text_input.returnPressed.connect(self.send_typed)
            layout.addWidget(self.text_input)
        self.voice_notice = label("", "subtitle")
        self.voice_notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.voice_notice)
        self.footnote = label("", "eyebrow")
        self.footnote.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.footnote)
        controller.changed.connect(self.render)
        self.render()

    def toggle_voice(self):
        self.controller.stop_voice() if self.controller.voice_worker else self.controller.start_voice()

    def fit_orb(self, wanted):
        """Largest orb up to `wanted` that leaves room for what is shown under it."""
        spacing = self.layout().spacing()
        used = self.appearance_button.sizeHint().height() + 12 + 2 * spacing
        for widget in (
            self.status,
            self.hint_area,
            self.suggestions,
            self.error_banner,
            self.pending_card,
            self.peek,
            self.controls,
            *([self.text_input] if self.text_input is not None else []),
            self.voice_notice,
            self.footnote,
        ):
            if not widget.isHidden():
                height = widget.heightForWidth(self.width()) if widget.hasHeightForWidth() else -1
                used += (height if height > 0 else widget.sizeHint().height()) + spacing
        if self.mission.isVisibleTo(self):
            used += self.mission.sizeHint().height() + self.stage.spacing()
        return max(160, min(wanted, self.height() - used))

    def next_suggestions(self):
        self.suggestion_tick += 1
        self.render_suggestions()

    def permissions(self):
        """macOS permission statuses, read once; never queried in the demo or offscreen."""
        if self.permission_snapshot is None:
            self.permission_snapshot = {}
            if not self.controller.demo and QApplication.platformName() != "offscreen":
                from jarvis.desktop.onboarding import default_snapshot

                self.permission_snapshot = default_snapshot()
        return self.permission_snapshot

    def render_suggestions(self, shown=None):
        from jarvis.desktop.presentation import suggestions

        if shown is not None:
            self.suggestions.setVisible(shown)
        shown = not self.suggestions.isHidden()
        if shown:
            self.suggestions.setText(
                "Essayez :  "
                + "   ·   ".join(
                    "« " + phrase + " »"
                    for phrase in suggestions(self.permissions(), self.suggestion_tick)
                )
            )
        rotating = shown and self.isVisible() and not self.controller.reduced_motion
        if rotating != self.suggestion_timer.isActive():
            self.suggestion_timer.start() if rotating else self.suggestion_timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self.render_suggestions()

    def hideEvent(self, event):
        self.suggestion_timer.stop()
        super().hideEvent(event)

    def resolve_error(self):
        """Banner button: go where the error can be fixed, or start the voice again."""
        shell = getattr(self.window(), "shell", None)
        if self.error_kind == "api_key" and shell is not None:
            shell.experience.setup()
        elif self.error_kind == "settings" and shell is not None:
            shell.show_settings()
        elif self.controller.voice_worker is None:
            self.controller.start_voice()

    def send_typed(self):
        text = self.text_input.text().strip() if self.text_input is not None else ""
        if text and self.controller.send_text(text):
            self.text_input.clear()

    def resolve_pending(self, confirm):
        rows = self.controller.pending_actions
        if rows:
            self.controller.resolve_pending(rows[0]["token"], confirm)

    def render_pending(self):
        rows = self.controller.pending_actions if self.controller.voice_worker is not None else []
        self.pending_card.setVisible(bool(rows))
        if rows:
            more = (
                f" · {count_label(len(rows) - 1, 'autre action', 'autres actions')} ensuite"
                if len(rows) > 1
                else ""
            )
            self.pending_text.setText(
                f"J’attends votre accord : {rows[0]['label']}{more}. Dites oui ou cliquez."
            )
            self.pending_confirm.setAccessibleName("Confirmer : " + rows[0]["label"])
            self.pending_cancel.setAccessibleName("Annuler : " + rows[0]["label"])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "footnote"):
            self.render()

    def choose_appearance(self):
        self.controller.appearance_requested.emit()
