"""Bounded, explicit projections of tool results for the desktop (no raw payloads)."""

LABELS = {
    "start_timer": "Minuteur",
    "list_timers": "Minuteurs",
    "cancel_timer": "Minuteur",
    "timer_finished": "Minuteur terminé",
    "search_notes": "Recherche de notes",
    "read_note": "Lecture de note",
    "append_note": "Ajout à une note",
    "manage_checklist": "Checklist",
    "find_free_slots": "Disponibilités",
    "calendar_conflicts": "Conflits d’agenda",
    "compare_documents": "Comparaison de documents",
    "extract_document_actions": "Extraction du document",
    "pause_task": "Pause de mission",
    "resume_task": "Reprise de mission",
    "open_app": "Application",
    "close_app": "Application",
    "focus_window": "Fenêtre",
    "open_file": "Fichier",
    "open_folder": "Dossier",
    "list_files": "Fichiers",
    "find_files": "Recherche de fichiers",
    "move_file": "Déplacement",
    "rename_file": "Renommage",
    "search_the_web": "Recherche web",
    "web_answer": "Recherche web",
    "summarize_url": "Page web",
    "set_reminder": "Rappel",
    "list_reminders": "Rappels",
    "cancel_reminder": "Rappel",
    "list_calendar_events": "Agenda",
    "create_calendar_event": "Agenda",
    "list_unread_emails": "Mails",
    "summarize_unread_emails": "Résumé des mails",
    "schedule_message": "Message planifié",
    "prepare_send_message": "Message",
    "confirm_action": "Confirmation",
    "cancel_action": "Annulation",
    "run_task": "Tâche",
    "task_status": "Tâche",
    "cancel_task": "Tâche",
    "remember_context": "Mémoire",
    "recall": "Mémoire",
    "recent_activity": "Activité",
    "recent_missions": "Missions",
    "capture_screen": "Capture d’écran",
    "ask_about_screen": "Analyse d’écran",
    "describe_screen": "Analyse d’écran",
    "describe_camera": "Regard caméra",
    "capture_window": "Capture de fenêtre",
    "capture_region": "Capture de zone",
    "get_volume": "Volume",
    "set_volume": "Volume",
    "browse_open_url": "Navigateur",
    "enable_safe_mode": "Mode sécurité",
    "disable_safe_mode": "Mode sécurité",
}
STATUS_TEXT = {
    "running": "En cours",
    "received": "Résultat reçu",
    "verified": "État vérifié",
    "confirmation": "Accord vocal attendu",
    "error": "L’outil signale un problème",
    "cancelled": "Annulée",
    "unknown": "Résultat indisponible",
}
TASK_TEXT = {
    "queued": "En attente de ressources",
    "paused": "Mission en pause",
    "waiting_dependency": "Attend la mission precedente",
    "blocked": "Suite non lancee",
    "running": "Tâche en cours",
    "cancelling": "Annulation demandée",
    "completed": "Tâche terminée",
    "cancelled": "Tâche annulée",
    "needs_confirmation": "Action préparée · accord vocal requis",
    "needs_clarification": "Précision vocale attendue",
    "failed": "Tâche en échec",
    "budget_exceeded": "Limite de la tâche atteinte",
    "unknown": "Résultat indisponible",
}
STEP_KINDS = {
    "received": "done",
    "verified": "done",
    "error": "error",
    "running": "running",
    "confirmation": "waiting",
}


def count_label(count, singular, plural=None):
    """« 1 carte », « 2 cartes » : French agreement, zero and one stay singular."""
    return f"{count} {singular if count < 2 else plural or singular + 's'}"


