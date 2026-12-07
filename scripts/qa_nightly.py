"""Nightly real-machine qualification of Jarvis on this Mac.

Runs scripts/smoke_test.py (the real tools, checked by independent
observations), aggregates success rate and p50/p95 latency per group, compares
with the previous night and keeps a dated history:

    ~/Library/Application Support/Jarvis/qa-nightly/
        reports/AAAA-MM-JJ.json   one report per day (30 kept)
        latest.json, latest.md    the last run, for a person or a dashboard

Usage:
    PYTHONPATH=src .venv/bin/python scripts/qa_nightly.py run [--repeat 3] [--group volume ...]
    .venv/bin/python scripts/qa_nightly.py install [--hour 3 --minute 0]
    .venv/bin/python scripts/qa_nightly.py uninstall
    .venv/bin/python scripts/qa_nightly.py show

Groups that drive the keyboard, the mouse or apps only run when nobody has
touched the Mac for ten minutes (--ui auto, the default): the recipe never takes
the controls from someone at work. Skipped or locked-out groups are reported as
not covered; they are never counted as passed. Exit code 1 on any failure or
regression, so a scheduler or CI runner can alert.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nightly import launchd  # noqa: E402
from nightly.idle import UI_GROUPS, idle_seconds, ui_allowed  # noqa: E402
from nightly.report import Report, regressions, render_markdown, summarize  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SMOKE = REPO / "scripts" / "smoke_test.py"
DEFAULT_OUT = Path.home() / "Library" / "Application Support" / "Jarvis" / "qa-nightly"
KEEP_REPORTS = 30
RUN_TIMEOUT_SECONDS = 45 * 60

Step = dict[str, Any]
Runner = Callable[[Sequence[str], Sequence[str]], list[Step]]


def smoke_runner(groups: Sequence[str], skipped: Sequence[str] = ()) -> list[Step]:
    """Run the smoke test once in a subprocess; a crash becomes one failed step."""
    with tempfile.TemporaryDirectory(prefix="jarvis-qa-") as directory:
        report = Path(directory) / "smoke.json"
        command = [sys.executable, str(SMOKE), "--yes", "--json", str(report)]
        for group in groups:
            command += ["--group", group]
        for group in skipped:
            command += ["--skip-group", group]
        env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
        try:
            proc = subprocess.run(
                command, cwd=REPO, env=env, capture_output=True, text=True,
                timeout=RUN_TIMEOUT_SECONDS,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return [_crash(f"délai de {RUN_TIMEOUT_SECONDS // 60} min dépassé")]
        if not report.exists():
            tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["sans sortie"]
            return [_crash(f"code {proc.returncode} : {tail[0][:200]}")]
        steps = json.loads(report.read_text())
        return [dict(step) for step in steps if isinstance(step, dict)]


def _crash(detail: str) -> Step:
    return {"group": "(recette)", "name": "lancement", "status": "fail", "detail": detail}


def collect(
    runner: Runner, groups: Sequence[str], repeat: int, skipped: Sequence[str] = ()
) -> list[list[Step]]:
    """Run the smoke test `repeat` times; skipped groups appear as not covered."""
    if repeat < 1:
        raise ValueError("--repeat doit valoir au moins 1.")
    wanted = [group for group in skipped if not groups or group in groups]
    kept = [group for group in groups if group not in wanted]
    if groups and not kept:
        return [[_not_covered(group) for group in wanted] for _ in range(repeat)]
    return [runner(kept, wanted) + [_not_covered(group) for group in wanted] for _ in range(repeat)]


def _not_covered(group: str) -> Step:
    detail = "Mac en cours d'utilisation : groupe qui pilote clavier, souris ou apps non lancé"
    return {"group": group, "name": "(groupe)", "status": "skip", "detail": detail}


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


def save(out: Path, report: Report, found: Sequence[str], keep: int = KEEP_REPORTS) -> Path:
    """Write the dated report plus latest.json/latest.md; prune the oldest reports."""
    reports = out / "reports"
    dated = reports / f"{report['date']}.json"
    payload = json.dumps({**report, "regressions": list(found)}, ensure_ascii=False, indent=2)
    _write_atomic(dated, payload)
    _write_atomic(out / "latest.json", payload)
    _write_atomic(out / "latest.md", render_markdown(report, found))
    for old in sorted(reports.glob("*.json"))[:-keep]:
        old.unlink(missing_ok=True)
    return dated


def previous_report(out: Path, today: str) -> dict[str, Any] | None:
    """Most recent report from an earlier day (a same-day rerun compares to the day before)."""
    earlier = [p for p in sorted((out / "reports").glob("*.json")) if p.stem < today]
    return _read_json(earlier[-1]) if earlier else None


def notify(title: str, message: str) -> None:
    """Best-effort macOS notification; silent elsewhere."""
    if sys.platform != "darwin":
        return
    script = f"display notification {json.dumps(message)} with title {json.dumps(title)}"
    subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10, check=False)


def run(
    args: argparse.Namespace,
    runner: Runner = smoke_runner,
    today: str | None = None,
    idle: Callable[[], float | None] = idle_seconds,
) -> int:
    day = today or date.today().isoformat()
    out = Path(args.out)
    skipped = () if ui_allowed(args.ui, idle()) else UI_GROUPS
    report = summarize(collect(runner, args.group or [], args.repeat, skipped), day)
    found = regressions(previous_report(out, day), report)
    save(out, report, found)
    print(render_markdown(report, found))
    failed = report["totals"]["failed"]
    if failed or found:
        notify("Recette Jarvis", f"{failed} échec(s), {len(found)} régression(s). Voir latest.md.")
        return 1
    return 0


def install(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    plist = launchd.agent_path(Path.home())
    plist.parent.mkdir(parents=True, exist_ok=True)
    data = launchd.build_plist(
        python=sys.executable, script=Path(__file__).resolve(), repo=REPO, out_dir=out,
        hour=args.hour, minute=args.minute,
    )  # fmt: skip
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", domain, str(plist)], capture_output=True, check=False)
    plist.write_bytes(data)
    subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)
    print(f"Recette planifiée chaque jour à {args.hour:02d}:{args.minute:02d}. Rapports : {out}")
    return 0


def uninstall(_: argparse.Namespace) -> int:
    plist = launchd.agent_path(Path.home())
    if plist.exists():
        subprocess.run(
            ["launchctl", "bootout", f"gui/{os.getuid()}", str(plist)],
            capture_output=True, check=False,
        )  # fmt: skip
        plist.unlink()
    print("Recette nocturne désinstallée.")
    return 0


def show(args: argparse.Namespace) -> int:
    latest = Path(args.out) / "latest.md"
    print(latest.read_text() if latest.exists() else "Aucune recette encore enregistrée.")
    return 0


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="dossier des rapports")
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="lance la recette maintenant")
    run_parser.add_argument("--repeat", type=int, default=1, help="nombre de passages")
    run_parser.add_argument("--group", action="append", help="groupe à lancer (répétable)")
    run_parser.add_argument(
        "--ui",
        choices=("auto", "always", "never"),
        default="auto",
        help="groupes qui pilotent le Mac : auto = seulement si personne ne l'utilise",
    )
    install_parser = sub.add_parser("install", help="planifie la recette chaque jour")
    install_parser.add_argument("--hour", type=int, default=3)
    install_parser.add_argument("--minute", type=int, default=0)
    sub.add_parser("uninstall", help="retire la planification")
    sub.add_parser("show", help="affiche le dernier rapport")
    for name in ("run", "install", "uninstall", "show"):
        sub.choices[name].add_argument(
            "--out", default=argparse.SUPPRESS, help="dossier des rapports"
        )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    handlers: dict[str, Callable[[argparse.Namespace], int]] = {
        "run": run, "install": install, "uninstall": uninstall, "show": show,
    }  # fmt: skip
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
