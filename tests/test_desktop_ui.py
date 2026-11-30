"""Voice-only UI checks (voice controls, companion, orb, devices); simulated worker, no model/network/macOS actions."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest

pytest.importorskip("PySide6")
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QTextEdit

from desktop_ui_helpers import (
    make_shell,
    wait_until,
)
from jarvis.desktop.app import STYLE, Controller, DesktopShell


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    instance.setStyleSheet(STYLE)
    return instance


def test_demo_has_no_text_input_and_cannot_activate_voice(app, monkeypatch):
    controller, shell = make_shell(app, monkeypatch, demo=True)
    try:
        shell.show_full()
        for window in (shell.full, shell.compact):
            assert not window.findChildren(QLineEdit)
            assert not window.findChildren(QTextEdit)
        assert not shell.full.assistant.voice_button.isEnabled()
        assert not shell.compact.make_menu().actions_by_id["session"].isEnabled()
        controller.start_voice()
        assert controller.voice_worker is None and not controller.voice_mic_open
        controller.voice_event({"type": "transcript", "role": "user", "text": "PRIVATE_PHRASE"})
        controller.voice_event({"type": "transcript", "role": "assistant", "text": "PRIVATE_REPLY"})
        assert controller.voice_turns == 1
        assert not hasattr(controller, "session")
        assert "PRIVATE" not in str(vars(controller))
        for window in (shell.full, shell.compact):
            assert all("PRIVATE" not in widget.text() for widget in window.findChildren(QLabel))
        controller.reduced_motion = True
        controller.changed.emit()
        assert not shell.full.assistant.orb.timer.isActive()
        shell.switch_view()
        assert shell.compact.isVisible() and not shell.full.isVisible()
        assert not shell.compact.assistant.orb.timer.isActive()
    finally:
        shell.full.hide()
        shell.compact.hide()


def test_voice_controls_share_one_worker_and_cleanup_before_quit(app, monkeypatch):
    from threading import Event

    from PySide6.QtCore import QThread, Signal

    from jarvis.desktop import live_worker

    class SimulatedVoiceWorker(QThread):
        event = Signal(object)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.stop_flag = Event()
            self.muted = False
            self.interrupts = 0

        def run(self):
            self.event.emit({"type": "state", "state": "listening", "mic_open": True})
            self.event.emit({"type": "transcript", "role": "user"})
            self.stop_flag.wait(3)
            self.event.emit({"type": "state", "state": "off", "mic_open": False})

        def stop(self):
            self.stop_flag.set()

        def set_muted(self, muted):
            self.muted = muted
            self.event.emit(
                {"type": "state", "state": "muted" if muted else "listening", "mic_open": not muted}
            )

        def interrupt(self):
            self.interrupts += 1

    monkeypatch.setattr("jarvis.desktop.live_runtime.preload_live_plugins", lambda: None)
    monkeypatch.setattr(live_worker, "LiveWorker", SimulatedVoiceWorker)
    controller, shell = make_shell(app, monkeypatch)
    ready = []
    controller.exit_ready.connect(lambda: ready.append(True))
    try:
        shell.show_full()
        assert controller.voice_worker is None
        shell.full.assistant.voice_button.click()
        wait_until(app, lambda: controller.voice_mic_open and controller.voice_turns == 1)
        worker = controller.voice_worker
        controller.start_voice()
        assert controller.voice_worker is worker
        shell.show_compact()
        menu = shell.compact.make_menu()
        assert menu.actions_by_id["microphone"].isVisible()
        controller.voice_event(
            {"type": "state", "state": "speaking", "mic_open": True, "input_suppressed": True}
        )
        assert "pause" in shell.compact.orb.toolTip() or "suspendue" in shell.compact.orb.toolTip()
        assert "pause" in shell.full.assistant.voice_notice.text()
        controller.voice_event(
            {"type": "state", "state": "listening", "mic_open": True, "input_suppressed": True}
        )
        assert "suspendue" in shell.compact.orb.toolTip()
        menu.actions_by_id["microphone"].trigger()
        wait_until(app, lambda: not controller.voice_mic_open)
        assert worker.muted
        menu.actions_by_id["microphone"].trigger()
        wait_until(app, lambda: controller.voice_mic_open)
        assert not worker.muted
        menu.actions_by_id["interrupt"].trigger()
        assert worker.interrupts == 1
        shell.quit()
        assert controller.quit_after_voice
        wait_until(app, lambda: controller.voice_worker is None)
        assert ready and not controller.voice_mic_open
    finally:
        if controller.voice_worker:
            controller.stop_voice()
            wait_until(app, lambda: controller.voice_worker is None)
        shell.full.hide()
        shell.compact.hide()


def test_audio_changes_orb_without_rebuilding_controls_and_motion_can_stop(app, monkeypatch):
    controller, shell = make_shell(app, monkeypatch, demo=True)
    try:
        shell.show_full()
        controller.voice_event({"type": "audio_level", "input": 0.25, "output": 0.0})
        assert shell.full.assistant.orb.target > 0
        assert shell.full.assistant.orb.target == shell.compact.assistant.orb.target
        shell.full.assistant.orb.tick()
        assert shell.full.assistant.orb.energy > 0
        controller.reduced_motion = True
        controller.changed.emit()
        assert not shell.full.assistant.orb.timer.isActive()
        assert shell.full.assistant.orb.energy == 0
        assert shell.full.assistant.controls.fade.state().name == "Stopped"
        controller.voice_event({"type": "audio_level", "input": 0.0, "output": 0.0})
        assert shell.full.assistant.orb.target == 0
        controller.voice_event(
            {"type": "tool_receipt", "label": "Rappel", "status": "confirmation"}
        )
        assert "Accord vocal attendu" in shell.compact.orb.toolTip()
        assert shell.full.assistant.hint.text() in shell.compact.orb.toolTip()
        controller.clear_tool_notice()
        assert "Accord vocal" not in shell.full.assistant.hint.text()
    finally:
        shell.finish_transfer()
        shell.full.hide()
        shell.compact.hide()


def test_transfer_cleans_up_on_rapid_switch_and_reduced_motion(app, monkeypatch):
    controller, shell = make_shell(app, monkeypatch, demo=True)
    try:
        shell.show_full()
        shell.show_compact()
        assert shell.transfer is not None
        shell.show_full()  # Cancel in-flight animation, don't leave an invisible orb.
        assert shell.transfer is not None
        controller.reduced_motion = True
        controller.changed.emit()
        assert shell.transfer is None
        assert shell.full.assistant.orb.graphicsEffect() is None
        assert shell.compact.assistant.orb.graphicsEffect() is None
        shell.show_compact()
        assert shell.transfer is None
        assert shell.compact.isVisible()
        image = shell.compact.grab().toImage()
        assert image.pixelColor(0, 0).alpha() == 0
        shell.show_full()
        shell.full.navigate(2)
        controller.reduced_motion = False
        controller.changed.emit()
        shell.show_compact()
        assert shell.transfer is None  # No ghost orb from the Settings page.
        shell.show_full()
        assert shell.full.pages.currentIndex() == 0
        wait_until(app, lambda: shell.transfer is None)
        assert shell.full.assistant.orb.graphicsEffect() is None
    finally:
        shell.finish_transfer()
        shell.full.hide()
        shell.compact.hide()


def test_companion_remembers_position_and_recovers_from_missing_monitor(app, monkeypatch, tmp_path):
    from PySide6.QtCore import QPoint, QSettings
    from PySide6.QtGui import QGuiApplication

    monkeypatch.setattr("jarvis.desktop.app.QSystemTrayIcon.isSystemTrayAvailable", lambda: False)
    settings = QSettings(str(tmp_path / "desktop.ini"), QSettings.Format.IniFormat)
    settings.setValue("companion/position", QPoint(99999, 99999))
    controller = Controller()
    controller.reduced_motion = True
    shell = DesktopShell(app, controller, settings=settings)
    try:
        shell.show_compact()
        area = QGuiApplication.primaryScreen().availableGeometry()
        assert area.contains(shell.compact.geometry())
        position = area.topLeft() + QPoint(25, 25)
        shell.compact.move(position)
        shell.show_full()
        assert settings.value("companion/position") == position
        shell.position_restored = False
        shell.show_compact()
        assert shell.compact.pos() == position
    finally:
        shell.finish_transfer()
        shell.full.hide()
        shell.compact.hide()


def test_three_modes_share_session_and_orb_click_never_opens_micro(app, monkeypatch):
    from PySide6.QtCore import QPoint, Qt

    controller, shell = make_shell(app, monkeypatch, demo=True)
    try:
        controller.reduced_motion = True
        shell.show_orb()
        assert (
            shell.orb_window.isVisible()
            and not shell.full.isVisible()
            and not shell.compact.isVisible()
        )
        first = shell.orb_window.grab().toImage()
        second = shell.orb_window.grab().toImage()
        assert first == second  # Transparent repaint must not accumulate glow.
        assert not controller.voice_mic_open and controller.voice_worker is None
        QTest.mouseClick(shell.orb_window.orb, Qt.MouseButton.LeftButton, pos=QPoint(90, 90))
        assert shell.compact.isVisible() and not shell.orb_window.isVisible()
        assert controller.voice_worker is None
        controller.voice_event({"type": "audio_level", "input": 0.16, "output": 0.0})
        assert shell.orb_window.orb.target == shell.compact.assistant.orb.target
        shell.show_orb()
        shell.show_full()
        assert shell.full.isVisible() and not shell.orb_window.isVisible()
        assert not shell.orb_window.orb.timer.isActive()
    finally:
        shell.finish_transfer()
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_dragging_orb_moves_it_without_opening_companion(app, monkeypatch):
    from PySide6.QtCore import QPoint, Qt

    controller, shell = make_shell(app, monkeypatch, demo=True)
    try:
        controller.reduced_motion = True
        shell.show_orb()
        origin = shell.orb_window.pos()
        orb = shell.orb_window.orb
        QTest.mousePress(orb, Qt.MouseButton.LeftButton, pos=QPoint(80, 80))
        QTest.mouseMove(orb, QPoint(115, 100))
        QTest.mouseRelease(orb, Qt.MouseButton.LeftButton, pos=QPoint(115, 100))
        assert shell.orb_window.pos() != origin
        assert shell.orb_window.isVisible() and not shell.compact.isVisible()
        assert controller.voice_worker is None
    finally:
        shell.finish_transfer()
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_reconnect_preserves_review_history_and_mute_but_never_starts_twice(app, monkeypatch):
    from threading import Event

    from PySide6.QtCore import QThread, Signal

    from jarvis.desktop import live_worker

    created = []

    class Worker(QThread):
        event = Signal(object)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.closed = Event()
            self.muted = False
            self.devices = None
            created.append(self)

        def set_muted(self, value):
            self.muted = value

        def set_devices(self, a, b):
            self.devices = (a, b)

        def run(self):
            self.event.emit(
                {
                    "type": "state",
                    "state": "muted" if self.muted else "listening",
                    "mic_open": not self.muted,
                }
            )
            self.closed.wait(3)
            self.event.emit(
                {
                    "type": "state",
                    "state": "error",
                    "mic_open": False,
                    "retryable": True,
                    "message": "Connexion coupée",
                }
            )

        def stop(self):
            self.closed.set()

    monkeypatch.setattr("jarvis.desktop.live_runtime.preload_live_plugins", lambda: None)
    monkeypatch.setattr(live_worker, "LiveWorker", Worker)
    controller, shell = make_shell(app, monkeypatch)
    try:
        controller.reduced_motion = True
        shell.show_full()
        controller.start_voice()
        wait_until(app, lambda: controller.voice_mic_open)
        controller.toggle_microphone()
        assert controller.microphone_muted
        controller.voice_event(
            {
                "type": "activity",
                "id": "old-action",
                "label": "Application",
                "status": "verified",
                "card": None,
            }
        )
        created[0].closed.set()
        wait_until(app, lambda: controller.voice_worker is None)
        assert (
            controller.can_reconnect and shell.full.assistant.voice_button.text() == "Reconnecter"
        )
        shell.full.assistant.voice_button.click()
        controller.start_voice()
        wait_until(app, lambda: controller.voice_state == "muted")
        assert len(created) == 2 and created[1].muted
        assert "old-action" in controller.activity
        assert not controller.voice_mic_open
    finally:
        controller.stop_voice()
        wait_until(app, lambda: controller.voice_worker is None)
        shell.finish_transfer()
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_audio_job_is_exclusive_and_quit_waits_for_cleanup(app, monkeypatch):
    from threading import Event

    from PySide6.QtCore import QEvent, QThread, Signal

    from jarvis.desktop import audio_settings

    class Job(QThread):
        event = Signal(object)

        def __init__(self, kind, a, b, parent=None):
            super().__init__(parent)
            self.closed = Event()

        def run(self):
            self.closed.wait(3)

        def stop(self):
            self.closed.set()

    monkeypatch.setattr(audio_settings, "AudioJob", Job)
    controller, shell = make_shell(app, monkeypatch)
    ready = []
    controller.exit_ready.connect(lambda: ready.append(True))
    try:
        controller.start_audio_job("microphone")
        job = controller.audio_worker
        assert job is not None
        controller.handle_audio_event(
            {"type": "audio_test", "state": "microphone", "message": "Test local"}
        )
        assert controller.local_mic_open
        shell.show_orb()
        assert "Test micro local" in shell.orb_window.status.text()
        controller.start_audio_job("speaker")
        controller.start_voice()
        assert controller.audio_worker is job and controller.voice_worker is None
        assert shell.quit_guard.eventFilter(app, QEvent(QEvent.Type.Quit))
        wait_until(app, lambda: controller.audio_worker is None)
        assert ready and job.closed.is_set()
        assert not controller.local_mic_open
    finally:
        if controller.audio_worker:
            controller.stop_audio_job()
            wait_until(app, lambda: controller.audio_worker is None)
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_device_preferences_are_saved_and_invalid_preferences_block_capture(
    app, monkeypatch, tmp_path
):
    import json

    from PySide6.QtCore import QSettings

    settings = QSettings(str(tmp_path / "devices.ini"), QSettings.Format.IniFormat)
    settings.setValue("audio/input_device", "broken-json")
    monkeypatch.setattr("jarvis.desktop.app.QSystemTrayIcon.isSystemTrayAvailable", lambda: False)
    controller = Controller()
    shell = DesktopShell(app, controller, settings=settings)
    try:
        assert controller.device_config_invalid
        controller.start_voice()
        assert controller.voice_worker is None and not controller.voice_mic_open
        shell.full.audio_settings.reset_selection()
        assert not controller.device_config_invalid
        choice = {"name": "USB mic", "hostapi": "Core Audio"}
        controller.set_devices(choice, None)
        assert json.loads(settings.value("audio/input_device")) == choice
        assert controller.input_choice == choice
        controller.voice_worker = object()
        controller.set_devices(None, None)
        assert controller.input_choice == choice  # A live session cannot be rerouted.
    finally:
        controller.voice_worker = None
        shell.finish_transfer()
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_controller_outliving_its_window_never_touches_deleted_widgets(app, monkeypatch):
    # Regression: settings rows were refreshed by lambdas connected to
    # controller.changed, which kept firing after the window was destroyed
    # (RuntimeError "Internal C++ object already deleted" from a stale shell).
    import sys

    import shiboken6

    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: errors.append(args))
    c, shell = make_shell(app, monkeypatch)
    try:
        c.changed.emit()
        assert shell.full.hotkey_status.text() == c.hotkey_message
        shiboken6.delete(shell.full)
        c.changed.emit()
        app.processEvents()
        assert not errors
    finally:
        shell.compact.hide()