def shorten(value, limit=150):
    """One-paragraph excerpt cut at the last whole word, with an ellipsis when cut."""
    value = " ".join(str(value or "").split())
    if len(value) <= limit:
        return value
    cut = value[: limit + 1]
    head = cut[: cut.rfind(" ")] if " " in cut[limit // 2 :] else value[:limit]
    return head.rstrip(" ,;:.·-–—«(") + "…"


def step_kind(status):
    """Visual family of a step marker: done, error, running, waiting or idle."""
    return STEP_KINDS.get(status, "idle")


def mission_progress(task):
    """Short position in a mission. The planner reveals steps once executed, so no total is known."""
    done = task.get("step_count", 0)
    running = task.get("status") in {"running", "cancelling"}
    if running and task.get("max_steps"):
        # Budget visible: a mission that loops shows it is burning its steps or time.
        step = done + 1 if task.get("current") else done
        return f"Étape {step}/{task['max_steps']} · {task.get('elapsed_seconds', 0)} s sur {task.get('max_seconds', 0)}"
    if running and task.get("current"):
        return f"Étape {done + 1} en cours"
    return count_label(done, "étape traitée", "étapes traitées")


def mission_timeline(task, limit=None):
    """Rows of the step timeline: the last executed steps, then the step under way or awaited."""
    steps = task.get("steps", [])
    rows = [
        {
            "label": step["label"],
            "status": step["status"],
            "kind": step_kind(step["status"]),
            "text": step["label"] + " · " + STATUS_TEXT.get(step["status"], "Résultat reçu"),
        }
        for step in (steps[-limit:] if limit else steps)
    ]
    status = task.get("status")
    if status in {"running", "cancelling"}:
        current = task.get("current", "")
        if current or status == "running":
            rows.append(
                {
                    "label": current,
                    "status": "running",
                    "kind": "running",
                    "text": "En cours · " + current if current else "Jarvis prépare la suite…",
                }
            )
    elif status in {"queued", "waiting_dependency", "paused"}:
        rows.append({"label": "", "status": status, "kind": "idle", "text": TASK_TEXT[status]})
    elif status in {"needs_confirmation", "needs_clarification"}:
        rows.append({"label": "", "status": status, "kind": "waiting", "text": TASK_TEXT[status]})
    return rows


# Things to say, shown on the idle assistant. Each needs at most one macOS
# permission (an onboarding key); None means it works without any.
SUGGESTIONS = (
    ("calendar", "Quel est mon agenda demain ?"),
    (None, "Cherche la météo du week-end"),
    (None, "Lance un minuteur de dix minutes"),
    ("reminders", "Rappelle-moi d’appeler Léa à 18 h"),
    ("screen_recording", "Décris ce que tu vois à l’écran"),
    (None, "Baisse le volume"),
    ("automation", "Ouvre Notes"),
    (None, "Retrouve ma note sur le budget"),
    ("accessibility", "Mets Safari au premier plan"),
)


def suggestions(snapshot=None, tick=0, count=3):
    """`count` example requests for rotation step `tick`, skipping refused permissions.

    snapshot maps a permission key to True, False or None (unknown, asked at
    first use); only an explicit refusal hides an example.
    """
    snapshot = snapshot or {}
    usable = [
        phrase
        for permission, phrase in SUGGESTIONS
        if permission is None or snapshot.get(permission) is not False
    ]
    start = (tick * count) % len(usable)
    return [usable[(start + offset) % len(usable)] for offset in range(min(count, len(usable)))]


SCREEN_TOOLS = frozenset(
    {"describe_screen", "ask_about_screen", "capture_screen", "capture_window", "capture_region"}
)
MISSION_GUIDANCE = {
    "paused": "Mission en attente mise en pause. Demandez vocalement sa reprise pour la remettre en file.",
    "waiting_dependency": "Attend la fin de la mission precedente, sans reserver le bureau.",
    "blocked": "La mission precedente n’a pas termine avec le statut completed. Cette suite n’a execute aucune action.",
    "queued": "Cette mission attend une place ou la libération du bureau. Aucune action n’a encore été lancée.",
    "running": "Jarvis traite votre objectif. Les étapes apparaissent après leur exécution.",
    "cancelling": "Annulation demandée. L’action déjà lancée peut encore se terminer.",
    "completed": "Le planificateur a terminé. Consultez les états des étapes pour vérifier les effets confirmés.",
    "needs_confirmation": "Le planificateur a préparé une action. Sa confirmation vocale et son résultat se suivent dans Activité.",
    "needs_clarification": "Répondez vocalement à la question de Jarvis pour préciser la suite.",
    "failed": "La mission n’a pas abouti. Certaines étapes peuvent néanmoins avoir été exécutées.",
    "budget_exceeded": "La limite d’exécution est atteinte. Vérifiez les étapes avant une nouvelle demande.",
    "cancelled": "La mission est arrêtée. Les actions déjà effectuées ne sont pas annulées.",
    "unknown": "Résultat final indisponible. Vérifiez les effets avant de redemander cette mission.",
}


# Re-exported last: the split module imports names defined above.
from jarvis.desktop.presentation_cards import (  # noqa: E402
    card_text as card_text,
    date_text as date_text,
    plain as plain,
    project_activity as project_activity,
    project_card as project_card,
    project_pending as project_pending,
    project_task as project_task,
    result_dict as result_dict,
    safe_url as safe_url,
)
