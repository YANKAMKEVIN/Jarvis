"""Routine triggers (time and application launch) and the style/theme helpers of Experience."""

from __future__ import annotations

import json
import re
import time
from collections import deque
from datetime import datetime

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QPushButton

from jarvis.desktop.experience_core import DETAILS, TONES
from jarvis.desktop.experience_storage import due_triggers, load_triggers


class ExperienceTriggers:
    """Methods of Experience; relies on the attributes it sets up."""

    def configure(self, event):
        receipt = event.get("receipt")
        if receipt is None or receipt.cancelled():
            return
        try:
            from jarvis.desktop.appearances import BY_ID
            from jarvis.desktop.voices import VOICE_IDS

            def normalize(value):
                return re.sub(r"[\W_]+", "", value.casefold())

            aliases = {normalize(value): a.id for a in BY_ID.values() for value in (a.name, a.id)}
            appearance = event.get("appearance", "")
            voice = event.get("voice", "")
            tone = event.get("tone", "")
            detail = event.get("detail", "")
            quiet = event.get("quiet")
            choose_appearance = appearance == "choose"
            choose_voice = voice == "choose"
            if choose_appearance:
                appearance = ""
            if choose_voice:
                voice = ""
            if appearance:
                appearance = aliases.get(normalize(appearance), appearance)
            if voice:
                voice = {v.casefold(): v for v in VOICE_IDS}.get(voice.casefold(), voice)
            if appearance and appearance not in BY_ID:
                raise ValueError("Apparence inconnue.")
            if voice and voice not in VOICE_IDS:
                raise ValueError("Voix inconnue.")
            if tone and tone not in TONES:
                raise ValueError("Ton inconnu.")
            if detail and detail not in DETAILS:
                raise ValueError("Longueur de réponse inconnue.")
            if quiet is not None and not isinstance(quiet, bool):
                raise ValueError("Mode discret invalide.")
            if receipt.cancelled():
                return
            if appearance:
                self.shell.set_appearance(appearance)
            if voice:
                self.shell.set_avatar_voice(self.c.appearance, voice)
            if tone:
                self.set_option("tone", tone)
            if detail:
                self.set_option("detail", detail)
            if quiet is not None:
                self.set_option("quiet", quiet)
            if choose_appearance:
                self.shell.show_appearances()
            if choose_voice:
                self.shell.show_voices()
            if not receipt.done():
                receipt.set_result(
                    {
                        "ok": True,
                        "message": (
                            "Sélecteur ouvert ; choisissez une option."
                            if choose_appearance or choose_voice
                            else "Réglages appliqués. La voix change à la prochaine connexion."
                        ),
                        "voice": self.c.selected_voice,
                        "quiet": self.options.quiet,
                    }
                )
        except (ValueError, TypeError, AttributeError) as error:
            if not receipt.done():
                receipt.set_result({"ok": False, "message": str(error)})

    def reload_triggers(self):
        self.rows = load_triggers(self.shell.settings)
        enabled = {row["id"] for row in self.rows if row.get("enabled")}
        self.pending = deque((item for item in self.pending if item[1]["id"] in enabled), maxlen=10)
        if any(row.get("enabled") for row in self.rows) and not self.c.demo:
            self.timer.start()
        else:
            self.timer.stop()

    def applications(self):
        try:
            from AppKit import NSWorkspace

            result = set()
            for app in NSWorkspace.sharedWorkspace().runningApplications():
                for value in (app.localizedName(), app.bundleIdentifier()):
                    if value:
                        result.add(str(value).casefold().removesuffix(".app"))
            return result
        except ImportError:
            return set()

    def application_launched(self, names):
        if self.closed:
            return
        self.queue_triggers(datetime.now().astimezone(), set(names))
        if self.previous_apps is not None:
            self.previous_apps.update(names)
        self.pump()

    def queue_triggers(self, now, launched):
        for row in due_triggers(self.rows, now, launched):
            if row["kind"] == "application":
                if time.monotonic() - self.application_fired.get(row["id"], -1000) < 30:
                    continue
                self.application_fired[row["id"]] = time.monotonic()
            if len(self.pending) >= 10:
                self.c.notice.emit(
                    {
                        "key": "trigger-full:" + row["id"],
                        "text": "Routine non lancée : la file d’attente est pleine.",
                        "destination": "experience",
                    }
                )
                continue
            self.pending.append((time.monotonic(), row))
            self.c.notice.emit(
                {
                    "key": "trigger:" + row["id"] + ":" + now.strftime("%Y%m%d%H%M"),
                    "text": "Routine prête : " + row["routine"],
                    "destination": "experience",
                }
            )
        self.shell.settings.setValue("experience/triggers", json.dumps(self.rows))

    def check_triggers(self, now=None, applications=None):
        now = now or datetime.now().astimezone()
        apps = self.applications() if applications is None else applications
        launched = set() if self.previous_apps is None else apps - self.previous_apps
        self.previous_apps = set(apps)
        self.queue_triggers(now, launched)
        self.pump()

    def pump(self):
        if self.pumping:
            return
        self.pumping = True
        try:
            while self.pending and time.monotonic() - self.pending[0][0] > 600:
                _, expired = self.pending.popleft()
                self.c.notice.emit(
                    {
                        "key": "trigger-expired:" + expired["id"],
                        "text": "Routine non lancée : le délai d’attente de dix minutes a expiré.",
                        "destination": "experience",
                    }
                )
            if (
                self.pending
                and self.ready()
                and self.c.voice_state == "listening"
                and not self.c.input_suppressed
                and not self.c.ptt_held
            ):
                _, row = self.pending.popleft()
                self.submit("run_macro", {"name": row["routine"]})
        finally:
            self.pumping = False

    def transform_style(self, style):
        if self.options.theme == "night":
            result = style
        else:

            def color(match):
                c = QColor(match.group())
                light = c.lightnessF()
                if self.options.theme == "contrast":
                    return "#ffffff" if light > 0.45 else "#777777" if light > 0.25 else "#000000"
                return (
                    "#f2e3d4"
                    if light > 0.65
                    else "#e0b68d"
                    if light > 0.45
                    else "#785c53"
                    if light > 0.25
                    else "#211b20"
                    if light > 0.09
                    else "#130f12"
                )

            result = re.sub(r"#[0-9a-fA-F]{6}\b", color, style)
        delta = self.options.font_size - 13
        if delta:
            result = re.sub(
                r"font-size:\s*(\d+)px",
                lambda m: "font-size: " + str(int(m.group(1)) + delta) + "px",
                result,
            )
        return result

    def apply_theme(self):
        style = self.transform_style(self.base_style)
        if self.app.styleSheet() != style:
            self.app.setStyleSheet(style)
        roots = (self.shell.full, self.shell.compact, self.shell.orb_window, *self.dialogs.values())
        from PySide6.QtWidgets import QWidget

        widgets = []
        for root in roots:
            try:
                widgets.extend([root, *root.findChildren(QWidget)])
            except RuntimeError:
                continue
        for widget in widgets:
            if widget is self.shell.compact or widget is self.shell.orb_window:
                continue
            if not hasattr(widget, "_jarvis_base_style"):
                widget._jarvis_base_style = widget.styleSheet()
            if widget._jarvis_base_style:
                style = self.transform_style(widget._jarvis_base_style)
                if widget.styleSheet() != style:
                    widget.setStyleSheet(style)

    def style_dialog(self, dialog):
        if not hasattr(dialog, "_jarvis_base_style"):
            dialog._jarvis_base_style = dialog.styleSheet() or "QDialog {background:#0d1c2b;}"
        style = self.transform_style(dialog._jarvis_base_style)
        if dialog.styleSheet() != style:
            dialog.setStyleSheet(style)
        for button in dialog.findChildren(QPushButton):
            if not button.accessibleName():
                button.setAccessibleName(button.text().replace("&", ""))
