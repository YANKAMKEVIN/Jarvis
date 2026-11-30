"""More desktop ux tests (split from test_desktop_ux.py)."""

from jarvis.desktop.app import STYLE
from test_desktop_ux import app, listen, shell


def test_sidebar_counts_unseen_cards_and_marks_running_activity(shell, app):
    from jarvis.desktop.presentation import project_activity, project_task

    c, window = shell.controller, shell.full
    cards, activity = window.nav[1], window.nav[2]
    shell.show_full()
    listen(c)
    assert cards.badge == 0 and not activity.live
    c.voice_event(project_activity("get_volume", {"ok": True, "volume": 40}, "v"))
    c.voice_event(
        project_activity(
            "list_calendar_events",
            {"ok": True, "events": [{"title": "Point", "start": "10:00"}]},
            "cal",
        )
    )
    assert cards.badge == 2 and "2 nouvelles" in cards.accessibleName()
    window.navigate(1)
    assert cards.badge == 0
    c.voice_event(
        project_activity("list_reminders", {"ok": True, "reminders": [{"text": "Pain"}]}, "r")
    )
    assert cards.badge == 0  # arrives under the user's eyes
    window.navigate(0)
    c.clear_cards()
    assert cards.badge == 0
    c.voice_event(
        project_task(
            {
                "id": "m",
                "objective": "Trier",
                "status": "running",
                "current_tool": "list_files",
                "steps": [],
            }
        )
    )
    assert activity.live and not activity.timer.isActive()  # reduced motion: steady dot
    c.reduced_motion = False
    c.changed.emit()
    assert activity.timer.isActive()
    c.voice_event(
        project_task({"id": "m", "objective": "Trier", "status": "completed", "steps": []})
    )
    assert not activity.live and not activity.timer.isActive()


def test_status_title_takes_the_state_colour_and_fades_unless_motion_is_reduced(shell, app):
    from PySide6.QtCore import QPropertyAnimation

    from jarvis.desktop.visuals import STATE_COLORS, state_tint

    assert state_tint("off") == "#eef7ff" and state_tint("inconnu") == "#eef7ff"
    assert state_tint("thinking") not in {"#eef7ff", STATE_COLORS["thinking"]}
    assert state_tint("error", amount=1.0) == STATE_COLORS["error"]
    c, panel = shell.controller, shell.full.assistant
    shell.show_full()
    assert "#eef7ff" in panel.status.styleSheet()
    listen(c, "thinking")
    assert state_tint("thinking") in panel.status.styleSheet()
    assert (
        panel.status_fade.state() != QPropertyAnimation.State.Running
        and panel.status_opacity.opacity() == 1.0
    )
    c.reduced_motion = False
    c.voice_event({"type": "state", "state": "speaking", "mic_open": True})
    assert state_tint("speaking") in panel.status.styleSheet()
    assert panel.status_fade.state() == QPropertyAnimation.State.Running
    c.reduced_motion = True
    c.changed.emit()
    assert (
        panel.status_fade.state() != QPropertyAnimation.State.Running
        and panel.status_opacity.opacity() == 1.0
    )


def test_application_icon_is_bundled_and_renders(app):
    from jarvis.desktop.tray import app_icon

    icon = app_icon()
    assert not icon.isNull()
    image = icon.pixmap(128, 128).toImage()
    assert image.pixelColor(2, 2).alpha() == 0  # transparent corner around the rounded tile
    assert image.pixelColor(64, 64).lightness() > 200  # glowing core


def test_counts_agree_in_number_instead_of_using_parenthesised_plurals(shell):
    from jarvis.desktop.presentation import count_label, project_activity

    assert count_label(0, "carte") == "0 carte" and count_label(1, "carte") == "1 carte"
    assert count_label(2, "carte") == "2 cartes"
    assert count_label(3, "étape traitée", "étapes traitées") == "3 étapes traitées"
    assert count_label(4, "rendez-vous", "rendez-vous") == "4 rendez-vous"
    c = shell.controller
    shell.show_full()
    c.voice_event(
        project_activity("list_reminders", {"ok": True, "reminders": [{"text": "Pain"}]}, "r")
    )
    assert next(iter(c.cards.values()))["body"] == "1 rappel · 1 affiché"
    assert shell.full.assistant.details_button.text().startswith("1 carte ·")
    assert shell.orb_window.status.text().endswith("· 1 carte")
    c.voice_event(
        project_activity(
            "list_calendar_events",
            {
                "ok": True,
                "events": [
                    {"title": "Point", "start": "10:00"},
                    {"title": "Déjeuner", "start": "12:30"},
                ],
            },
            "cal",
        )
    )
    assert c.cards["calendar"]["body"] == "2 rendez-vous · 2 affichés"
    assert shell.full.assistant.details_button.text().startswith("2 cartes ·")
    assert shell.orb_window.status.text().endswith("· 2 cartes")


