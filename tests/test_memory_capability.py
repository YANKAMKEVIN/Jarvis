"""Memory capability and procedures."""

import unittest

from jarvis.capabilities.memory import MemoryCapability
from memory_fakes import (
    BrokenStore,
    TempMemoryMixin,
)


class MemoryCapabilityTest(TempMemoryMixin, unittest.TestCase):
    def test_remember_creates_then_updates(self):
        first = self.memory.remember("person", "ma mère", "Maman")
        second = self.memory.remember("person", "ma mere", "Maman ❤️")

        self.assertTrue(first.ok)
        self.assertTrue(first.data["created"])
        self.assertTrue(first.data["state_confirmed"])
        self.assertFalse(second.data["created"])
        self.assertEqual(self.store.count(), 1)

    def test_remember_refuses_secrets_without_storing(self):
        result = self.memory.remember("fact", "banque", "mot de passe: hunter2")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "secret_refused")
        self.assertNotIn("hunter2", result.message)
        self.assertEqual(self.store.count(), 0)

    def test_remember_reports_validation_errors(self):
        result = self.memory.remember("nope", "s", "c")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "invalid_kind")

    def test_recall_and_list(self):
        self.memory.remember("fact", "dentiste", "Dr Martin")
        self.memory.remember("preference", "musique", "Spotify")

        recall = self.memory.recall("dentiste")
        empty = self.memory.recall("plombier")
        listing = self.memory.list_memories()

        self.assertEqual(recall.data["count"], 1)
        self.assertEqual(recall.data["memories"][0]["content"], "Dr Martin")
        self.assertEqual(empty.data["count"], 0)
        self.assertTrue(empty.ok)
        self.assertEqual(listing.data["count"], 2)

    def test_forget_by_id(self):
        memory_id = self.memory.remember("fact", "dentiste", "Dr Martin").data["memory"]["id"]

        result = self.memory.forget(memory_id=memory_id)

        self.assertTrue(result.ok)
        self.assertTrue(result.data["state_confirmed"])
        self.assertEqual(self.store.count(), 0)

    def test_forget_by_unambiguous_query(self):
        self.memory.remember("fact", "dentiste", "Dr Martin")

        result = self.memory.forget(query="dentiste")

        self.assertTrue(result.ok)
        self.assertEqual(self.store.count(), 0)

    def test_forget_never_deletes_on_ambiguity(self):
        self.memory.remember("fact", "dentiste", "Dr Martin")
        self.memory.remember("fact", "medecin", "Dr Martin aussi")

        result = self.memory.forget(query="martin")

        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "ambiguous_memory")
        self.assertEqual(len(result.data["candidates"]), 2)
        self.assertEqual(self.store.count(), 2)

    def test_forget_missing_or_without_target(self):
        self.assertEqual(self.memory.forget(memory_id=999).error_code, "memory_not_found")
        self.assertEqual(self.memory.forget(query="rien").error_code, "memory_not_found")
        self.assertEqual(self.memory.forget().error_code, "invalid_forget_target")

    def test_resolve_person(self):
        self.memory.remember("person", "ma mère", "Maman ❤️")

        self.assertEqual(self.memory.resolve_person("Ma Mere"), "Maman ❤️")
        self.assertIsNone(self.memory.resolve_person("Kevin"))

    def test_resolve_person_prefers_the_app_specific_alias(self):
        self.memory.remember("person", "ma mère", "Maman")
        self.memory.remember("person", "ma mère sur Telegram", "Maman Yankam")

        self.assertEqual(self.memory.resolve_person("ma mère", "Telegram"), "Maman Yankam")
        self.assertEqual(self.memory.resolve_person("ma mère", "WhatsApp"), "Maman")
        self.assertEqual(self.memory.resolve_person("ma mère"), "Maman")

    def test_preferred_media_app(self):
        self.assertIsNone(self.memory.preferred_media_app())

        cases = [
            ("musique", "Spotify", "Spotify"),
            ("musique", "Apple Music", "Music"),
            ("music", "Spotify plutot qu'Apple Music", "Spotify"),
            ("musique", "Apple Music, pas Spotify", "Music"),
            ("musique", "Deezer", None),
        ]
        for subject, content, expected in cases:
            with self.subTest(content=content):
                self.memory.remember("preference", subject, content)
                self.assertEqual(self.memory.preferred_media_app(), expected)
                self.memory.forget(query=subject)

    def test_store_failures_become_clean_results(self):
        memory = MemoryCapability(BrokenStore())

        self.assertEqual(memory.recall("x").error_code, "memory_unavailable")
        self.assertEqual(memory.remember("fact", "a", "b").error_code, "memory_unavailable")
        self.assertIsNone(memory.resolve_person("ma mère"))  # never blocks a send
        self.assertIsNone(memory.preferred_media_app())


class ProcedureTest(TempMemoryMixin, unittest.TestCase):
    STEPS = [
        {"tool": "open_app", "target": "Safari"},
        {"tool": "browse_open_url", "target": "example.com"},
        {"tool": "capture_screen", "target": None},
    ]

    def test_save_then_get_roundtrip(self):
        saved = self.memory.save_procedure("préparer réunion", self.STEPS)
        self.assertTrue(saved.ok)
        self.assertTrue(saved.data["created"])
        self.assertEqual(len(saved.data["procedure"]["steps"]), 3)

        # Accent/case-insensitive subject lookup.
        got = self.memory.get_procedure("preparer reunion")
        self.assertTrue(got.ok)
        self.assertEqual(got.data["procedure"]["steps"], self.STEPS)

    def test_resaving_updates(self):
        self.memory.save_procedure("ma tache", self.STEPS)
        again = self.memory.save_procedure("ma tache", self.STEPS[:1])

        self.assertFalse(again.data["created"])
        got = self.memory.get_procedure("ma tache")
        self.assertEqual(len(got.data["procedure"]["steps"]), 1)

    def test_steps_are_reduced_to_tool_and_target_only(self):
        saved = self.memory.save_procedure(
            "fuite",
            [
                {"tool": "type_text", "target": "champ", "text": "SECRET_BODY"},
                "pas un dict",
                {"target": "sans tool"},
            ],
        )
        self.assertTrue(saved.ok)
        steps = saved.data["procedure"]["steps"]
        self.assertEqual(steps, [{"tool": "type_text", "target": "champ"}])
        self.assertNotIn("SECRET_BODY", repr(self.store.get(saved.data["procedure"]["id"]).content))

    def test_empty_procedure_is_rejected(self):
        result = self.memory.save_procedure("vide", [])
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "invalid_procedure")

    def test_secret_in_step_is_refused(self):
        result = self.memory.save_procedure(
            "login",
            [
                {"tool": "type_text", "target": "mot de passe hunter2"},
            ],
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "secret_refused")
        self.assertEqual(self.store.count(), 0)

    def test_get_unknown_procedure(self):
        result = self.memory.get_procedure("inconnue")
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "memory_not_found")

    def test_procedure_is_a_memory_kind(self):
        self.memory.save_procedure("ma tache", self.STEPS)
        recalled = self.memory.recall("tache", kind="procedure")
        self.assertTrue(recalled.ok)
        self.assertEqual(recalled.data["count"], 1)


if __name__ == "__main__":
    unittest.main()
