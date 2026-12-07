"""Smoke test of real Jarvis commands on this Mac.

Calls the exact tools exposed to Gemini Live (create_live_tools), on the real
system, then checks the outcome with an observation that does not go through
Jarvis (osascript, pbpaste, lsappinfo, filesystem). Every scenario restores
the state it touched (volume, clipboard, mouse, apps, files).

Nothing outward is ever sent: the messaging scenario only prepares a send and
cancels it.

Usage:
    PYTHONPATH=src .venv/bin/python scripts/smoke_test.py
    PYTHONPATH=src .venv/bin/python scripts/smoke_test.py --group volume --group files
    PYTHONPATH=src .venv/bin/python scripts/smoke_test.py --list
    JARVIS_PLANNER_BACKEND=gemini PYTHONPATH=src .venv/bin/python scripts/smoke_test.py --group tasks

The tasks group (real goals given to the planner) only runs when named.
"""

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

# The scenarios live in scripts/smoke/; make them importable both when this
# file runs as a script and when tests import it as scripts.smoke_test.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from smoke.core import (  # noqa: E402
    REQUIRES,
    CheckFailed,
    Context,
    Skipped,
    StepResult,
    permissions,
)
from smoke.groups_apps import (  # noqa: E402
    group_messaging,
    group_safari,
    group_telegram,
    group_textedit,
    group_whatsapp,
)
from smoke.groups_assistant import (  # noqa: E402
    group_calendar,
    group_clipboard_rewrite,
    group_compute,
    group_context,
    group_diagnostics,
    group_knowledge,
    group_macros,
    group_memory,
    group_missions,
    group_notes,
    group_reminders,
    group_search,
    group_shortcuts,
    group_storage,
    group_webread,
)
from smoke.groups_daily import (  # noqa: E402
    group_briefing,
    group_checklists,
    group_document,
    group_document_v2,
    group_mail,
    group_metrics,
    group_notes_v2,
    group_planning,
    group_privacy,
    group_scheduled,
    group_sessions,
    group_timers,
    group_usage,
    group_vision_click,
)
from smoke.groups_system import (  # noqa: E402
    group_apps,
    group_clipboard,
    group_files,
    group_mouse,
    group_safe_mode,
    group_screenshot,
    group_system,
    group_volume,
)
from smoke.groups_tasks import (  # noqa: E402
    group_tasks,
)

GROUPS = {
    "system": group_system,
    "usage": group_usage,
    "metrics": group_metrics,
    "sessions": group_sessions,
    "volume": group_volume,
    "safe_mode": group_safe_mode,
    "clipboard": group_clipboard,
    "files": group_files,
    "mouse": group_mouse,
    "screenshot": group_screenshot,
    "apps": group_apps,
    "textedit": group_textedit,
    "safari": group_safari,
    "messaging": group_messaging,
    "whatsapp": group_whatsapp,
    "telegram": group_telegram,
    "memory": group_memory,
    "missions": group_missions,
    "knowledge": group_knowledge,
    "compute": group_compute,
    "webread": group_webread,
    "context": group_context,
    "shortcuts": group_shortcuts,
    "macros": group_macros,
    "diagnostics": group_diagnostics,
    "notes": group_notes,
    "storage": group_storage,
    "search": group_search,
    "reminders": group_reminders,
    "clipboard_rewrite": group_clipboard_rewrite,
    "calendar": group_calendar,
    "mail": group_mail,
    "document": group_document,
    "briefing": group_briefing,
    "vision_click": group_vision_click,
    "scheduled": group_scheduled,
    "privacy": group_privacy,
    "timers": group_timers,
    "checklists": group_checklists,
    "planning": group_planning,
    "notes_v2": group_notes_v2,
    "document_v2": group_document_v2,
    "tasks": group_tasks,
}


# Slow (about a minute per task) and driven by a model: run only when named.
ON_DEMAND = {"tasks"}


# --- runner -----------------------------------------------------------------


def run_group(ctx: Context, name: str) -> None:
    blocked: list[str] = []

    def step(step_name: str, fn, critical: bool = False) -> None:
        """Run one check. A failed critical step skips the rest of the group,
        so later steps never act on a state that was not reached (e.g. typing
        while the wrong app is frontmost)."""
        started = time.monotonic()
        try:
            if blocked:
                raise Skipped(f"etape prealable echouee : {blocked[0]}")
            fn()
            status, detail = "pass", ""
        except Skipped as skip:
            status, detail = "skip", str(skip)
        except CheckFailed as failure:
            status, detail = "fail", str(failure)
        except Exception as error:
            status, detail = "fail", f"{type(error).__name__}: {error}"
        if status == "fail" and critical:
            blocked.append(step_name)
        result = StepResult(
            name, step_name, status, detail, int((time.monotonic() - started) * 1000)
        )
        ctx.results.append(result)
        mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}[status]
        line = f"  [{mark}] {step_name} ({result.duration_ms} ms)"
        print(line + (f"\n         {detail}" if detail else ""), flush=True)

    print(f"\n== {name}", flush=True)
    missing = [p for p in REQUIRES.get(name, ()) if not ctx.perms.get(p)]
    if missing:
        step(
            "(groupe)",
            lambda: (_ for _ in ()).throw(Skipped(f"prerequis manquant(s) : {', '.join(missing)}")),
        )
        return
    if "screen_unlocked" in REQUIRES.get(name, ()):
        unload_local_models()
    try:
        GROUPS[name](ctx, step)
    except Exception as error:
        failure = error
        step("(setup)", lambda: (_ for _ in ()).throw(failure))


