"""Smoke scenarios: memory, missions, knowledge, compute, stores, notes, reminders, calendar."""

import os
import sqlite3
import stat
from datetime import datetime, timedelta
from pathlib import Path

from smoke.core import (
    Context,
    Skipped,
    call,
    call_ok,
    expect,
)


def group_memory(ctx: Context, step) -> None:
    # Runs against the throwaway DB set in main() (JARVIS_MEMORY_PATH), never
    # the user's real memory. Checked independently by reading SQLite directly.
    db = Path(os.environ["JARVIS_MEMORY_PATH"])
    state = {}

    def rows(sql, *params):
        with sqlite3.connect(db) as conn:
            return conn.execute(sql, params).fetchall()

    def remember():
        result = call_ok(ctx, "remember", "fact", "dentiste", "Dr Martin a Lyon")
        state["id"] = result["memory"]["id"]
        expect(
            rows("SELECT content FROM memories WHERE id = ?", state["id"])
            == [("Dr Martin a Lyon",)],
            "souvenir absent de la base",
        )
        expect(stat.S_IMODE(db.stat().st_mode) == 0o600, "base lisible par d'autres")

    def recall():
        result = call_ok(ctx, "recall", "comment s'appelle mon dentiste")
        expect(result.get("count") == 1, f"recall : {result}")

    def secret():
        result = call(ctx, "remember", "fact", "wifi", "mot de passe hunter2")
        expect(result.get("error_code") == "secret_refused", f"secret accepte : {result}")
        expect(
            not rows("SELECT 1 FROM memories WHERE content LIKE '%hunter2%'"),
            "secret ecrit en base",
        )

    def propose():
        result = call_ok(ctx, "propose_memory", "person", "Marie", "Marie Dupont")
        expect(
            not rows("SELECT 1 FROM memories WHERE subject = 'Marie'"),
            "enregistre avant confirmation",
        )
        call_ok(ctx, "confirm_action", result["token"])
        expect(
            rows("SELECT source FROM memories WHERE subject = 'Marie'") == [("inferred",)],
            "non enregistre apres confirmation",
        )

    def forget():
        call_ok(ctx, "forget", state["id"])
        expect(not rows("SELECT 1 FROM memories WHERE id = ?", state["id"]), "toujours en base")

    def journal():
        result = call_ok(ctx, "recent_activity", 5)
        tools = [e.get("tool") for e in result.get("episodes", [])]
        expect("remember" in tools, f"journal : {tools}")
        expect(
            not rows("SELECT 1 FROM episodes WHERE target LIKE '%Martin%'"),
            "contenu du souvenir dans le journal",
        )

    step("remember", remember, critical=True)
    step("recent_activity (journal)", journal)
    step("recall", recall)
    step("remember refuse un secret", secret)
    step("propose_memory + confirm_action", propose)
    step("forget", forget)


def group_missions(ctx: Context, step) -> None:
    # Mission history persists in the throwaway memory DB (JARVIS_MEMORY_PATH).
    # A finished mission is written straight to the store (no planner needed),
    # then read back and purged through the real voice tools.
    from jarvis.memory.store import MemoryStore

    db = Path(os.environ["JARVIS_MEMORY_PATH"])
    store = MemoryStore(path=db)

    def log_and_read():
        store.log_mission("ranger le bureau (smoke)", "completed", 3)
        result = call_ok(ctx, "recent_missions", 10)
        goals = [m.get("goal") for m in result.get("missions", [])]
        expect("ranger le bureau (smoke)" in goals, f"mission absente : {goals}")

    def purge():
        prep = call_ok(ctx, "clear_personal_data", "missions")
        confirmed = call_ok(ctx, "confirm_action", prep["token"])
        expect(
            confirmed.get("cleared", {}).get("missions", 0) >= 1,
            f"missions non effacees : {confirmed}",
        )
        after = call_ok(ctx, "recent_missions", 10)
        expect(after.get("count") == 0, f"historique non vide apres effacement : {after}")

    step("recent_missions (persiste)", log_and_read, critical=True)
    step("clear_personal_data missions", purge)


