"""JARVIS_DEBUG_PERF=1: timings of a knowledge answer (search, sources, LLM, Ollama)."""
import os
from typing import Any


class PerfDebugMixin:
    """Perf report of KnowledgeService (needs ``self.brain``)."""

    brain: Any

    def _debug_perf(self, timings: dict) -> None:
        if os.environ.get("JARVIS_DEBUG_PERF") != "1":
            return

        metrics = getattr(self.brain, "last_ollama_metrics", {}) or {}

        print("============== JARVIS PERF ==============")
        print(f"SearXNG search       : {timings.get('search', 0):.2f} s")
        print(
            "Source processing    : "
            f"{timings.get('source_processing', 0):.2f} s"
        )
        print(f"LLM                  : {timings.get('llm', 0):.2f} s")
        print(f"Knowledge total      : {timings.get('total', 0):.2f} s")

        if metrics:
            print()
            print("Ollama:")
            self._print_duration_metric(metrics, "load_duration", "load")
            self._print_duration_metric(
                metrics,
                "prompt_eval_duration",
                "prompt eval",
            )
            self._print_duration_metric(metrics, "eval_duration", "generation")
            self._print_duration_metric(metrics, "total_duration", "total")

            if "prompt_eval_count" in metrics:
                print(f"prompt tokens        : {metrics['prompt_eval_count']}")

            if "eval_count" in metrics:
                print(f"generated tokens     : {metrics['eval_count']}")

        print("=========================================")

    @staticmethod
    def _print_duration_metric(
        metrics: dict,
        key: str,
        label: str,
    ) -> None:
        if key not in metrics:
            return

        value = metrics[key]

        try:
            seconds = float(value) / 1_000_000_000
        except (TypeError, ValueError):
            return

        print(f"{label:<21}: {seconds:.2f} s")
