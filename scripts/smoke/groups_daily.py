"""Smoke scenarios: briefing, documents, vision, scheduling, privacy, mail, timers, checklists, planning, usage."""

import asyncio
from datetime import datetime, timedelta

from smoke.core import (
    Context,
    Skipped,
    call,
    call_ok,
    confirm_as_user,
    expect,
)


def group_briefing(ctx: Context, step) -> None:
    # The briefing runs in the background and is announced by voice; from the
    # tool call we can only confirm it started (its result is not returned here).
    def start():
        result = call_ok(ctx, "morning_briefing")
        expect(result.get("briefing_started") is True, "briefing non demarre")

    step("morning_briefing (demarrage)", start)


def group_document(ctx: Context, step) -> None:
    def ask():
        doc = ctx.workdir / "smoke_doc.txt"
        doc.write_text("La reunion est prevue le 20 octobre 2026 a 14 heures.")
        result = call(ctx, "ask_about_document", str(doc), "Quelle est la date de la reunion ?")
        if result.get("error_code") == "model_error":
            raise Skipped("modele local indisponible (Ollama)")
        expect(result.get("ok") is True, f"ask -> {result.get('error_code')}")
        expect(bool(result.get("message")), "reponse vide")

    step("ask_about_document (modele local)", ask)


def group_vision_click(ctx: Context, step) -> None:
    # Safe check: a nonexistent target must be refused (no coordinates -> no
    # blind click). We never auto-click a real element in the smoke test.
    def refuses_unknown():
        result = call(ctx, "click_element", "element_inexistant_smoke_xyz_123")
        # The point: it must REFUSE (no blind click). Any failure code that means
        # "couldn't ground a target" is acceptable.
        expect(result.get("ok") is False, "un element inexistant ne doit pas etre clique")
        expect(
            result.get("error_code")
            in (
                "ui_element_not_found",
                "no_grounded_target",
                "ambiguous_ui_element",
                "focused_window_unavailable",
                "accessibility_denied",
            ),
            f"code inattendu : {result.get('error_code')}",
        )

    step("click_element refuse une cible inconnue", refuses_unknown)


def group_scheduled(ctx: Context, step) -> None:
    # Schedule -> confirm -> list -> cancel, against the throwaway store set in
    # main(). Never delivers (no send): delivery is the runner's job, not here.
    state = {}

    def schedule():
        when = (datetime.now() + timedelta(days=1)).isoformat(timespec="minutes")
        prep = call_ok(ctx, "schedule_message", "ContactSmokeTest", "ne pas envoyer", when)
        expect(prep.get("requires_confirmation") is True, "pas de confirmation requise")
        expect(bool(prep.get("token")), "token absent")
        confirmed = confirm_as_user(ctx, prep["token"])
        expect(confirmed.get("scheduled_id") is not None, f"non planifie : {confirmed}")
        state["id"] = confirmed["scheduled_id"]

    def recurring_rejects_bad_value():
        when = (datetime.now() + timedelta(days=1)).isoformat(timespec="minutes")
        result = call(ctx, "schedule_message", "X", "y", when, "WhatsApp", "hourly")
        expect(
            result.get("error_code") == "invalid_recurrence",
            f"recurrence invalide acceptee : {result}",
        )

    def list_them():
        result = call_ok(ctx, "list_scheduled_messages")
        ids = [m["id"] for m in result.get("scheduled", [])]
        expect(state["id"] in ids, "le message planifie n'apparait pas")

    def cancel_it():
        result = call_ok(ctx, "cancel_scheduled_message", state["id"])
        expect(result.get("ok") is True, f"annulation : {result}")

    step("schedule_message + confirm (sans envoi)", schedule, critical=True)
    step("schedule_message refuse une recurrence invalide", recurring_rejects_bad_value)
    step("list_scheduled_messages", list_them)
    step("cancel_scheduled_message", cancel_it)


def group_privacy(ctx: Context, step) -> None:
    def overview():
        result = call_ok(ctx, "privacy_overview")
        for key in ("memory_count", "scheduled_count", "reminder_count", "activity_count"):
            expect(isinstance(result.get(key), int), f"{key} manquant")

    step("privacy_overview", overview)


def group_mail(ctx: Context, step) -> None:
    # Read-only: never creates a draft in the user's real Mail.
    def read_unread():
        try:
            result = call(ctx, "list_unread_emails", 5)
        except Exception as error:
            raise Skipped(f"messagerie indisponible : {error}") from error
        if not result.get("ok"):
            raise Skipped(f"mails non lisibles : {result.get('error_code')}")
        expect("unread_count" in result, "unread_count manquant")

    step("list_unread_emails (lecture)", read_unread)


