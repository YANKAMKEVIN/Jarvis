"""More desktop ui missions tests (split from test_desktop_ui_missions.py)."""

from PySide6.QtWidgets import QLabel, QPushButton

from desktop_ui_helpers import (
    make_shell,
)
from test_desktop_ui_missions import app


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
        # A tool result token never becomes a button: only the runtime's pending list does.
        assert not any(
            b.text() == "Confirmer" and b.isVisibleTo(shell.full)
            for b in shell.full.findChildren(QPushButton)
        )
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
