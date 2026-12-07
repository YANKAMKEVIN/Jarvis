"""Smoke scenarios that drive real apps: TextEdit, Safari, Messages, WhatsApp, Telegram."""

import json
import os
import time
from datetime import datetime

from smoke.core import (
    SAFARI_URL,
    SMOKE_TEXT,
    CheckFailed,
    Context,
    Skipped,
    _check_png,
    app_running,
    call,
    call_ok,
    confirm_as_user,
    expect,
    frontmost_app,
    osascript,
    pbcopy,
    pbpaste,
    sh,
    wait_until,
)


def group_textedit(ctx: Context, step) -> None:
    was_running = app_running("TextEdit")
    doc = ctx.workdir / "smoke.txt"
    doc.write_text("")
    original_clipboard = pbpaste()

    def setup_and_focus():
        # Setup (not under test): open a throwaway document.
        sh("open", "-a", "TextEdit", str(doc))
        expect(wait_until(lambda: frontmost_app() == "TextEdit"), "TextEdit pas au premier plan")
        # A freshly launched TextEdit is frontmost before its document window
        # exists; wait for the window so the next checks are not a race.
        expect(
            wait_until(
                lambda: (
                    int(
                        osascript(
                            'tell application "System Events" to count windows of process "TextEdit"',
                            check=False,
                        )
                        or 0
                    )
                    > 0
                ),
                timeout=10,
            ),
            "fenetre TextEdit absente",
        )
        time.sleep(0.5)
        call_ok(ctx, "open_app", "TextEdit")
        expect(frontmost_app() == "TextEdit", f"app au premier plan : {frontmost_app()}")

    def active_window():
        # Lives here rather than in "system": System Events cannot read the
        # windows of the app hosting this process (e.g. Claude) when it is
        # frontmost, so the check needs a known, neutral frontmost app.
        result = call_ok(ctx, "get_active_window")
        expect(
            result.get("target_app") == "TextEdit", f"fenetre active : {result.get('target_app')}"
        )

    def type_():
        # Re-check right before typing: never type into another app.
        expect(frontmost_app() == "TextEdit", f"app au premier plan : {frontmost_app()}")
        call_ok(ctx, "type_text", SMOKE_TEXT)
        time.sleep(0.3)
        text = osascript('tell application "TextEdit" to text of front document', check=False)
        if text:  # Automation permission granted: strongest check.
            expect(text.strip() == SMOKE_TEXT, f"document contient {text!r}")

    def copy():
        call_ok(ctx, "select_all_and_copy")
        expect(wait_until(lambda: pbpaste() == SMOKE_TEXT), f"pbpaste={pbpaste()!r}")

    def capture():
        if not ctx.perms.get("screen_recording"):
            raise Skipped("permission Enregistrement de l'ecran manquante")
        path = ctx.workdir / "textedit.png"
        call_ok(ctx, "capture_window", "TextEdit", str(path))
        _check_png(path)

    def delete():
        call_ok(ctx, "select_all_and_delete")
        time.sleep(0.3)
        text = osascript('tell application "TextEdit" to text of front document', check=False)
        expect(text.strip() == "", f"document non vide : {text!r}")

    try:
        step("open_app TextEdit (focus)", setup_and_focus, critical=True)
        step("get_active_window", active_window, critical=True)
        step("type_text", type_)
        step("select_all_and_copy", copy)
        step("capture_window TextEdit", capture)
        step("select_all_and_delete", delete)
    finally:
        osascript(
            'tell application "TextEdit" to close (every document whose path is '
            f'"{doc}") saving no',
            check=False,
        )
        pbcopy(original_clipboard)

    if not was_running:

        def close():
            call_ok(ctx, "close_app", "TextEdit")
            expect(wait_until(lambda: not app_running("TextEdit")), "TextEdit tourne encore")

        try:
            step("close_app TextEdit", close)
        finally:
            # Under memory pressure TextEdit can finish launching after a
            # failed setup step: give it a moment to appear, then make sure
            # the app we started does not outlive the test.
            wait_until(lambda: app_running("TextEdit"), timeout=3)
            for _ in range(2):
                if not app_running("TextEdit"):
                    break
                osascript('tell application "TextEdit" to quit saving no', check=False)
                wait_until(lambda: not app_running("TextEdit"), timeout=5)


def group_safari(ctx: Context, step) -> None:
    was_running = app_running("Safari")
    state = {}

    def current_url() -> str:
        return osascript('tell application "Safari" to URL of current tab of front window')

    def open_():
        result = call_ok(ctx, "browse_open_url", SAFARI_URL, "Safari", True)
        expect(result.get("state_confirmed") is True, f"state_confirmed false : {result}")
        expect(wait_until(lambda: "example.com" in current_url()), f"URL active : {current_url()}")

    def active():
        result = call_ok(ctx, "browse_get_active_tab", "Safari")
        expect("example.com" in json.dumps(result), f"onglet actif : {result}")

    def list_():
        result = call_ok(ctx, "browse_list_tabs", "Safari")
        tabs = result.get("tabs") or []
        matches = [t for t in tabs if "example.com" in str(t.get("url", ""))]
        expect(matches, "onglet example.com absent de la liste")
        state["index"] = matches[-1].get("index")
        state["other"] = next(
            (t.get("index") for t in tabs if "example.com" not in str(t.get("url", ""))),
            None,
        )

    def activate():
        if state.get("other") is None:
            raise Skipped("un seul onglet, rien a basculer")
        call_ok(ctx, "browse_activate_tab", None, state["other"], "Safari")
        expect(wait_until(lambda: "example.com" not in current_url()), "bascule non constatee")
        call_ok(ctx, "browse_activate_tab", None, state["index"], "Safari")
        expect(wait_until(lambda: "example.com" in current_url()), "retour non constate")

    try:
        step("browse_open_url example.com", open_, critical=True)
        step("browse_get_active_tab", active)
        step("browse_list_tabs", list_)
        step("browse_activate_tab (index)", activate)
    finally:
        if not was_running:
            osascript('tell application "Safari" to quit', check=False)
        else:
            osascript(
                'tell application "Safari" to close (every tab of every window '
                'whose URL contains "example.com")',
                check=False,
            )


