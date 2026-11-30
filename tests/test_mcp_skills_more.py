"""More mcp skills tests (split from test_mcp_skills.py)."""

import asyncio

import pytest

from jarvis.live.registry import SAFE_MODE_ALLOWED
from jarvis.skills import SkillLibrary, parse_skill
from test_mcp_skills import SKILL, FakeOpener, _registry, _skill


def test_skill_file_cannot_escape_its_folder(tmp_path):
    _skill(tmp_path, "weekly", SKILL)
    (tmp_path / "secret.md").write_text("secret", encoding="utf-8")
    result = SkillLibrary([tmp_path]).use_skill("weekly-review", "../secret.md")
    assert result.error_code == "skill_file_not_found"


@pytest.mark.parametrize(
    "text",
    [
        "no front matter",
        "---\nname: Bad Name\ndescription: x\n---\n",
        "---\nname: ok\n---\n",
        "---\nname: [unclosed\n---\n",
    ],
)
def test_invalid_skills_are_ignored(tmp_path, text):
    _skill(tmp_path, "s", text)
    assert parse_skill(tmp_path / "s" / "SKILL.md") is None
    assert SkillLibrary([tmp_path]).skills() == {}


def test_unknown_skill_lists_what_exists(tmp_path):
    _skill(tmp_path, "weekly", SKILL)
    result = SkillLibrary([tmp_path]).use_skill("missing")
    assert result.error_code == "skill_not_found"
    assert "weekly-review" in result.message


def test_extension_tools_are_registered_and_safe_mode_classified(tmp_path):
    _, tools = _registry(tmp_path, FakeOpener())
    for name in ("list_mcp_tools", "call_mcp_tool", "list_skills", "use_skill"):
        assert name in tools
    assert {"list_mcp_tools", "list_skills", "use_skill"} <= SAFE_MODE_ALLOWED
    assert "call_mcp_tool" not in SAFE_MODE_ALLOWED
    assert "weekly-review" in tools["use_skill"].info.description


def test_unapproved_call_waits_for_confirmation(tmp_path):
    opener = FakeOpener()
    registry, tools = _registry(tmp_path, opener)

    async def run():
        prepared = await tools["call_mcp_tool"]("gh", "create_issue", '{"title": "Bug"}')
        assert opener.session.calls == []
        registry.note_user_turn()  # the user says "oui"
        confirmed = await tools["confirm_action"](prepared["token"])
        await registry.aclose()
        return prepared, confirmed

    prepared, confirmed = asyncio.run(run())
    assert prepared["requires_confirmation"] is True
    assert confirmed["ok"] is True
    assert opener.session.calls == [("create_issue", {"title": "Bug"})]


def test_cancelled_call_never_runs(tmp_path):
    opener = FakeOpener()
    registry, tools = _registry(tmp_path, opener)

    async def run():
        prepared = await tools["call_mcp_tool"]("gh", "create_issue", "{}")
        await tools["cancel_action"](prepared["token"])
        await registry.aclose()

    asyncio.run(run())
    assert opener.session.calls == []


def test_auto_approved_call_runs_directly(tmp_path):
    opener = FakeOpener()
    registry, tools = _registry(tmp_path, opener, auto_approve=frozenset({"search"}))

    async def run():
        result = await tools["call_mcp_tool"]("gh", "search", '{"q": "jarvis"}')
        await registry.aclose()
        return result

    result = asyncio.run(run())
    assert result["ok"] is True
    assert "requires_confirmation" not in result
    assert opener.session.calls == [("search", {"q": "jarvis"})]


@pytest.mark.parametrize("arguments", ["not json", "[1, 2]"])
def test_bad_arguments_are_refused_before_any_connection(tmp_path, arguments):
    opener = FakeOpener()
    _, tools = _registry(tmp_path, opener)
    result = asyncio.run(tools["call_mcp_tool"]("gh", "search", arguments))
    assert result["error_code"] == "mcp_invalid_arguments"
    assert opener.opened == 0


def test_safe_mode_blocks_mcp_calls_but_not_listing(tmp_path):
    opener = FakeOpener()
    registry, tools = _registry(tmp_path, opener, auto_approve=frozenset({"search"}))
    registry.read_only_mode = True

    async def run():
        blocked = await tools["call_mcp_tool"]("gh", "search", '{"q": "x"}')
        listed = await tools["list_mcp_tools"]()
        skill = await tools["use_skill"]("weekly-review")
        await registry.aclose()
        return blocked, listed, skill

    blocked, listed, skill = asyncio.run(run())
    assert blocked["error_code"] == "read_only_mode"
    assert opener.session.calls == []
    assert listed["ok"] and skill["ok"]