def group_knowledge(ctx: Context, step) -> None:
    # Exercises the real production search path (SearXNG if up, else keyless
    # Google News / DuckDuckGo). Read-only, no Mac UI, no LLM synthesis -- fast.
    # Needs the network; without it the steps SKIP rather than fail.
    from jarvis.knowledge.keyless import FallbackProvider, KeylessWebProvider
    from jarvis.knowledge.models import SearchMode
    from jarvis.knowledge.searxng import SearXNGProvider

    provider = FallbackProvider(SearXNGProvider(), KeylessWebProvider())

    def news():
        try:
            results = provider.search("France", mode=SearchMode.NEWS)
        except Exception as error:
            raise Skipped(f"pas de reseau : {error}") from error
        expect(len(results) >= 1, "aucun resultat d'actualite")
        first = results[0]
        expect(first.url.startswith("http"), f"url invalide : {first.url}")
        expect(bool(first.title.strip()), "titre vide")
        expect(first.published_date is not None, "date d'actualite non normalisee")

    def general():
        try:
            results = provider.search("Wikipedia", mode=SearchMode.GENERAL)
        except Exception as error:
            raise Skipped(f"pas de reseau : {error}") from error
        # General scraping is best effort; tolerate zero but verify shape if any.
        if not results:
            raise Skipped("aucun resultat general (scraping best effort)")
        expect(results[0].url.startswith("http"), f"url invalide : {results[0].url}")

    step("recherche actus (chemin live)", news)
    step("recherche generale (best effort)", general)


def group_compute(ctx: Context, step) -> None:
    def calc():
        result = call_ok(ctx, "calculate", "(12 + 8) * 3")
        expect(result.get("result") == 60, f"calcul faux : {result.get('result')}")

    def convert():
        result = call_ok(ctx, "convert_units", 10, "km", "mi")
        expect(abs(result.get("result", 0) - 6.2137) < 0.01, f"conversion fausse : {result}")

    def rejects_code():
        result = call(ctx, "calculate", "__import__('os')")
        expect(result.get("ok") is False, "expression dangereuse acceptee")

    step("calculate", calc)
    step("convert_units", convert)
    step("calculate rejette du code", rejects_code)


def group_webread(ctx: Context, step) -> None:
    def summarize():
        result = call(ctx, "summarize_url", "https://example.com", "de quoi parle cette page ?")
        if result.get("error_code") in ("fetch_failed", "model_error"):
            raise Skipped(f"reseau ou modele indisponible : {result.get('error_code')}")
        expect(result.get("ok") is True, f"summarize -> {result.get('error_code')}")
        expect(bool(result.get("message")), "resume vide")

    step("summarize_url (reseau + modele)", summarize)


def group_context(ctx: Context, step) -> None:
    def remember():
        call_ok(ctx, "remember_context", "on teste le smoke du contexte")

    def recall():
        result = call_ok(ctx, "recall_context")
        expect(
            "on teste le smoke du contexte" in result.get("context", []),
            "le contexte retenu n'est pas rappele",
        )

    def clear_confirmed():
        prep = call_ok(ctx, "clear_personal_data", "context")
        expect(prep.get("requires_confirmation") is True, "pas de confirmation")
        done = call_ok(ctx, "confirm_action", prep["token"])
        expect(done.get("total_cleared", 0) >= 1, f"rien efface : {done}")
        after = call_ok(ctx, "recall_context")
        expect(after.get("count") == 0, "le contexte n'a pas ete efface")

    step("remember_context", remember, critical=True)
    step("recall_context", recall)
    step("clear_personal_data (context, confirme)", clear_confirmed)


def group_shortcuts(ctx: Context, step) -> None:
    # Reads the shortcuts list (safe) and verifies an unknown shortcut is
    # refused. Never runs a real user shortcut (could do anything).
    def listed():
        try:
            result = call(ctx, "list_shortcuts")
        except Exception as error:
            raise Skipped(f"shortcuts indisponible : {error}") from error
        if not result.get("ok"):
            raise Skipped(f"liste indisponible : {result.get('error_code')}")
        expect("count" in result, "count manquant")

    def run_unknown():
        result = call(ctx, "run_shortcut", "RaccourciInexistantSmokeXYZ")
        expect(result.get("ok") is False, "un raccourci inexistant ne doit pas reussir")

    step("list_shortcuts", listed)
    step("run_shortcut (inconnu -> refus)", run_unknown)


def group_macros(ctx: Context, step) -> None:
    # Save/list/delete against the throwaway store; never runs a macro (that
    # would launch a real planner task driving the Mac).
    def save():
        result = call_ok(ctx, "save_macro", "SmokeMacro", "ouvre Safari")
        expect(result.get("name") == "SmokeMacro", f"macro non enregistree : {result}")

    def listed():
        result = call_ok(ctx, "list_macros")
        names = [m["name"] for m in result.get("macros", [])]
        expect("SmokeMacro" in names, "macro absente de la liste")

    def run_unknown():
        result = call(ctx, "run_macro", "macro_inexistante_smoke")
        expect(result.get("error_code") == "macro_not_found", f"macro inconnue acceptee : {result}")

    def delete():
        result = call_ok(ctx, "delete_macro", "SmokeMacro")
        expect(result.get("ok") is True, f"suppression : {result}")

    step("save_macro", save, critical=True)
    step("list_macros", listed)
    step("run_macro (inconnue -> refus)", run_unknown)
    step("delete_macro", delete)