def unload_local_models() -> None:
    """Free the RAM held by Ollama models loaded by earlier groups.

    On an 8 GB Mac a resident ~3 GB model pushes the system into swap, and
    System Events / osascript calls then blow past Jarvis' 10 s timeouts, so UI
    groups failed for an environmental reason. Best effort: no Ollama, no-op.
    """
    import urllib.parse
    import urllib.request

    base = os.environ.get("OLLAMA_HOST", "").strip().rstrip("/") or "localhost:11434"
    # Ollama documents OLLAMA_HOST as host[:port], usually without a scheme.
    if "://" not in base:
        base = f"http://{base}"
    parts = urllib.parse.urlsplit(base)
    if parts.scheme == "http" and not parts.port:
        base = f"{base}:11434"
    try:
        with urllib.request.urlopen(f"{base}/api/ps", timeout=2) as response:
            loaded = [m["name"] for m in json.load(response).get("models", [])]
        for model in loaded:
            request = urllib.request.Request(
                f"{base}/api/generate",
                data=json.dumps({"model": model, "keep_alive": 0}).encode(),
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(request, timeout=10).close()
        if loaded:
            time.sleep(2)  # let macOS reclaim the pages before driving the UI
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--group",
        action="append",
        choices=sorted(GROUPS),
        help="groupe a lancer (repetable) ; defaut : tous sauf ceux sur demande",
    )
    parser.add_argument(
        "--skip-group",
        action="append",
        default=[],
        choices=sorted(GROUPS),
        help="groupe a ne pas lancer (repetable)",
    )
    parser.add_argument("--list", action="store_true", help="liste les groupes")
    parser.add_argument("--json", type=Path, help="ecrit le rapport JSON ici")
    parser.add_argument(
        "--keep", action="store_true", help="garde le dossier de travail (captures, fichiers)"
    )
    parser.add_argument("--yes", action="store_true", help="pas de compte a rebours")
    args = parser.parse_args()

    if args.list:
        for name in GROUPS:
            print(name + (" (sur demande : --group " + name + ")" if name in ON_DEMAND else ""))
        return 0

    groups = args.group or [name for name in GROUPS if name not in ON_DEMAND]
    groups = [name for name in groups if name not in args.skip_group]

    # Must be inside $HOME (FilesCapability refuses anything outside).
    workdir = Path.home() / f"jarvis-smoke-{time.strftime('%Y%m%d-%H%M%S')}"
    workdir.mkdir()
    # Never touch the user's real long-term memory or scheduled stores.
    os.environ["JARVIS_MEMORY_PATH"] = str(workdir / "memory.db")
    os.environ["JARVIS_SCHEDULE_PATH"] = str(workdir / "scheduled.db")
    os.environ["JARVIS_REMINDERS_PATH"] = str(workdir / "reminders.db")
    os.environ["JARVIS_NOTES_DIR"] = str(workdir / "notes")
    os.environ["JARVIS_MACROS_PATH"] = str(workdir / "macros.db")
    os.environ["JARVIS_CONTEXT_PATH"] = str(workdir / "context.db")
    os.environ["JARVIS_CHECKLISTS_PATH"] = str(workdir / "checklists.db")

    from jarvis.live.registry import create_live_registry

    registry = create_live_registry()
    tools = {tool.info.name: tool for tool in registry.livekit_tools()}
    ctx = Context(tools=tools, workdir=workdir, perms=permissions(), registry=registry)
    print(
        "Permissions : " + ", ".join(f"{k}={'oui' if v else 'NON'}" for k, v in ctx.perms.items())
    )

    if not args.yes and any(g in groups for g in ("textedit", "safari", "mouse", "apps")):
        print("Ce test pilote clavier, souris et apps. Ne touche pas au Mac.")
        for remaining in (3, 2, 1):
            print(f"  depart dans {remaining}...", flush=True)
            time.sleep(1)

    try:
        for name in groups:
            run_group(ctx, name)
    finally:
        if args.keep:
            print(f"\nDossier de travail conserve : {workdir}")
        else:
            shutil.rmtree(workdir, ignore_errors=True)

    counts = {s: sum(r.status == s for r in ctx.results) for s in ("pass", "fail", "skip")}
    print(f"\n{counts['pass']} ok, {counts['fail']} echec(s), {counts['skip']} ignore(s)")

    if args.json:
        args.json.write_text(
            json.dumps([r.__dict__ for r in ctx.results], ensure_ascii=False, indent=2)
        )

    return 1 if counts["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