def group_messaging(ctx: Context, step) -> None:
    state = {}

    def prepare():
        # No recipient: no UI is touched; only a pending action is registered.
        result = call_ok(ctx, "prepare_send_message", "SmokeTestApp", "ne pas envoyer")
        expect(result.get("requires_confirmation") is True, "requires_confirmation absent")
        expect(bool(result.get("token")), "token absent")
        state["token"] = result["token"]

    def cancel():
        result = call_ok(ctx, "cancel_action", state["token"])
        expect(result.get("cancelled") is True, f"annulation non effective : {result}")

    def confirm_after_cancel():
        result = call(ctx, "confirm_action", state["token"])
        expect(
            result.get("error_code") == "no_pending_action",
            f"confirm apres annulation devrait echouer : {result}",
        )

    step("prepare_send_message (sans envoi)", prepare, critical=True)
    step("cancel_action", cancel)
    step("confirm_action refuse apres annulation", confirm_after_cancel)


def group_whatsapp(ctx: Context, step) -> None:
    # Live recipient verification against the real WhatsApp UI, WITHOUT sending.
    # Opt-in: set JARVIS_SMOKE_WHATSAPP_CONTACT to a SAFE contact (yourself or a
    # test contact). prepare_send_message runs the full verify + navigate path
    # and only REGISTERS a pending send; we cancel it immediately, so nothing is
    # ever sent (the send would happen only on confirm_action, never called).
    contact = os.environ.get("JARVIS_SMOKE_WHATSAPP_CONTACT", "").strip()
    state = {}

    def prepare_and_verify():
        if not contact:
            raise Skipped(
                "definis JARVIS_SMOKE_WHATSAPP_CONTACT=<contact sur> pour activer ce test"
            )
        result = call(
            ctx,
            "prepare_send_message",
            "WhatsApp",
            "Test smoke Jarvis - ne pas envoyer.",
            contact,
        )
        if result.get("error_code") == "recipient_not_verified":
            raise CheckFailed(
                "conversation non verifiee : la bonne discussion n'a pas pu etre ouverte"
            )
        expect(
            result.get("ok") is True,
            f"prepare -> {result.get('error_code')} : {result.get('message')}",
        )
        expect(result.get("requires_confirmation") is True, "confirmation non requise")
        expect(bool(result.get("token")), "token absent")
        expect(result.get("recipient_verified") is True, "destinataire non marque verifie")
        state["token"] = result["token"]

    def cancel_without_sending():
        if "token" not in state:
            raise Skipped("pas de token (verification ignoree ou echouee)")
        result = call_ok(ctx, "cancel_action", state["token"])
        expect(result.get("cancelled") is True, f"annulation non effective : {result}")

    step("verif destinataire + composer (sans envoi)", prepare_and_verify, critical=True)
    step("annulation (rien n'est envoye)", cancel_without_sending)


def group_telegram(ctx: Context, step) -> None:
    # Telegram goes through the account API (Telethon), not the UI. The ONLY
    # chat this group ever sends to is the user's own "Messages enregistres"
    # (Saved Messages): the target is hard-coded, never configurable. Opt-in
    # because it really sends: JARVIS_SMOKE_TELEGRAM=1, after a one-time
    # "python -m jarvis.tools.telegram_api login".
    from jarvis.tools.telegram_api import TelethonBackend

    state = {}

    def connected():
        if os.environ.get("JARVIS_SMOKE_TELEGRAM", "").strip() != "1":
            raise Skipped(
                "definis JARVIS_SMOKE_TELEGRAM=1 pour activer ce test (envoi reel a toi-meme)"
            )
        if not TelethonBackend().configured():
            raise Skipped("Telegram non connecte : identifiants API ou session manquants")
        state["ready"] = True

    def unknown_recipient_refused():
        if not state.get("ready"):
            raise Skipped("Telegram non connecte")
        result = call(
            ctx,
            "prepare_send_message",
            "Telegram",
            "Test smoke Jarvis - ne doit jamais partir.",
            "zz Inconnu Jarvis Smoke",
        )
        expect(result.get("ok") is False, "un destinataire inconnu a ete accepte")
        expect(
            result.get("error_code") == "recipient_not_verified",
            f"refus inattendu : {result.get('error_code')} : {result.get('message')}",
        )
        expect("token" not in result, "un envoi a ete prepare malgre le refus")

    def send_to_saved_messages():
        if not state.get("ready"):
            raise Skipped("Telegram non connecte")
        stamp = datetime.now().isoformat(timespec="seconds")
        prepared = call_ok(
            ctx,
            "prepare_send_message",
            "Telegram",
            f"Test smoke Jarvis {stamp} (envoi a moi-meme).",
            "Messages enregistres",
        )
        expect(prepared.get("recipient_verified") is True, "destinataire non verifie")
        confirmed = confirm_as_user(ctx, prepared["token"])
        result = confirmed.get("result", confirmed)
        expect(result.get("state_confirmed") is True, f"envoi non confirme par Telegram : {result}")
        expect(isinstance(result.get("message_id"), int), "identifiant de message absent")

    step("connexion Telegram", connected)
    step("destinataire inconnu refuse (sans envoi)", unknown_recipient_refused, critical=True)
    step("envoi a Messages enregistres + confirmation", send_to_saved_messages, critical=True)
