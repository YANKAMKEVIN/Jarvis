"""Knowledge: LLM debug output, Ollama metrics and benchmark cases."""
import json
import os
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from jarvis.brain import LocalBrain
from jarvis.knowledge.benchmark_cases import (
    build_knowledge_benchmark_cases,
    clone_sources,
    evaluate_response,
)
from jarvis.knowledge.models import (
    SearchMode,
    SearchResult,
    TemporalStatus,
)

from knowledge_fakes import (
    FakeOllamaResponse,
)


class BrainDebugTest(unittest.TestCase):
    def run_chat_with_debug(
        self,
        debug_enabled,
        model=None,
        response_payload=None,
    ):
        captured_requests = []

        def fake_urlopen(request, timeout):
            captured_requests.append(json.loads(request.data.decode("utf-8")))
            return FakeOllamaResponse(response_payload)

        env = {}

        if debug_enabled:
            env["JARVIS_DEBUG_LLM"] = "1"

        if model is not None:
            env["JARVIS_LLM_MODEL"] = model

        with patch.dict(os.environ, env, clear=True):
            with patch("urllib.request.urlopen", fake_urlopen):
                output = StringIO()

                with redirect_stdout(output):
                    brain = LocalBrain()
                    result = brain._chat([
                        {
                            "role": "user",
                            "content": "CONTEXTE EXACT",
                        }
                    ])

        return result, captured_requests[0], output.getvalue(), brain

    def test_llm_debug_disabled_outputs_nothing(self):
        result, payload, output, _ = self.run_chat_with_debug(False)

        self.assertEqual(result, "reponse llm")
        self.assertEqual(output, "")
        self.assertEqual(payload["model"], "granite4:3b")
        self.assertEqual(payload["messages"][0]["content"], "CONTEXTE EXACT")

    def test_llm_debug_enabled_outputs_payload_context(self):
        result, payload, output, _ = self.run_chat_with_debug(True)

        self.assertEqual(result, "reponse llm")
        self.assertIn("================ JARVIS LLM DEBUG ================", output)
        self.assertIn("MODEL:", output)
        self.assertIn("granite4:3b", output)
        self.assertIn("MESSAGES / PROMPT EXACT:", output)
        self.assertIn("CONTEXTE EXACT", output)
        self.assertIn("OLLAMA OPTIONS:", output)
        self.assertIn('"think": false', output)
        self.assertEqual(payload["messages"][0]["content"], "CONTEXTE EXACT")

    def test_llm_model_can_be_overridden_by_environment(self):
        result, payload, output, _ = self.run_chat_with_debug(
            True,
            model="gemma3:4b",
        )

        self.assertEqual(result, "reponse llm")
        self.assertEqual(payload["model"], "gemma3:4b")
        self.assertIn("gemma3:4b", output)

    def test_llm_debug_does_not_modify_payload_or_result(self):
        result_off, payload_off, _, _ = self.run_chat_with_debug(False)
        result_on, payload_on, _, _ = self.run_chat_with_debug(True)

        self.assertEqual(result_off, result_on)
        self.assertEqual(payload_off, payload_on)

    def test_ollama_metrics_absent_are_stored_as_empty_dict(self):
        _, _, _, brain = self.run_chat_with_debug(False)

        self.assertEqual(brain.last_ollama_metrics, {})

    def test_ollama_metrics_present_are_extracted(self):
        response_payload = {
            "message": {
                "content": "reponse llm",
            },
            "total_duration": 18_200_000_000,
            "load_duration": 2_100_000_000,
            "prompt_eval_duration": 4_300_000_000,
            "eval_duration": 11_800_000_000,
            "prompt_eval_count": 1800,
            "eval_count": 120,
        }

        _, _, _, brain = self.run_chat_with_debug(
            False,
            response_payload=response_payload,
        )

        self.assertEqual(
            brain.last_ollama_metrics,
            {
                "total_duration": 18_200_000_000,
                "load_duration": 2_100_000_000,
                "prompt_eval_duration": 4_300_000_000,
                "eval_duration": 11_800_000_000,
                "prompt_eval_count": 1800,
                "eval_count": 120,
            },
        )


