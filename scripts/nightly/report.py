"""Turn smoke-test step results into a nightly report, compare runs, render Markdown.

Pure functions only: no subprocess, no clock, no filesystem. A step counts toward
the success rate only when it ran (pass or fail); a skipped step means the
precondition was missing (permission, locked screen, service down) and is
reported as "not covered", never as a success.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, TypedDict

# A group regresses when its success rate drops by more than this many points,
# or when its p95 latency grows by more than this factor (and by at least
# LATENCY_FLOOR_MS, so 40 ms -> 70 ms noise is not flagged).
RATE_DROP_POINTS = 0.0
LATENCY_FACTOR = 1.5
LATENCY_FLOOR_MS = 500


class GroupStats(TypedDict):
    passed: int
    failed: int
    skipped: int
    success_rate: float | None
    p50_ms: int | None
    p95_ms: int | None
    failures: list[str]


class Report(TypedDict):
    date: str
    runs: int
    groups: dict[str, GroupStats]
    totals: GroupStats


def percentile(values: Sequence[int], fraction: float) -> int | None:
    """Nearest-rank percentile (fraction in [0, 1]); None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(fraction * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def _stats(steps: Sequence[Mapping[str, Any]]) -> GroupStats:
    ran = [s for s in steps if s.get("status") in ("pass", "fail")]
    passed = sum(1 for s in ran if s["status"] == "pass")
    failed = len(ran) - passed
    durations = [int(s.get("duration_ms", 0)) for s in ran]
    failures = sorted(
        {
            f"{s.get('name', '?')}: {s.get('detail', '')}".strip()
            for s in ran
            if s["status"] == "fail"
        }
    )
    return {
        "passed": passed,
        "failed": failed,
        "skipped": sum(1 for s in steps if s.get("status") == "skip"),
        "success_rate": round(passed / len(ran), 4) if ran else None,
        "p50_ms": percentile(durations, 0.5),
        "p95_ms": percentile(durations, 0.95),
        "failures": failures[:10],
    }


def summarize(runs: Iterable[Sequence[Mapping[str, Any]]], date: str) -> Report:
    """Aggregate one or more smoke runs (lists of StepResult dicts) by group."""
    all_runs = [list(run) for run in runs]
    steps = [step for run in all_runs for step in run]
    by_group: dict[str, list[Mapping[str, Any]]] = {}
    for step in steps:
        by_group.setdefault(str(step.get("group", "?")), []).append(step)
    return {
        "date": date,
        "runs": len(all_runs),
        "groups": {name: _stats(items) for name, items in sorted(by_group.items())},
        "totals": _stats(steps),
    }


def regressions(previous: Mapping[str, Any] | None, current: Report) -> list[str]:
    """Human-readable regressions of `current` against `previous` (same groups only)."""
    if not previous:
        return []
    found: list[str] = []
    before_groups = previous.get("groups", {})
    for name, now in current["groups"].items():
        before = before_groups.get(name)
        if not before:
            continue
        old_rate, new_rate = before.get("success_rate"), now["success_rate"]
        if old_rate is not None and new_rate is not None and new_rate < old_rate - RATE_DROP_POINTS:
            found.append(f"{name} : réussite {old_rate:.0%} → {new_rate:.0%}")
        old_p95, new_p95 = before.get("p95_ms"), now["p95_ms"]
        if (
            old_p95
            and new_p95 is not None
            and new_p95 > old_p95 * LATENCY_FACTOR
            and new_p95 - old_p95 >= LATENCY_FLOOR_MS
        ):
            found.append(f"{name} : p95 {old_p95} ms → {new_p95} ms")
        if old_rate is not None and new_rate is None:
            found.append(f"{name} : plus couvert (toutes les étapes ignorées)")
    return found


def _rate(value: float | None) -> str:
    return "—" if value is None else f"{value:.0%}"


def _ms(value: int | None) -> str:
    return "—" if value is None else f"{value} ms"


def render_markdown(report: Report, found: Sequence[str]) -> str:
    """Short French summary for a person: totals, regressions, then one row per group."""
    totals = report["totals"]
    lines = [
        f"# Recette Jarvis du {report['date']}",
        "",
        f"{report['runs']} passage(s). Réussite {_rate(totals['success_rate'])} "
        f"({totals['passed']} ok, {totals['failed']} échec(s), {totals['skipped']} non couverte(s)). "
        f"Latence médiane {_ms(totals['p50_ms'])}, p95 {_ms(totals['p95_ms'])}.",
        "",
    ]
    if found:
        lines += ["## Régressions depuis la veille", "", *[f"- {item}" for item in found], ""]
    lines += [
        "## Par groupe",
        "",
        "| Groupe | Réussite | OK | Échecs | Non couvertes | p50 | p95 |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, stats in report["groups"].items():
        lines.append(
            f"| {name} | {_rate(stats['success_rate'])} | {stats['passed']} | {stats['failed']} "
            f"| {stats['skipped']} | {_ms(stats['p50_ms'])} | {_ms(stats['p95_ms'])} |"
        )
    failing = {name: s["failures"] for name, s in report["groups"].items() if s["failures"]}
    if failing:
        lines += ["", "## Échecs", ""]
        for name, items in failing.items():
            lines += [f"- **{name}** : {item}" for item in items]
    lines += [
        "",
        "Une étape « non couverte » n'a pas pu tourner (permission absente, écran verrouillé, "
        "service arrêté) : elle n'est jamais comptée comme réussie.",
    ]
    return "\n".join(lines) + "\n"