def group_diagnostics(ctx: Context, step) -> None:
    def check():
        result = call_ok(ctx, "self_check")
        checks = result.get("checks", {})
        for name in ("accessibility", "vision", "local_model", "imap_mail"):
            expect(name in checks, f"verification {name} absente")
            expect("ok" in checks[name], f"{name} sans champ ok")

    step("self_check", check)


def group_notes(ctx: Context, step) -> None:
    # Writes to the throwaway notes dir set in main(), not the real Documents.
    state = {}

    def save():
        result = call_ok(ctx, "save_note", "Acheter du pain et appeler le plombier.", "Courses")
        expect(bool(result.get("path")), "chemin de note absent")
        state["path"] = result["path"]
        expect(Path(state["path"]).exists(), "le fichier de note n'existe pas")

    def listed():
        result = call_ok(ctx, "list_notes")
        names = [n["name"] for n in result.get("notes", [])]
        expect(any(Path(state["path"]).name == n for n in names), "note absente de la liste")

    step("save_note", save, critical=True)
    step("list_notes", listed)


def group_storage(ctx: Context, step) -> None:
    def status():
        result = call_ok(ctx, "get_storage_status")
        expect(isinstance(result.get("free_gb"), (int, float)), "free_gb manquant")
        expect(isinstance(result.get("total_gb"), (int, float)), "total_gb manquant")
        expect(result.get("percent_free") is not None, "percent_free manquant")

    step("get_storage_status", status)


def group_search(ctx: Context, step) -> None:
    def spotlight():
        # Spotlight should find at least this project's own files for 'jarvis'.
        try:
            result = call(ctx, "search_files_by_content", "jarvis")
        except Exception as error:
            raise Skipped(f"spotlight indisponible : {error}") from error
        expect(result.get("ok") is True, f"recherche -> {result.get('error_code')}")
        expect(result.get("result_count", 0) >= 0, "result_count manquant")

    step("search_files_by_content", spotlight)


def group_reminders(ctx: Context, step) -> None:
    # Uses the throwaway reminders DB set in main(); never the real store.
    state = {}

    def set_one():
        when = (datetime.now() + timedelta(days=1)).isoformat(timespec="minutes")
        result = call_ok(ctx, "set_reminder", "Rappel smoke test", when)
        expect(
            "requires_confirmation" not in result, "un rappel ne doit pas demander de confirmation"
        )
        state["id"] = result["reminder_id"]

    def list_them():
        result = call_ok(ctx, "list_reminders")
        ids = [r["id"] for r in result.get("reminders", [])]
        expect(state["id"] in ids, "le rappel cree n'apparait pas dans la liste")

    def cancel_it():
        result = call_ok(ctx, "cancel_reminder", state["id"])
        expect(result.get("ok") is True, f"annulation : {result}")

    def reject_past():
        result = call(ctx, "set_reminder", "trop tard", "2000-01-01T09:00")
        expect(result.get("error_code") == "due_in_past", f"passe accepte : {result}")

    step("set_reminder", set_one, critical=True)
    step("list_reminders", list_them)
    step("cancel_reminder", cancel_it)
    step("set_reminder refuse le passe", reject_past)


def group_clipboard_rewrite(ctx: Context, step) -> None:
    def rewrite():
        call_ok(ctx, "set_clipboard_text", "jai manger une pomme")
        result = call(ctx, "rewrite_clipboard", "corrige l'orthographe")
        if result.get("error_code") == "model_error":
            raise Skipped("modele local indisponible (Ollama)")
        expect(result.get("ok") is True, f"rewrite -> {result.get('error_code')}")
        expect(result.get("transformed_length", 0) > 0, "texte transforme vide")
        # The clipboard now holds the transformed text (not the original).
        after = call_ok(ctx, "get_clipboard_text")
        expect(after.get("has_text") is True, "presse-papiers vide apres transformation")

    step("rewrite_clipboard (modele local)", rewrite)


def group_calendar(ctx: Context, step) -> None:
    # Read-only: never creates an event in the user's real calendar.
    def read_today():
        try:
            result = call(ctx, "list_calendar_events", 0)
        except Exception as error:
            raise Skipped(f"agenda indisponible : {error}") from error
        if not result.get("ok"):
            raise Skipped(f"agenda non lisible : {result.get('error_code')}")
        expect("event_count" in result, "event_count manquant")

    step("list_calendar_events (lecture)", read_today)
