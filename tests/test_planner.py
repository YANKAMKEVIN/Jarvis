"""Planner engine: tool loop, confirmations, budgets, cancellation and clarification."""

import json
import threading
import unittest

from livekit.agents import function_tool

from jarvis.planner import (
    PLANNER_TOOL_NAMES,
    ModelTurn,
    PlannerEngine,
    PlannerModelError,
    ScriptedModel,
    ToolCall,
)
from planner_fakes import (
    FakeClock,
    FakeTools,
    call,
    run,
)


class PlannerEngineTest(unittest.TestCase):
    def test_runs_tools_then_completes_with_model_summary(self):
        fake = FakeTools()
        model = ScriptedModel(
            [
                ModelTurn(tool_calls=[call("open_app", app_name="Safari")]),
                ModelTurn(text="Safari est ouvert."),
            ]
        )

        outcome = run(PlannerEngine(model, fake.tools))

        self.assertEqual(outcome.status, "completed")
        self.assertEqual(outcome.summary, "Safari est ouvert.")
        self.assertEqual(fake.calls, [("open_app", "Safari")])
        self.assertEqual(
            outcome.to_dict()["steps"],
            [
                {"tool": "open_app", "ok": True, "state_confirmed": True},
            ],
        )

    def test_tool_results_are_fed_back_to_the_model(self):
        fake = FakeTools()
        model = ScriptedModel(
            [
                ModelTurn(tool_calls=[call("open_app", app_name="Safari")]),
                ModelTurn(text="ok"),
            ]
        )

        run(PlannerEngine(model, fake.tools))

        second_call = model.calls[1]
        self.assertEqual(second_call[0]["role"], "system")
        self.assertEqual(second_call[1], {"role": "user", "content": "Ouvre Safari"})
        tool_message = second_call[-1]
        self.assertEqual(tool_message["role"], "tool")
        self.assertEqual(tool_message["name"], "open_app")
        self.assertEqual(json.loads(tool_message["content"])["app"], "Safari")

    def test_outward_action_pauses_for_user_confirmation(self):
        fake = FakeTools()
        model = ScriptedModel(
            [
                ModelTurn(
                    tool_calls=[call("prepare_send_message", app_name="WhatsApp", text="Salut")]
                ),
                ModelTurn(text="ne doit jamais etre atteint"),
            ]
        )

        outcome = run(PlannerEngine(model, fake.tools))

        self.assertEqual(outcome.status, "needs_confirmation")
        self.assertEqual(
            outcome.pending,
            {
                "token": "tok123",
                "tool": "prepare_send_message",
                "target_app": "WhatsApp",
                "arguments": {"app_name": "WhatsApp", "text": "Salut"},
            },
        )
        self.assertEqual(len(model.calls), 1)  # stopped right after preparing
        self.assertNotIn(("confirm_action", "tok123"), fake.calls)

    def test_planner_can_never_confirm_an_action(self):
        fake = FakeTools()
        model = ScriptedModel(
            [
                ModelTurn(tool_calls=[call("confirm_action", token="tok123")]),
                ModelTurn(text="fin"),
            ]
        )

        outcome = run(PlannerEngine(model, fake.tools))

        self.assertEqual(fake.calls, [])
        self.assertEqual(outcome.steps[0].error_code, "tool_not_allowed")
        self.assertNotIn(
            "confirm_action",
            [s["function"]["name"] for s in PlannerEngine(model, fake.tools).schemas],
        )

    def test_invalid_arguments_are_reported_not_raised(self):
        fake = FakeTools()
        model = ScriptedModel(
            [
                ModelTurn(tool_calls=[call("open_app", nom="Safari")]),
                ModelTurn(tool_calls=[ToolCall("c", "open_app", {"__invalid_json__": "{"})]),
                ModelTurn(text="fin"),
            ]
        )

        outcome = run(PlannerEngine(model, fake.tools))

        self.assertEqual(
            [s.error_code for s in outcome.steps], ["invalid_arguments", "invalid_arguments"]
        )
        self.assertEqual(outcome.status, "completed")

    def test_stops_after_consecutive_failures(self):
        fake = FakeTools(open_app_ok=False)
        model = ScriptedModel(
            [ModelTurn(tool_calls=[call("open_app", app_name="X")]) for _ in range(5)]
        )

        outcome = run(PlannerEngine(model, fake.tools, max_consecutive_failures=3))

        self.assertEqual(outcome.status, "failed")
        self.assertEqual(len(fake.calls), 3)
        self.assertIn("app_not_found", outcome.summary)

    def test_success_resets_the_failure_counter(self):
        fake = FakeTools()
        turns = [
            ModelTurn(tool_calls=[call("open_app", nom="bad")]),
            ModelTurn(tool_calls=[call("open_app", nom="bad")]),
            ModelTurn(tool_calls=[call("open_app", app_name="Safari")]),
            ModelTurn(tool_calls=[call("open_app", nom="bad")]),
            ModelTurn(tool_calls=[call("open_app", nom="bad")]),
            ModelTurn(text="fin"),
        ]

        outcome = run(PlannerEngine(ScriptedModel(turns), fake.tools, max_consecutive_failures=3))

        self.assertEqual(outcome.status, "completed")

    def test_step_budget(self):
        fake = FakeTools()
        model = ScriptedModel(
            [ModelTurn(tool_calls=[call("get_active_window")]) for _ in range(10)]
        )

        outcome = run(PlannerEngine(model, fake.tools, max_steps=4))

        self.assertEqual(outcome.status, "budget_exceeded")
        self.assertEqual(len(outcome.steps), 4)

    def test_time_budget(self):
        fake = FakeTools()
        clock = FakeClock()

        def slow_turn(messages):
            clock.now += 100
            return ModelTurn(tool_calls=[call("get_active_window")])

        model = ScriptedModel([slow_turn, slow_turn, slow_turn])

        outcome = run(PlannerEngine(model, fake.tools, max_seconds=150, clock=clock))

        self.assertEqual(outcome.status, "budget_exceeded")
        self.assertIn("150 secondes", outcome.summary)

    def test_cancel_between_steps(self):
        fake = FakeTools()
        cancel = threading.Event()

        def cancelling_turn(messages):
            cancel.set()
            return ModelTurn(tool_calls=[call("open_app", app_name="Safari")])

        outcome = run(PlannerEngine(ScriptedModel([cancelling_turn]), fake.tools), cancel=cancel)

        self.assertEqual(outcome.status, "cancelled")
        self.assertEqual(fake.calls, [])  # cancelled before executing

    def test_model_errors_end_the_task_cleanly(self):
        class Down:
            name = "down"

            def complete(self, messages, tools):
                raise PlannerModelError("Ollama injoignable.", "model_unreachable")

        outcome = run(PlannerEngine(Down(), FakeTools().tools))

        self.assertEqual(outcome.status, "failed")
        self.assertIn("injoignable", outcome.summary)

    def test_empty_goal(self):
        outcome = run(PlannerEngine(ScriptedModel([]), FakeTools().tools), goal="  ")

        self.assertEqual(outcome.status, "failed")

    def test_long_tool_results_are_truncated(self):
        fake = FakeTools()
        model = ScriptedModel(
            [
                ModelTurn(tool_calls=[call("get_active_window")]),
                ModelTurn(text="fin"),
            ]
        )

        run(PlannerEngine(model, fake.tools))

        content = model.calls[1][-1]["content"]
        self.assertLess(len(content), 1300)
        self.assertTrue(content.endswith("(tronque)"))

    def test_real_registry_allowlist(self):
        from jarvis.live.registry import create_live_registry

        registry = create_live_registry()
        voice_tools = registry.livekit_tools()

        # The voice tool set covers the allowlist except the planner-only
        # web_answer, which is deliberately kept out of the voice model's reach
        # (the voice uses the background search_the_web instead).
        voice_exposed = set(PlannerEngine(ScriptedModel([]), voice_tools).tools)
        self.assertEqual(voice_exposed, set(PLANNER_TOOL_NAMES) - {"web_answer"})
        self.assertNotIn("web_answer", {tool.info.name for tool in voice_tools})

        # The real planner engine (what TaskManager builds) gets the full
        # allowlist, web_answer included.
        planner_exposed = set(PlannerEngine(ScriptedModel([]), registry.planner_tools).tools)
        self.assertEqual(planner_exposed, set(PLANNER_TOOL_NAMES))

        for forbidden in (
            "confirm_action",
            "cancel_action",
            "lock_screen",
            "click",
            "type_text",
            "hotkey",
            "remember",
            "forget",
            "propose_memory",
        ):
            self.assertNotIn(forbidden, planner_exposed)
        names = [
            schema["function"]["name"]
            for schema in PlannerEngine(ScriptedModel([]), registry.planner_tools).schemas
        ]
        self.assertEqual(names, sorted(names))  # stable prompt prefix

    def test_ask_clarification_pauses_the_task(self):
        model = ScriptedModel(
            [
                ModelTurn(tool_calls=[call("ask_clarification", question="Quel destinataire ?")]),
            ]
        )
        outcome = run(PlannerEngine(model, FakeTools().tools), goal="envoie un message")
        self.assertEqual(outcome.status, "needs_clarification")
        self.assertEqual(outcome.pending["question"], "Quel destinataire ?")

    def test_ask_clarification_schema_is_exposed(self):
        engine = PlannerEngine(ScriptedModel([]), FakeTools().tools)
        names = [s["function"]["name"] for s in engine.schemas]
        self.assertIn("ask_clarification", names)

    def test_clarification_announcement_asks_the_question(self):
        from jarvis.planner.engine import TaskOutcome
        from jarvis.planner.tasks import announcement_for

        outcome = TaskOutcome(
            "needs_clarification", "manque info", pending={"question": "Quel contact ?"}
        )
        text = announcement_for("un but", outcome)
        self.assertIn("Quel contact ?", text)
        self.assertIn("precision", text.lower())

    def test_planner_can_call_web_answer(self):
        self.assertIn("web_answer", PLANNER_TOOL_NAMES)
        calls = []

        @function_tool(name="web_answer", description="Recherche web.")
        async def web_answer(question: str) -> dict:
            calls.append(question)
            return {
                "ok": True,
                "state_confirmed": True,
                "message": "Trois titres.",
                "source_count": 3,
            }

        model = ScriptedModel(
            [
                ModelTurn(tool_calls=[call("web_answer", question="les nouvelles")]),
                ModelTurn(text="Voici les nouvelles."),
            ]
        )
        outcome = run(PlannerEngine(model, [web_answer]), goal="donne les nouvelles")

        self.assertEqual(outcome.status, "completed")
        self.assertEqual(calls, ["les nouvelles"])


if __name__ == "__main__":
    unittest.main()
