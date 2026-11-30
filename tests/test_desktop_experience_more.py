"""More desktop experience tests (split from test_desktop_experience.py)."""

from unittest.mock import Mock

from test_desktop_experience import ui


def test_connection_in_progress_can_be_stopped_without_waiting_for_timeout(ui):
    app, c, shell = ui
    c.demo = False
    c.voice_worker = Mock()
    c.voice_state = "starting"
    c.voice_desired = True
    menu = shell.compact.make_menu()
    assert menu.actions_by_id["session"].isEnabled()
    menu.actions_by_id["session"].trigger()
    c.voice_worker.stop.assert_called_once()
    assert not c.voice_desired


def test_routine_refusal_is_visible_in_configuration_and_companion(ui, tmp_path):
    from jarvis.desktop.routines import RoutineDialog
    from jarvis.macros import MacroStore

    app, c, shell = ui
    store = MacroStore(tmp_path / "receipt.db")
    store.save("Focus", "Read agenda")
    dialog = RoutineDialog(c, store=store)
    try:
        c.demo = False
        c.voice_worker = Mock()
        c.voice_state = "listening"
        dialog.list.setCurrentRow(0)
        dialog.launch()
        c.voice_event(
            {"type": "routine_result", "name": "Focus", "ok": False, "reason": "read_only_mode"}
        )
        assert "lecture seule" in dialog.notice.text()
        assert shell.compact.bubble.current is not None
        assert "lecture seule" in shell.compact.bubble.current.text
    finally:
        dialog.close()
        dialog.deleteLater()


def test_duplicate_wake_does_not_replace_a_healthy_live_session(ui):
    app, c, shell = ui
    c.voice_desired = True
    c.voice_state = "listening"
    c.voice_worker = Mock()
    shell.recovery.after_wake()
    c.voice_worker.stop.assert_not_called()
    assert not shell.recovery.timer.isActive()


def test_rejected_routine_does_not_claim_transmission_or_stay_pending(ui, tmp_path):
    from jarvis.desktop.routines import RoutineDialog
    from jarvis.macros import MacroStore

    app, c, shell = ui
    dialog = RoutineDialog(c, store=MacroStore(tmp_path / "routine.db"))
    try:
        dialog.template("Ma journée")
        dialog.save()
        c.demo = False
        c.voice_state = "listening"
        c.voice_worker = Mock()
        c.voice_worker.run_routine.return_value = False
        dialog.launch()
        assert dialog.pending_name is None
        assert "refusée" in dialog.notice.text()
        assert "transmise" not in dialog.notice.text()
        assert dialog.run.isEnabled()
    finally:
        dialog.close()
        dialog.deleteLater()


def test_wake_word_setting_persists_replaces_hold_mode_and_shows_local_standby(ui):
    app, c, shell = ui
    c.demo = False
    c.start_voice = Mock()
    shell.set_push_to_talk(True)
    shell.set_wake_word(True)
    assert c.wake_enabled and not c.ptt_enabled and shell.full.wake_check.isChecked()
    assert shell.settings.value("input/wake_word") in (True, "true")
    assert shell.settings.value("input/push_to_talk") in (False, "false")
    c.start_voice.assert_called_once()
    c.voice_worker = Mock()
    c.voice_event({"type": "state", "state": "muted", "mic_open": True, "standby": True})
    panel = shell.full.assistant
    panel.render()
    assert panel.status.text() == "En veille" and "rien n’est envoyé" in panel.voice_notice.text()
    shell.set_push_to_talk(True)
    assert not c.wake_enabled and c.ptt_enabled
    assert "prochain démarrage" in c.tool_notice