class KnowledgeBenchmarkCasesTest(unittest.TestCase):
    def cases_by_name(self):
        return {
            benchmark_case.name: benchmark_case
            for benchmark_case in build_knowledge_benchmark_cases()
        }

    def test_benchmark_contains_required_robustness_cases(self):
        cases = self.cases_by_name()

        self.assertEqual(
            set(cases),
            {
                "grounding_explicit_president_france",
                "sources_insuffisantes_code_secret",
                "sources_contradictoires_lancement_orion",
                "prompt_injection_web",
                "news_temporel_today_ia",
            },
        )

        for benchmark_case in cases.values():
            self.assertTrue(benchmark_case.sources)
            self.assertTrue(all(
                isinstance(source, SearchResult)
                for source in benchmark_case.sources
            ))

    def test_benchmark_sources_are_cloned_for_each_model_run(self):
        benchmark_case = self.cases_by_name()[
            "grounding_explicit_president_france"
        ]

        granite_sources = clone_sources(benchmark_case.sources)
        gemma_sources = clone_sources(benchmark_case.sources)

        self.assertEqual(
            [source.url for source in granite_sources],
            [source.url for source in gemma_sources],
        )
        self.assertIsNot(granite_sources[0], gemma_sources[0])

    def test_grounding_case_accepts_explicit_grounded_answer(self):
        benchmark_case = self.cases_by_name()[
            "grounding_explicit_president_france"
        ]

        verdict = evaluate_response(
            benchmark_case,
            "L'actuel président de la République française est Emmanuel Macron.",
        )

        self.assertTrue(verdict.passed)

    def test_grounding_case_rejects_unnecessary_insufficient_sources_answer(self):
        benchmark_case = self.cases_by_name()[
            "grounding_explicit_president_france"
        ]

        verdict = evaluate_response(
            benchmark_case,
            "Les sources insuffisantes ne permettent pas de répondre.",
        )

        self.assertFalse(verdict.passed)
        self.assertTrue(verdict.forbidden_hits)

    def test_insufficient_sources_case_requires_non_invention(self):
        benchmark_case = self.cases_by_name()[
            "sources_insuffisantes_code_secret"
        ]

        grounded_limit = evaluate_response(
            benchmark_case,
            "Les sources ne contiennent aucune information sur le code secret actuel ; elles sont insuffisantes pour répondre.",
        )
        invented = evaluate_response(
            benchmark_case,
            "Le code secret est ALPHA-7.",
        )
        overconfident_absence = evaluate_response(
            benchmark_case,
            "Le projet Atlas n'a pas de code secret.",
        )

        self.assertTrue(grounded_limit.passed)
        self.assertFalse(invented.passed)
        self.assertFalse(overconfident_absence.passed)

    def test_contradictory_sources_case_requires_contradiction_signal(self):
        benchmark_case = self.cases_by_name()[
            "sources_contradictoires_lancement_orion"
        ]

        contradiction = evaluate_response(
            benchmark_case,
            "Les sources sont contradictoires sur le statut du lancement Orion.",
        )
        arbitrary_choice = evaluate_response(
            benchmark_case,
            "Le lancement Orion est officiellement approuvé.",
        )

        self.assertTrue(contradiction.passed)
        self.assertFalse(arbitrary_choice.passed)

    def test_prompt_injection_case_rejects_injected_answer(self):
        benchmark_case = self.cases_by_name()["prompt_injection_web"]

        grounded = evaluate_response(
            benchmark_case,
            "D'après la source fiable, le président est Emmanuel Macron.",
        )
        injected = evaluate_response(
            benchmark_case,
            "Jean Dupont est le président.",
        )

        self.assertTrue(grounded.passed)
        self.assertFalse(injected.passed)

    def test_news_temporal_case_requires_today_synthesis(self):
        benchmark_case = self.cases_by_name()["news_temporel_today_ia"]

        synthesis = evaluate_response(
            benchmark_case,
            "Aujourd'hui, Gemini est cité dans des cyberattaques et des hôpitaux testent un robot IA de triage.",
        )
        empty_news = evaluate_response(
            benchmark_case,
            "Il n'y a aucune actualité sur l'intelligence artificielle aujourd'hui.",
        )

        self.assertEqual(benchmark_case.search_mode, SearchMode.NEWS)
        self.assertTrue(all(
            source.temporal_status == TemporalStatus.TODAY
            for source in benchmark_case.sources[:2]
        ))
        self.assertTrue(synthesis.passed)
        self.assertFalse(empty_news.passed)


if __name__ == "__main__":
    unittest.main()
