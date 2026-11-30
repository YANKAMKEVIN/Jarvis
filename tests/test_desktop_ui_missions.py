"""Voice-only UI checks (missions, cards, screen indicator); simulated worker, no model/network/macOS actions."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from desktop_ui_helpers import (
    make_shell,
    wait_until,
)
from jarvis.desktop.app import STYLE


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    instance.setStyleSheet(STYLE)
    return instance


def test_multiple_mission_cards_cancel_by_id_and_companion_opens_all_missions(app, monkeypatch):
    import sys
    from unittest.mock import Mock

    from jarvis.desktop.presentation import project_task

    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: errors.append(args))
    c, shell = make_shell(app, monkeypatch)
    c.reduced_motion = True
    c.voice_worker = Mock()
    c.voice_state = "listening"
    try:
        shell.show_full()
        missions = [
            project_task(
                {
                    "id": str(i),
                    "objective": "Objectif " + str(i),
                    "status": "running" if i < 2 else "queued",
                    "current_tool": "web_answer" if i < 2 else None,
                    "steps": [],
                }
            )
            for i in range(3)
        ]
        c.voice_event({"type": "missions", "missions": missions})
        app.processEvents()
        deck = shell.full.assistant.mission
        assert len([p for p in deck.panels if p.isVisible()]) == 2
        assert "3 missions actives" in deck.count.text() and "1 autres" in deck.count.text()
        c.cancel_task()
        c.voice_worker.cancel_task.assert_not_called()
        deck.panels[1].cancel.click()
        c.voice_worker.cancel_task.assert_called_once_with("1")
        shell.show_compact()
        assert len(c.missions) == 3
        assert shell.compact.orb.width() == 320
        menu = shell.compact.make_menu()
        assert "(3)" in menu.actions_by_id["missions"].text()
        menu.actions_by_id["missions"].trigger()
        assert shell.full.pages.currentIndex() == 2
        c.voice_event({"type": "state", "state": "error"})
        assert all(m["status"] == "unknown" for m in c.missions.values())
        assert not errors
    finally:
        c.voice_worker = None
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_multi_mission_snapshots_keep_other_running_mission_visible_after_completion(
    app, monkeypatch
):
    from jarvis.desktop.presentation import project_task

    c, shell = make_shell(app, monkeypatch)
    c.reduced_motion = True

    def snapshot(a, b):
        c.voice_event(
            {
                "type": "missions",
                "missions": [
                    project_task(
                        {"id": identifier, "objective": identifier, "status": state, "steps": []}
                    )
                    for identifier, state in [("a", a), ("b", b)]
                ],
            }
        )

    try:
        shell.show_full()
        snapshot("running", "queued")
        assert c.task["id"] == "a"
        snapshot("completed", "running")
        assert c.task["id"] == "b" and c.task["status"] == "running"
        assert shell.full.assistant.mission.panels[0].bound_task["id"] == "b"
        c.clear_activity()
        assert c.missions
        snapshot("completed", "cancelled")
        assert c.task["status"] == "cancelled"
        assert not shell.full.assistant.mission.expanded
        c.clear_activity()
        assert not c.missions and c.task is None
    finally:
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_two_mission_cards_fit_small_window(app, monkeypatch):
    from jarvis.desktop.presentation import project_task

    c, shell = make_shell(app, monkeypatch)
    c.reduced_motion = True
    try:
        shell.full.resize(800, 730)
        shell.show_full()
        c.voice_event(
            {
                "type": "missions",
                "missions": [
                    project_task(
                        {
                            "id": str(i),
                            "objective": "Un objectif très détaillé " * 20,
                            "status": "running",
                            "current_tool": "web_answer",
                            "steps": [{"tool": "web_answer", "ok": True}] * 3,
                        }
                    )
                    for i in range(2)
                ],
            }
        )
        panel = shell.full.assistant
        wait_until(app, lambda: panel.mission.geometry().right() < panel.width())
        assert shell.full.width() == 800
        assert panel.controls.geometry().bottom() < panel.height()
        assert all(p.cancel.isVisible() for p in panel.mission.panels)
    finally:
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_assistant_mission_is_beside_orb_then_becomes_dismissible_bilan(app, monkeypatch):
    from PySide6.QtCore import QPoint

    from jarvis.desktop.presentation import project_task

    c, shell = make_shell(app, monkeypatch)
    c.reduced_motion = True
    try:
        shell.show_full()
        panel = shell.full.assistant
        assert panel.mission.isHidden()
        c.voice_event(
            project_task(
                {
                    "id": "mission",
                    "objective": "Préparer ma journée",
                    "status": "running",
                    "current_tool": "list_calendar_events",
                    "steps": [{"tool": "list_files", "ok": True}],
                }
            )
        )
        app.processEvents()
        assert panel.mission.isVisible()
        assert (
            panel.mission.mapToGlobal(QPoint()).x()
            > panel.orb.mapToGlobal(QPoint()).x() + panel.orb.width()
        )
        assert panel.mission.current.text() == "En cours · Agenda"
        assert not panel.mission.dismiss.isVisible()
        c.voice_event(
            project_task(
                {
                    "id": "mission",
                    "objective": "Préparer ma journée",
                    "status": "completed",
                    "steps": [],
                }
            )
        )
        app.processEvents()
        assert not panel.mission.expanded and panel.mission.dismiss.isVisible()
        assert not panel.mission.cancel.isVisible()
        panel.mission.dismiss.click()
        assert panel.mission.isHidden() and c.task is not None
        assert not hasattr(shell.compact, "mission")
        assert panel.orb.width() == 360
        c.voice_event(project_task({"id": "next", "status": "needs_confirmation", "steps": []}))
        assert not panel.mission.isHidden() and panel.mission.expanded
        assert "accord" in panel.mission.state.text()
        assert not panel.mission.cancel.isVisible()
    finally:
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_compact_mission_opens_activity_even_when_cards_exist(app, monkeypatch):
    from jarvis.desktop.presentation import project_activity, project_task

    c, shell = make_shell(app, monkeypatch)
    c.reduced_motion = True
    try:
        c.voice_event(project_activity("get_volume", {"ok": True, "volume": 30}, "volume"))
        c.voice_event(
            project_task(
                {
                    "id": "mission",
                    "objective": "Mon objectif",
                    "status": "running",
                    "current_tool": "open_app",
                    "steps": [],
                }
            )
        )
        shell.show_compact()
        app.processEvents()
        assert shell.compact.orb.isVisible()
        menu = shell.compact.make_menu()
        menu.actions_by_id["missions"].trigger()
        assert shell.full.isVisible() and shell.full.pages.currentIndex() == 2
    finally:
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_mission_cancel_uses_existing_controller_and_reduced_motion_stops_fade(app, monkeypatch):
    from unittest.mock import Mock

    from jarvis.desktop.presentation import project_task

    c, shell = make_shell(app, monkeypatch)
    try:
        c.voice_worker = Mock()
        c.voice_state = "listening"
        c.voice_event(project_task({"id": "mission", "status": "running", "steps": []}))
        panel = shell.full.assistant.mission
        assert panel.cancel.isEnabled()
        panel.cancel.click()
        c.voice_worker.cancel_task.assert_called_once_with()
        c.voice_worker.interrupt.assert_not_called()
        c.reduced_motion = True
        c.changed.emit()
        assert panel.opacity.opacity() == 1 and panel.fade.state() == panel.fade.State.Stopped
        c.voice_state = "error"
        c.changed.emit()
        assert not panel.cancel.isEnabled()
    finally:
        c.voice_worker = None
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_mission_layout_fits_small_window_with_long_objective(app, monkeypatch):
    from jarvis.desktop.presentation import project_task

    c, shell = make_shell(app, monkeypatch)
    c.reduced_motion = True
    try:
        shell.full.resize(800, 730)
        shell.show_full()
        c.voice_event(
            project_task(
                {
                    "id": "mission",
                    "objective": "Un objectif très détaillé " * 20,
                    "status": "running",
                    "current_tool": "open_app",
                    "steps": [{"tool": "open_app", "ok": True}] * 8,
                }
            )
        )
        app.processEvents()
        panel = shell.full.assistant
        wait_until(app, lambda: panel.mission.geometry().right() < panel.width())
        assert shell.full.width() == 800
        assert panel.mission.geometry().right() < panel.width()
        assert panel.controls.geometry().bottom() < panel.height()
        assert panel.mission.cancel.isVisible()
        assert len([w for w in panel.mission.steps if w.isVisible()]) == 3
    finally:
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_screen_indicator_follows_overlapping_operations_and_session_end(app, monkeypatch):
    from jarvis.desktop.presentation import project_activity
    from jarvis.desktop.tray import presence

    c, shell = make_shell(app, monkeypatch)
    try:
        c.voice_state = "thinking"
        c.voice_event(project_activity("describe_screen", None, "a", "started"))
        c.voice_event(project_activity("capture_window", None, "b", "started"))
        assert len(c.screen_operations) == 2
        assert shell.full.assistant.status.text() == "Observation d’écran en cours"
        assert "Observation" in shell.orb_window.status.text()
        assert presence(c)[0] == "Observation d’écran en cours"
        c.voice_event(project_activity("describe_screen", {"ok": False}, "a"))
        assert c.screen_operations == {"b"}
        c.voice_event(project_activity("capture_window", None, "b", "cancelled"))
        assert not c.screen_operations
        c.voice_event(project_activity("ask_about_screen", None, "c", "started"))
        c.voice_event({"type": "state", "state": "error", "retryable": True})
        assert not c.screen_operations
        assert shell.full.assistant.status.text() == "Vocal indisponible"
    finally:
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_missions_keep_bounded_session_bilans_and_clear_only_when_idle(app, monkeypatch):
    from jarvis.desktop.presentation import project_task

    c, shell = make_shell(app, monkeypatch)
    try:
        for i in range(7):
            c.voice_event(
                project_task(
                    {
                        "id": str(i),
                        "status": "completed",
                        "objective": "<b>Mission</b> " + str(i),
                        "steps": [{"tool": "open_app", "ok": True}],
                    }
                )
            )
        assert len(c.mission_history) == 4
        texts = [w.text() for w in shell.full.findChildren(QLabel)]
        assert "<b>Mission</b> 6" in texts
        c.voice_event(
            project_task(
                {
                    "id": "current",
                    "status": "running",
                    "objective": "Objectif en cours",
                    "current_tool": "open_app",
                    "steps": [],
                }
            )
        )
        c.clear_activity()
        assert c.task["id"] == "current" and len(c.mission_history) == 4
        assert any(w.text() == "En cours · Application" for w in shell.full.findChildren(QLabel))
        c.voice_event({"type": "state", "state": "error"})
        assert c.task["status"] == "unknown"
        c.clear_activity()
        assert c.task is None and not c.mission_history
    finally:
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_screen_card_and_mission_render_without_swallowed_qt_slot_errors(app, monkeypatch):
    import sys

    from jarvis.desktop.presentation import project_activity, project_task

    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: errors.append(args))
    c, shell = make_shell(app, monkeypatch)
    try:
        c.voice_event(
            project_activity(
                "ask_about_screen",
                {
                    "ok": True,
                    "analysis": "<b>Résultat lisible</b>",
                    "source": "window",
                    "image_path": "PRIVATE_PATH",
                },
                "screen",
            )
        )
        c.voice_event(
            project_task(
                {"id": "a", "status": "completed", "objective": "Comprendre l’erreur", "steps": []}
            )
        )
        panel = shell.full.pages.widget(1)
        assert panel.clear.isEnabled()
        labels = panel.findChildren(QLabel)
        assert any(w.text() == "<b>Résultat lisible</b>" for w in labels)
        assert all("PRIVATE" not in w.text() for w in labels)
        c.clear_cards()
        assert not panel.clear.isEnabled()
        assert not errors
    finally:
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_cards_and_actions_are_shared_bounded_and_confirmation_stays_vocal(app, monkeypatch):
    from jarvis.desktop.presentation import project_activity

    controller, shell = make_shell(app, monkeypatch, demo=True)
    try:
        controller.reduced_motion = True
        shell.show_compact()
        controller.voice_event(
            project_activity(
                "list_calendar_events",
                {
                    "ok": True,
                    "events": [
                        {"title": "<b>Réunion</b>", "start": "10:00", "token": "PRIVATE_TOKEN"}
                    ],
                },
                "calendar",
            )
        )
        assert len(controller.cards) == 1
        assert not hasattr(shell.compact, "hint_area")
        menu = shell.compact.make_menu()
        menu.actions_by_id["details"].trigger()
        assert shell.full.isVisible() and shell.full.pages.currentIndex() == 1
        labels = shell.full.cards_page.findChildren(QLabel)
        meeting = next(w for w in labels if "<b>Réunion</b>" in w.text())
        assert meeting.textFormat().name == "PlainText"
        assert all("PRIVATE" not in w.text() for w in labels)
        controller.voice_event(
            project_activity(
                "prepare_send_message",
                {"ok": False, "requires_confirmation": True, "token": "PRIVATE_TOKEN"},
                "message",
            )
        )
        shell.full.navigate(2)
        assert any(
            "Accord vocal attendu" in w.text() for w in shell.full.activity.findChildren(QLabel)
        )
        assert not any(b.text() == "Confirmer" for b in shell.full.findChildren(QPushButton))
        for i in range(50):
            controller.voice_event(project_activity("open_app", {"ok": True}, str(i)))
        assert len(controller.activity) == 30
        controller.clear_cards()
        assert not controller.cards
        assert not shell.full.assistant.peek.isVisibleTo(shell.full)
    finally:
        shell.finish_transfer()
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()


def test_task_cancel_button_waits_for_actual_outcome_and_never_confirms_actions(app, monkeypatch):
    controller, shell = make_shell(app, monkeypatch)

    class Worker:
        cancellations = 0

        def cancel_task(self):
            self.cancellations += 1

    worker = Worker()
    controller.voice_worker = worker
    try:
        shell.show_full()
        controller.voice_event(
            {
                "type": "task_progress",
                "id": "task",
                "status": "running",
                "steps": [],
                "step_count": 0,
            }
        )
        shell.full.navigate(2)
        app.processEvents()
        cancel = shell.full.activity.findChild(QPushButton, "cancelTask")
        assert cancel.isEnabled()
        cancel.click()
        assert worker.cancellations == 1
        assert controller.task["status"] == "running"  # Sending a request is not completion.
        controller.voice_event(
            {
                "type": "task_progress",
                "id": "task",
                "status": "cancelling",
                "steps": [],
                "step_count": 0,
            }
        )
        app.processEvents()
        cancel = shell.full.activity.findChild(QPushButton, "cancelTask")
        assert not cancel.isEnabled()
        controller.voice_event(
            {
                "type": "task_progress",
                "id": "task",
                "status": "cancelled",
                "steps": [],
                "step_count": 0,
            }
        )
        app.processEvents()
        assert shell.full.activity.findChild(QPushButton, "cancelTask") is None
        assert any("Tâche annulée" in w.text() for w in shell.full.activity.findChildren(QLabel))
    finally:
        controller.voice_worker = None
        shell.finish_transfer()
        for window in (shell.full, shell.compact, shell.orb_window):
            window.hide()
