"""Companion window menu: building, refreshing and opening the context menu."""

from __future__ import annotations

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMenu

from jarvis.desktop.tray import presence


class CompanionMenuMixin:
    """Methods of CompanionWindow; relies on the attributes it sets up."""

    def hold_label(self):
        from jarvis.desktop.hotkey import DEFAULT_HOLD_COMBO, SPACE_COMBOS

        key = getattr(getattr(self.shell, "hold_hotkey", None), "combo_key", DEFAULT_HOLD_COMBO)
        return SPACE_COMBOS.get(key, SPACE_COMBOS[DEFAULT_HOLD_COMBO])[1]

    def make_menu(self):
        menu = QMenu(self)
        menu.actions_by_id = {}

        def action(key, text, callback=None):
            item = menu.addAction(text)
            item.setObjectName(key)
            if callback:
                item.triggered.connect(callback)
            menu.actions_by_id[key] = item
            return item

        action("status", "").setEnabled(False)
        action("notice", "").setEnabled(False)
        menu.addSeparator()
        action(
            "session",
            "",
            lambda: (
                self.controller.stop_voice()
                if self.controller.voice_worker
                else self.controller.start_voice()
            ),
        )
        action("cancel_recovery", "Annuler la reconnexion", self.controller.stop_voice)
        action("microphone", "", self.controller.toggle_microphone)
        action("interrupt", "Interrompre la réponse", self.controller.interrupt_voice)
        action("stop_test", "Arrêter le test audio local", self.controller.stop_audio_job)
        menu.addSeparator()
        action("open_full", "Ouvrir Jarvis", self.shell.show_full)
        action("missions", "Voir les missions", self.shell.show_mission_details)
        action("details", "Cartes et activité", self.shell.show_details)
        action("experience", "Jarvis au quotidien…", lambda: self.shell.experience.open())
        action("palette", "Commandes · ⌘K", lambda: self.shell.experience.palette())
        action("appearance", "Choisir une apparence…", self.shell.show_appearances)
        action("voices", "Voix des avatars…", self.shell.show_voices)
        action("routines", "Routines vocales…", self.shell.show_routines)
        action(
            "dance",
            "Faire danser",
            lambda: (
                self.controller.dance.stop()
                if self.controller.dance.active
                else self.controller.dance.start()
            ),
        )
        music = action("dance_music", "Musique pendant la danse")
        music.setCheckable(True)
        music.setChecked(self.controller.dance_music)
        music.triggered.connect(self.shell.set_dance_music)
        listen = action("backchannel", "Montrer que j’écoute (hochements)")
        listen.setCheckable(True)
        listen.setChecked(self.controller.backchannel)
        listen.triggered.connect(self.shell.set_backchannel)
        action("settings", "Réglages", self.shell.show_settings)
        recovery = action("recovery", "Reconnecter automatiquement après coupure")
        recovery.setCheckable(True)
        recovery.setChecked(self.shell.recovery.enabled)
        recovery.triggered.connect(self.shell.set_auto_reconnect)
        hold = action("ptt", "Maintenir pour parler · " + self.hold_label())
        hold.setCheckable(True)
        hold.setChecked(self.controller.ptt_enabled)
        hold.triggered.connect(self.shell.set_push_to_talk)
        wake = action("wake", "Réveil par « Jarvis »")
        wake.setCheckable(True)
        wake.setChecked(self.controller.wake_enabled)
        wake.triggered.connect(self.shell.set_wake_word)
        presentation = menu.addMenu("Personnaliser le compagnon")
        from PySide6.QtGui import QActionGroup

        def options(title, key, values):
            submenu = presentation.addMenu(title)
            group = QActionGroup(submenu)
            for label, value in values:
                entry = submenu.addAction(label)
                entry.setCheckable(True)
                group.addAction(entry)
                entry.setChecked(getattr(self.preferences, key) == value)
                entry.triggered.connect(
                    lambda checked=False, k=key, v=value: self.set_preference(k, v)
                )

        options("Taille", "size", [("Petit", 240), ("Normal", 320), ("Grand", 400)])
        options("Opacité", "opacity", [("100 %", 1.0), ("85 %", 0.85), ("65 %", 0.65)])
        options(
            "Position",
            "anchor",
            [
                ("Libre", "free"),
                ("En bas à droite", "bottom_right"),
                ("En bas à gauche", "bottom_left"),
                ("En haut à droite", "top_right"),
                ("En haut à gauche", "top_left"),
            ],
        )
        for key, label in [
            ("quiet", "Réduire après 3 minutes au repos"),
            ("bubbles", "Bulles de notification"),
        ]:
            entry = presentation.addAction(label)
            entry.setCheckable(True)
            entry.setChecked(getattr(self.preferences, key))
            entry.triggered.connect(lambda checked, k=key: self.set_preference(k, checked))
        menu.addSeparator()
        action("hide", "Masquer le compagnon", self.hide)
        action("quit", "Quitter Jarvis", self.shell.quit)
        self.update_menu(menu)
        return menu

    def update_menu(self, menu):
        c, actions = self.controller, menu.actions_by_id
        from jarvis.desktop.avatar_dance import DANCERS

        actions["dance"].setText("Arrêter la danse" if c.dance.active else "Faire danser")
        actions["dance"].setEnabled(
            c.dance.active or (not c.reduced_motion and c.appearance in DANCERS)
        )
        active = c.voice_worker is not None
        status, _, _ = presence(c)
        actions["status"].setText(status)
        notice = c.recovery_message or c.voice_error or c.tool_notice
        actions["notice"].setText(notice)
        actions["notice"].setVisible(bool(notice))
        actions["session"].setText(
            "Fermeture…"
            if active and c.voice_state == "error"
            else "Arrêter le vocal"
            if active
            else "Reconnecter"
            if c.can_reconnect
            else "Démarrer Jarvis"
        )
        actions["session"].setEnabled(
            not c.demo
            and c.audio_worker is None
            and c.voice_state != "stopping"
            and (c.voice_state != "starting" or active)
            and not (active and c.voice_state == "error")
        )
        if active and c.voice_state == "starting":
            actions["session"].setText("Annuler la connexion")
        actions["cancel_recovery"].setVisible(
            self.shell.recovery.timer.isActive() or c.reconnecting
        )
        actions["recovery"].setChecked(self.shell.recovery.enabled)
        actions["ptt"].setChecked(c.ptt_enabled)
        actions["wake"].setChecked(c.wake_enabled)
        actions["dance_music"].setChecked(c.dance_music)
        actions["backchannel"].setChecked(c.backchannel)
        actions["backchannel"].setEnabled(not c.reduced_motion)
        actions["microphone"].setText(
            "Couper le micro" if c.voice_mic_open else "Réactiver le micro"
        )
        for key in ("microphone", "interrupt"):
            actions[key].setVisible(active and not (key == "microphone" and c.ptt_enabled))
            actions[key].setEnabled(
                active and c.voice_state not in {"starting", "stopping", "error"} and not c.demo
            )
        actions["stop_test"].setText(
            "Arrêter l’aperçu vocal"
            if c.audio_job_kind == "voice_preview"
            else "Arrêter le test audio local"
        )
        actions["stop_test"].setVisible(c.audio_worker is not None)
        count = len(c.focus_missions())
        actions["missions"].setText(
            f"Voir les missions ({count})" if count else "Voir les missions"
        )

    def open_menu(self, position=None):
        if self.menu is not None:
            self.menu.close()
            self.menu.deleteLater()
        self.menu = self.make_menu()
        self.menu_open = True
        self.refresh_controls()
        self.menu.aboutToHide.connect(self.menu_closed)
        self.menu.popup(
            position or self.menu_button.mapToGlobal(QPoint(0, self.menu_button.height()))
        )

    def menu_closed(self):
        self.menu_open = False
        self.hovered = self.underMouse()
        self.check_focus()
        self.refresh_controls()

    def contextMenuEvent(self, event):
        self.open_menu(event.globalPos())