def test_header_names_the_page_and_footer_reports_the_connection(shell):
    c, window = shell.controller, shell.full
    shell.show_full()
    assert window.page_title.text() == "ASSISTANT"
    for index, name in enumerate(("ASSISTANT", "CARTES", "ACTIVITÉ", "RÉGLAGES")):
        window.navigate(index)
        assert window.page_title.text() == name
    footnote = window.assistant.footnote
    assert footnote.text() == "GEMINI LIVE · HORS LIGNE"
    listen(c)
    assert "CONNECTÉ" in footnote.text()
    c.voice_event({"type": "state", "state": "error", "message": "Connexion perdue."})
    assert "INTERROMPUE" in footnote.text()
    from PySide6.QtWidgets import QLabel

    mentions = [
        w.text()
        for w in window.findChildren(QLabel)
        if "jarvis" in w.text().replace(" ", "").casefold() and w.isVisible()
    ]
    assert mentions == ["J A R V I S"]


def test_shorten_cuts_on_a_word_and_marks_the_cut():
    from jarvis.desktop.presentation import shorten

    assert shorten("Court.") == "Court."
    text = (
        "Le TGV met environ deux heures, avec un train toutes les demi-heures aux heures de pointe"
    )
    cut = shorten(text, 40)
    assert cut == "Le TGV met environ deux heures, avec un…" and len(cut) <= 41
    assert shorten("a  b\n c", 10) == "a b c"
    assert shorten("x" * 60, 20) == "x" * 20 + "…"  # no space to cut on


def test_latest_card_preview_is_a_clickable_card_with_a_clean_excerpt(shell, app):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from jarvis.desktop.presentation import project_activity

    c, panel = shell.controller, shell.full.assistant
    shell.show_full()
    long_answer = "Le TGV Paris–Lyon met environ deux heures. " * 8
    c.voice_event(
        project_activity(
            "web_answer",
            {
                "ok": True,
                "external_knowledge_retrieved": True,
                "message": long_answer,
                "sources": [],
            },
            "w",
        )
    )
    app.processEvents()
    assert panel.peek.isVisible() and panel.peek.title.text() == "Réponse web"
    summary = panel.peek.summary.text()
    assert summary.endswith("…") and len(summary) <= 151 and not summary[:-1].endswith(" ")
    assert bool(panel.peek.title.alignment() & Qt.AlignmentFlag.AlignLeft)
    QTest.mouseClick(panel.peek, Qt.MouseButton.LeftButton)
    assert shell.full.pages.currentIndex() == 1


def test_stylesheet_gives_buttons_a_pressed_state_and_navigation_a_hover():
    for selector in (
        "QPushButton:pressed",
        "QPushButton#primary:pressed",
        "QPushButton#quiet:pressed",
        "QPushButton#nav:hover",
        "QPushButton#nav:pressed",
        "QPushButton#tool:pressed",
    ):
        assert selector + " {" in STYLE


def test_orb_shrinks_so_nothing_overlaps_at_the_minimum_window_size(shell, app):
    from PySide6.QtTest import QTest

    c, panel = shell.controller, shell.full.assistant
    shell.full.resize(800, 730)
    shell.show_full()

    def settled():
        for _ in range(6):
            app.processEvents()
            QTest.qWait(10)

    settled()
    assert panel.suggestions.isVisible() and 160 <= panel.orb.width() < 360
    assert panel.status.geometry().top() >= panel.orb_slot.geometry().bottom()
    assert panel.footnote.geometry().bottom() < panel.height()
    c.voice_event(
        {
            "type": "state",
            "state": "error",
            "message": "Clé Gemini manquante. Ajoutez GOOGLE_API_KEY dans le fichier .env du projet "
            "ou dans ~/Library/Application Support/Jarvis/desktop.env, puis réessayez.",
        }
    )
    settled()
    assert panel.error_banner.isVisible()
    assert panel.status.geometry().top() >= panel.orb_slot.geometry().bottom()
    assert panel.footnote.geometry().bottom() < panel.height()
    shell.full.resize(1080, 800)
    c.voice_event({"type": "state", "state": "off"})
    settled()
    assert panel.orb.width() == 360