def group_timers(ctx: Context, step) -> None:
    # Independent session timers on the real monotonic clock and event loop.
    # One long timer is cancelled by id; one short timer must reach 'completed'.
    def scenario():
        async def run():
            t = ctx.tools
            long = await t["start_timer"](seconds=5, label="the")
            short = await t["start_timer"](seconds=2, label="four")
            expect(long.get("ok") and short.get("ok"), "les minuteurs ne demarrent pas")
            ids = {long["id"], short["id"]}
            expect(len(ids) == 2, "deux minuteurs doivent avoir des ids distincts")

            listed = await t["list_timers"]()
            running = {x["id"]: x for x in listed["timers"] if x["state"] == "running"}
            expect(ids <= set(running), "les deux minuteurs ne tournent pas")
            expect(
                0 < running[long["id"]]["remaining_seconds"] <= 5
                and 0 < running[short["id"]]["remaining_seconds"] <= 2,
                "temps restant hors bornes",
            )

            cancelled = await t["cancel_timer"](long["id"])
            expect(
                cancelled.get("ok") and cancelled.get("state") == "cancelled",
                "annulation ciblee ratee",
            )
            after = {x["id"]: x["state"] for x in (await t["list_timers"]())["timers"]}
            expect(after[long["id"]] == "cancelled", "le minuteur vise doit etre annule")
            expect(after[short["id"]] == "running", "l'autre minuteur doit continuer")

            await asyncio.sleep(2.4)
            final = {x["id"]: x["state"] for x in (await t["list_timers"]())["timers"]}
            expect(final[short["id"]] == "completed", "le minuteur court ne s'est pas termine")

        asyncio.run(run())

    step("start/list/cancel/fin de minuteurs", scenario)


def group_checklists(ctx: Context, step) -> None:
    # Persistent checklist against the throwaway db set in main() (never the
    # real ~/Library store). Re-reads with a fresh capability = "after restart".
    state = {}

    def create():
        result = call_ok(ctx, "manage_checklist", "create", text="Depart Smoke")
        expect(isinstance(result.get("list_id"), int), "list_id manquant")
        state["list"] = result["list_id"]

    def add():
        result = call_ok(ctx, "manage_checklist", "add", state["list"], "Preparer les documents")
        expect(result["items"], "aucun element ajoute")
        item = result["items"][-1]
        expect(item["done"] == 0, "un element ajoute ne doit pas etre coche")
        state["item"] = item["id"]

    def check():
        result = call_ok(ctx, "manage_checklist", "check", state["list"], None, state["item"], True)
        done = {i["id"]: i["done"] for i in result["items"]}
        expect(done[state["item"]] == 1, "l'element n'est pas coche")

    def uncheck():
        result = call_ok(
            ctx, "manage_checklist", "check", state["list"], None, state["item"], False
        )
        done = {i["id"]: i["done"] for i in result["items"]}
        expect(done[state["item"]] == 0, "l'element n'est pas decoche")

    def persists():
        from jarvis.capabilities.checklists import ChecklistsCapability

        reopened = ChecklistsCapability().manage("show", state["list"])
        expect(reopened.ok, f"relecture impossible : {reopened.error_code}")
        expect(
            any(i["id"] == state["item"] for i in reopened.data["items"]),
            "la checklist n'a pas survecu a une reouverture",
        )

    step("manage_checklist create", create, critical=True)
    step("manage_checklist add", add, critical=True)
    step("manage_checklist check", check)
    step("manage_checklist uncheck", uncheck)
    step("checklist persistee apres reouverture", persists)


