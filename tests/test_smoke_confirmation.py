"""Smoke groups confirm prepared actions the way the product allows: after a user turn.

The first real nightly run failed four groups because the smoke test called
confirm_action directly, which the confirmation guard refuses by design.
"""

import asyncio
import re
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from jarvis.live.registry import create_live_registry  # noqa: E402
from smoke import core  # noqa: E402


@pytest.fixture
def ctx(tmp_path):
    registry = create_live_registry()
    tools = {tool.info.name: tool for tool in registry.livekit_tools()}
    return core.Context(tools=tools, workdir=tmp_path, registry=registry)


def test_confirm_as_user_checks_the_refusal_then_confirms_after_the_user_turn(ctx):
    prepared = core.call_ok(ctx, "propose_memory", "fact", "smoke", "valeur de test")
    confirmed = core.confirm_as_user(ctx, prepared["token"])
    assert confirmed["ok"] is True
    recalled = core.call_ok(ctx, "recall", "smoke")
    assert "valeur de test" in str(recalled)


def test_confirm_as_user_fails_if_a_confirmation_passes_without_a_user_turn(ctx):
    async def accepts_anything(token):
        return {"ok": True}

    ctx.tools["confirm_action"] = accepts_anything
    with pytest.raises(core.CheckFailed, match="sans tour de l'utilisateur"):
        core.confirm_as_user(ctx, "jeton")


def test_direct_confirmation_without_user_turn_is_still_refused(ctx):
    prepared = core.call_ok(ctx, "propose_memory", "fact", "smoke2", "autre valeur")
    refused = asyncio.run(ctx.tools["confirm_action"](prepared["token"]))
    assert refused["error_code"] == "confirmation_needs_user_turn"


def test_no_smoke_group_expects_a_bare_confirm_action_to_succeed():
    offenders = [
        f"{path.name}:{number}"
        for path in sorted((SCRIPTS / "smoke").glob("groups_*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"call_ok\(\s*ctx,\s*[\"']confirm_action[\"']", line)
    ]
    assert offenders == []
