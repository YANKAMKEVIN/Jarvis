"""Shared fakes for the knowledge tests (SearXNG, sources, brains, executor)."""

import json
import unittest
from datetime import date, datetime

from jarvis.brain import LocalBrain
from jarvis.knowledge.models import (
    KnowledgeAnswer,
    SearchMode,
    SourceReference,
)
from jarvis.knowledge.service import KnowledgeService
from jarvis.security import SecurityDecision


class FakeResponse:
    def __init__(self, body, status=200):
        self.body = body
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def getcode(self):
        return self.status

    def read(self):
        return self.body


class RecordingUrlOpen:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.requests = []
        self.timeouts = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        self.timeouts.append(timeout)

        if self.error is not None:
            raise self.error

        return self.response


def json_response(payload, status=200):
    return FakeResponse(
        json.dumps(payload).encode("utf-8"),
        status=status,
    )


class FakeProvider:
    def __init__(self, results=None, error=None):
        self.results = results or []
        self.error = error
        self.queries = []
        self.modes = []

    def search(self, query, mode=SearchMode.GENERAL):
        self.queries.append(query)
        self.modes.append(mode)

        if self.error is not None:
            raise self.error

        return self.results


class FakeBrain:
    def __init__(self, answer="reponse sourcee"):
        self.answer = answer
        self.last_ollama_metrics = {}
        self.source_questions = []
        self.source_batches = []
        self.search_modes = []
        self.current_dates = []

    def answer_from_sources(
        self,
        question,
        sources,
        search_mode=None,
        current_date=None,
    ):
        self.source_questions.append(question)
        self.source_batches.append(sources)
        self.search_modes.append(search_mode)
        self.current_dates.append(current_date)
        return self.answer


class KnowledgeServiceTestBase(unittest.TestCase):
    def make_news_service(self, results):
        return KnowledgeService(
            brain=FakeBrain(),
            provider=FakeProvider(results=results),
            now=lambda: datetime(2026, 9, 19, 19, 0, 0),
            today=lambda: date(2026, 9, 19),
        )


class FakeRoutingBrain:
    def __init__(self, request_type, detected=None):
        self.request_type = request_type
        self.detected = detected or {
            "action": "conversation",
            "target": None,
        }
        self.detected_commands = []
        self.thought_commands = []

    def route_request(self, message):
        return type(
            "Decision",
            (),
            {
                "request_type": self.request_type,
                "reason": "test",
            },
        )()

    def detect_intent(self, message):
        self.detected_commands.append(message)
        return self.detected

    def think(self, message):
        self.thought_commands.append(message)
        return "conversation"


class RecordingKnowledgeService:
    def __init__(self):
        self.questions = []

    def answer(self, question):
        self.questions.append(question)
        return KnowledgeAnswer(
            message="reponse web",
            sources=[
                SourceReference(
                    title="Source",
                    url="https://example.com",
                )
            ],
            external_knowledge_retrieved=True,
        )


class AllowingSecurity:
    def __init__(self):
        self.intents = []

    def evaluate(self, intent):
        self.intents.append(intent)
        return SecurityDecision(
            allowed=True,
            requires_confirmation=False,
            reason="ok",
        )


class RecordingTools:
    def __init__(self):
        self.calls = []

    def open_app(self, target):
        self.calls.append(("open_app", target))
        return f"{target} ouvert"


class PromptBrain(LocalBrain):
    def __init__(self):
        super().__init__()
        self.messages_sent = []

    def _chat(self, messages, response_format=None):
        self.messages_sent.append(messages)
        return "reponse"


class FakeOllamaResponse:
    def __init__(self, payload=None):
        self.payload = payload or {
            "message": {
                "content": "reponse llm",
            }
        }

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")
