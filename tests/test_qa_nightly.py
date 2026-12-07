"""Nightly qualification: aggregation, regressions, history and scheduling (no Mac needed)."""

import json
import plistlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import qa_nightly  # noqa: E402
from nightly import idle, launchd, report  # noqa: E402
from smoke.core import REQUIRES  # noqa: E402


def step(group, status, ms=100, name="etape", detail=""):
    return {"group": group, "name": name, "status": status, "duration_ms": ms, "detail": detail}


def test_percentile_is_nearest_rank_and_empty_is_none():
    assert report.percentile([], 0.5) is None
    assert report.percentile([30, 10, 20], 0.5) == 20
    assert report.percentile(list(range(1, 101)), 0.95) == 95
    assert report.percentile([7], 0.95) == 7


def test_skipped_steps_are_never_counted_as_success():
    result = report.summarize([[step("volume", "pass"), step("safari", "skip")]], "2026-12-01")
    assert result["groups"]["volume"]["success_rate"] == 1.0
    assert result["groups"]["safari"]["success_rate"] is None
    assert result["groups"]["safari"]["skipped"] == 1
    assert result["totals"]["success_rate"] == 1.0
    assert result["totals"]["skipped"] == 1


def test_repeated_runs_are_pooled_per_group_with_latency_percentiles():
    runs = [
        [step("files", "pass", 100), step("files", "fail", 900, detail="disque")],
        [step("files", "pass", 200), step("files", "pass", 300)],
    ]
    stats = report.summarize(runs, "2026-12-01")["groups"]["files"]
    assert (stats["passed"], stats["failed"]) == (3, 1)
    assert stats["success_rate"] == 0.75
    assert stats["p50_ms"] == 200
    assert stats["p95_ms"] == 900
    assert stats["failures"] == ["etape: disque"]


def test_regressions_flag_rate_drops_slowdowns_and_lost_coverage():
    before = report.summarize(
        [[step("a", "pass", 1000), step("b", "pass", 100), step("c", "pass")]], "d1"
    )
    after = report.summarize(
        [[step("a", "pass", 2000), step("b", "fail", 100), step("c", "skip")]], "d2"
    )
    found = report.regressions(before, after)
    assert any(item.startswith("a : p95") for item in found)
    assert any(item.startswith("b : réussite 100%") for item in found)
    assert any(item.startswith("c : plus couvert") for item in found)


def test_small_latency_noise_and_new_groups_are_not_regressions():
    before = report.summarize([[step("a", "pass", 40)]], "d1")
    after = report.summarize([[step("a", "pass", 90), step("new", "fail")]], "d2")
    assert report.regressions(before, after) == []
    assert report.regressions(None, after) == []


def test_markdown_names_failures_and_explains_uncovered_steps():
    result = report.summarize(
        [[step("mail", "fail", detail="boite absente"), step("safari", "skip")]], "2026-12-01"
    )
    text = report.render_markdown(result, ["mail : réussite 100% → 0%"])
    assert "Recette Jarvis du 2026-12-01" in text
    assert "## Régressions depuis la veille" in text
    assert "boite absente" in text
    assert "| safari | — | 0 | 0 | 1 |" in text
    assert "jamais comptée comme réussie" in text


def test_run_saves_history_compares_with_an_earlier_day_and_fails_on_regression(tmp_path):
    good = [step("volume", "pass", 100)]
    bad = [step("volume", "fail", 100, detail="volume non applique")]
    args = qa_nightly.parse_args(["--out", str(tmp_path), "run"])
    assert qa_nightly.run(args, runner=lambda groups, skipped: good, today="2026-12-01") == 0
    assert qa_nightly.run(args, runner=lambda groups, skipped: bad, today="2026-12-02") == 1
    latest = json.loads((tmp_path / "latest.json").read_text())
    assert latest["date"] == "2026-12-02"
    assert latest["regressions"] == ["volume : réussite 100% → 0%"]
    assert "volume non applique" in (tmp_path / "latest.md").read_text()
    assert sorted(p.name for p in (tmp_path / "reports").iterdir()) == [
        "2026-12-01.json",
        "2026-12-02.json",
    ]


def test_same_day_rerun_compares_with_the_previous_day_not_itself(tmp_path):
    args = qa_nightly.parse_args(["--out", str(tmp_path), "run"])
    qa_nightly.run(args, runner=lambda g, s: [step("v", "pass")], today="2026-12-01")
    qa_nightly.run(args, runner=lambda g, s: [step("v", "fail")], today="2026-12-02")
    assert qa_nightly.run(args, runner=lambda g, s: [step("v", "fail")], today="2026-12-02") == 1
    assert json.loads((tmp_path / "latest.json").read_text())["regressions"]


def test_history_keeps_only_the_most_recent_reports(tmp_path):
    for day in range(1, 6):
        result = report.summarize([[step("v", "pass")]], f"2026-12-0{day}")
        qa_nightly.save(tmp_path, result, [], keep=3)
    names = sorted(p.stem for p in (tmp_path / "reports").iterdir())
    assert names == ["2026-12-03", "2026-12-04", "2026-12-05"]