def _tomorrow_window():
    tz = datetime.now().astimezone().tzinfo
    base = (datetime.now(tz) + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    return base.isoformat(timespec="minutes"), base.replace(hour=18).isoformat(timespec="minutes")


def group_planning(ctx: Context, step) -> None:
    # Read-only EventKit analysis. A denied read is skipped, never treated as
    # free time. Creates nothing in the real calendar.
    start, end = _tomorrow_window()

    def free():
        result = call(ctx, "find_free_slots", start, end, 60)
        if not result.get("ok"):
            raise Skipped(f"agenda non analysable : {result.get('error_code')}")
        expect(isinstance(result.get("slots"), list), "slots manquant")

    def conflicts():
        result = call(ctx, "calendar_conflicts", start, end)
        if not result.get("ok"):
            raise Skipped(f"agenda non analysable : {result.get('error_code')}")
        expect(isinstance(result.get("conflicts"), list), "conflicts manquant")

    def refuses_naive():
        result = call(ctx, "find_free_slots", "2026-10-20T09:00", "2026-10-20T18:00", 60)
        expect(
            result.get("ok") is False and result.get("error_code") == "invalid_range",
            "une date sans fuseau doit etre refusee",
        )

    step("find_free_slots (demain 9-18)", free)
    step("calendar_conflicts (demain 9-18)", conflicts)
    step("find_free_slots refuse une date sans fuseau", refuses_naive)


def group_notes_v2(ctx: Context, step) -> None:
    # search -> read -> append -> re-read, against the throwaway notes dir.
    state = {}

    def seed():
        call_ok(ctx, "save_note", "Penser au chargeur pour le voyage.", "Voyage Smoke")

    def search():
        result = call_ok(ctx, "search_notes", "chargeur")
        expect(result.get("notes"), "la note creee n'est pas retrouvee")
        state["id"] = result["notes"][0]["note_id"]

    def read():
        result = call_ok(ctx, "read_note", state["id"])
        expect("chargeur" in result.get("text", ""), "le texte lu ne contient pas le mot cherche")

    def append():
        call_ok(ctx, "append_note", state["id"], "Prendre aussi le passeport.")
        result = call_ok(ctx, "read_note", state["id"])
        text = result.get("text", "")
        expect(
            "chargeur" in text and "passeport" in text,
            "l'ajout a ecrase ou n'a pas conserve le texte precedent",
        )

    step("save_note (amorce)", seed, critical=True)
    step("search_notes retrouve la note", search, critical=True)
    step("read_note relit la note", read)
    step("append_note ajoute sans ecraser", append)


def group_document_v2(ctx: Context, step) -> None:
    # Real local files + configured local model + evidence verification. If the
    # model can't produce verifiable quotes, the capability refuses: that's a
    # skip here (plumbing ran), not a failure.
    left = ctx.workdir / "cr_left.txt"
    right = ctx.workdir / "cr_right.txt"

    def seed():
        left.write_text(
            "Decision : le lancement est reporte au 5 novembre 2026. Action : Kevin prepare le budget."
        )
        right.write_text(
            "Decision : le lancement est reporte au 5 novembre 2026. Action : Sarah revoit le planning."
        )

    def compare():
        result = call(ctx, "compare_documents", str(left), str(right))
        if result.get("error_code") in ("invalid_analysis", "model_error", "read_failed"):
            raise Skipped(
                f"analyse non verifiable par le modele local : {result.get('error_code')}"
            )
        expect(result.get("ok") is True, f"compare -> {result.get('error_code')}")
        expect(isinstance(result.get("items"), list), "items manquant")

    def extract():
        result = call(ctx, "extract_document_actions", str(left))
        if result.get("error_code") in ("invalid_analysis", "model_error", "read_failed"):
            raise Skipped(
                f"extraction non verifiable par le modele local : {result.get('error_code')}"
            )
        expect(result.get("ok") is True, f"extract -> {result.get('error_code')}")
        expect(isinstance(result.get("items"), list), "items manquant")

    step("documents (amorce)", seed, critical=True)
    step("compare_documents (modele local)", compare)
    step("extract_document_actions (modele local)", extract)


def group_usage(ctx: Context, step) -> None:
    # Reads the user's own local Claude Code transcripts; nothing is written.
    def overview():
        result = call_ok(ctx, "token_usage", "7d")
        expect("output" in result and "total_tokens" in result, "token_usage sans champs de tokens")

    def by_model():
        result = call_ok(ctx, "token_usage_by_model", "30d")
        expect(isinstance(result.get("models"), list), "token_usage_by_model sans liste models")

    def trend():
        result = call_ok(ctx, "token_usage_trend", 14)
        expect(isinstance(result.get("series"), list), "token_usage_trend sans serie")

    step("token_usage 7d", overview)
    step("token_usage_by_model 30d", by_model)
    step("token_usage_trend 14j", trend)


def group_metrics(ctx: Context, step) -> None:
    def snapshot():
        result = call_ok(ctx, "system_snapshot")
        expect(isinstance(result.get("cpu"), (int, float)), "system_snapshot sans cpu")
        expect(isinstance(result.get("mem"), (int, float)), "system_snapshot sans mem")

    def top():
        result = call_ok(ctx, "top_processes", "memory", 5)
        expect(
            isinstance(result.get("processes"), list) and result["processes"],
            "top_processes sans processus",
        )

    def history():
        # The series may be empty if the sampler has not run yet; the tool must
        # still succeed and return a (possibly empty) series.
        result = call_ok(ctx, "system_usage_history", "cpu", "1h")
        expect("series" in result, "system_usage_history sans champ series")

    def anomalies():
        result = call_ok(ctx, "check_anomalies")
        expect(isinstance(result.get("insights"), list), "check_anomalies sans liste insights")

    step("system_snapshot", snapshot)
    step("top_processes memory", top)
    step("system_usage_history cpu 1h", history)
    step("check_anomalies", anomalies)


def group_sessions(ctx: Context, step) -> None:
    # Validate the confirmation gate WITHOUT spawning a real Claude session:
    # prepare, check it requires confirmation, then cancel so nothing runs.
    def prepare_and_cancel():
        prep = call_ok(ctx, "run_claude_task", "dis juste OK")
        expect(
            prep.get("requires_confirmation") is True, "run_claude_task sans requires_confirmation"
        )
        token = prep.get("token")
        expect(bool(token), "run_claude_task sans token")
        cancelled = call_ok(ctx, "cancel_action", token)
        expect(cancelled.get("cancelled") is True, "cancel_action n'a rien annule")

    step("run_claude_task -> confirmation puis annulation (rien lance)", prepare_and_cancel)