def test_corrupted_previous_report_is_ignored_not_fatal(tmp_path):
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "2026-11-30.json").write_text("{tronque")
    assert qa_nightly.previous_report(tmp_path, "2026-12-01") is None


def test_repeat_and_groups_are_passed_to_the_runner():
    calls = []
    runs = qa_nightly.collect(lambda groups, s: calls.append(list(groups)) or [], ["volume"], 3)
    assert len(runs) == 3 and calls == [["volume"]] * 3
    with pytest.raises(ValueError):
        qa_nightly.collect(lambda groups, s: [], [], 0)


def test_crashed_smoke_run_becomes_a_visible_failure(monkeypatch):
    class Proc:
        returncode = 2
        stdout = ""
        stderr = "Traceback...\nImportError: livekit"

    monkeypatch.setattr(qa_nightly.subprocess, "run", lambda *a, **k: Proc())
    steps = qa_nightly.smoke_runner(["volume"])
    assert steps[0]["status"] == "fail"
    assert "ImportError: livekit" in steps[0]["detail"]


def test_launchd_agent_runs_daily_once_without_relaunch_loop(tmp_path):
    data = launchd.build_plist(
        python="/venv/bin/python",
        script=tmp_path / "qa_nightly.py",
        repo=tmp_path,
        out_dir=tmp_path / "out",
        hour=3,
        minute=15,
    )
    plist = plistlib.loads(data)
    assert plist["Label"] == launchd.LABEL
    assert plist["StartCalendarInterval"] == {"Hour": 3, "Minute": 15}
    assert plist["ProgramArguments"][2:4] == ["run", "--out"]
    assert plist["EnvironmentVariables"]["PYTHONPATH"] == str(tmp_path / "src")
    assert plist["KeepAlive"] is False and plist["RunAtLoad"] is False
    assert launchd.agent_path(tmp_path).name == "com.jarvis.qa-nightly.plist"
    with pytest.raises(ValueError):
        launchd.build_plist(
            python="p", script=tmp_path, repo=tmp_path, out_dir=tmp_path, hour=24, minute=0
        )


def test_ui_groups_match_the_smoke_groups_that_need_an_unlocked_screen():
    assert set(idle.UI_GROUPS) == {g for g, needs in REQUIRES.items() if "screen_unlocked" in needs}


def test_ui_groups_run_only_when_the_mac_is_measurably_idle():
    assert idle.parse_idle('| "HIDIdleTime" = 725000000000') == 725.0
    assert idle.parse_idle("rien") is None
    assert idle.ui_allowed("auto", 725.0) is True
    assert idle.ui_allowed("auto", 30.0) is False
    assert idle.ui_allowed("auto", None) is False
    assert idle.ui_allowed("always", None) is True
    assert idle.ui_allowed("never", 9999.0) is False


def test_mac_in_use_skips_ui_groups_and_reports_them_as_not_covered(tmp_path):
    calls = []

    def runner(groups, skipped):
        calls.append((list(groups), list(skipped)))
        return [step("volume", "pass")]

    args = qa_nightly.parse_args(["--out", str(tmp_path), "run"])
    assert qa_nightly.run(args, runner=runner, today="2026-12-01", idle=lambda: 5.0) == 0
    assert calls == [([], list(idle.UI_GROUPS))]
    groups = json.loads((tmp_path / "latest.json").read_text())["groups"]
    assert groups["mouse"]["skipped"] == 1 and groups["mouse"]["success_rate"] is None
    assert groups["volume"]["success_rate"] == 1.0


def test_idle_mac_runs_everything_and_explicit_ui_group_is_not_run_while_in_use(tmp_path):
    calls = []

    def runner(groups, skipped):
        calls.append((list(groups), list(skipped)))
        return []

    args = qa_nightly.parse_args(["--out", str(tmp_path), "run"])
    qa_nightly.run(args, runner=runner, today="2026-12-01", idle=lambda: 3600.0)
    assert calls == [([], [])]
    only_ui = qa_nightly.parse_args(["--out", str(tmp_path), "run", "--group", "mouse"])
    qa_nightly.run(only_ui, runner=runner, today="2026-12-02", idle=lambda: 5.0)
    assert len(calls) == 1  # the smoke test was not launched at all
    forced = qa_nightly.parse_args(
        ["--out", str(tmp_path), "run", "--group", "mouse", "--ui", "always"]
    )
    qa_nightly.run(forced, runner=runner, today="2026-12-03", idle=lambda: 5.0)
    assert calls[-1] == (["mouse"], [])


def test_smoke_test_accepts_skip_group(monkeypatch):
    seen = {}

    class Proc:
        returncode = 0
        stdout = stderr = ""

    def fake_run(command, **kwargs):
        seen["command"] = command
        return Proc()

    monkeypatch.setattr(qa_nightly.subprocess, "run", fake_run)
    qa_nightly.smoke_runner(["volume"], ["mouse"])
    assert seen["command"][-4:] == ["--group", "volume", "--skip-group", "mouse"]
