"""Memory: Live tools (remember, recall, forget) exposed to the voice assistant."""
import asyncio
import os
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from jarvis.capabilities.memory import MemoryCapability
from jarvis.capabilities.results import ToolResult
from jarvis.live.registry import create_live_registry, create_live_tools

from memory_fakes import (
    BrokenStore,
    TempMemoryMixin,
    RecordingInteraction,
    RecordingMessaging,
)


class LiveMemoryToolsTest(TempMemoryMixin, unittest.TestCase):
    def make_tools(self):
        self.interaction = RecordingInteraction()
        self.messaging = RecordingMessaging()
        self.registry = create_live_registry(
            interaction_capability=self.interaction,
            messaging_capability=self.messaging,
            memory_capability=self.memory,
        )
        return {tool.info.name: tool for tool in self.registry.livekit_tools()}

    def test_memory_tools_are_exposed(self):
        tools = self.make_tools()

        for name in ("remember", "propose_memory", "recall", "list_memories", "forget"):
            self.assertIn(name, tools)
        self.assertIn("explicitement", tools["remember"].info.description)
        self.assertIn("DEDUITE", tools["propose_memory"].info.description)

    def test_remember_recall_forget_round_trip(self):
        tools = self.make_tools()

        saved = asyncio.run(tools["remember"]("fact", "dentiste", "Dr Martin"))
        found = asyncio.run(tools["recall"]("dentiste"))
        listed = asyncio.run(tools["list_memories"]())
        forgotten = asyncio.run(tools["forget"](saved["memory"]["id"]))

        self.assertTrue(saved["ok"])
        self.assertEqual(found["memories"][0]["content"], "Dr Martin")
        self.assertEqual(listed["count"], 1)
        self.assertTrue(forgotten["state_confirmed"])
        self.assertEqual(self.store.count(), 0)

    def test_proposed_memory_is_stored_only_after_confirmation(self):
        tools = self.make_tools()

        proposed = asyncio.run(tools["propose_memory"]("person", "Marie", "Marie Dupont"))

        self.assertTrue(proposed["requires_confirmation"])
        self.assertEqual(self.store.count(), 0)  # nothing stored yet

        self.registry.note_user_turn()  # the user says "oui"
        confirmed = asyncio.run(tools["confirm_action"](proposed["token"]))

        self.assertTrue(confirmed["ok"])
        self.assertEqual(confirmed["memory"]["source"], "inferred")
        self.assertEqual(self.store.count(), 1)

    def test_cancelled_proposal_stores_nothing(self):
        tools = self.make_tools()

        proposed = asyncio.run(tools["propose_memory"]("person", "Marie", "Marie Dupont"))
        asyncio.run(tools["cancel_action"](proposed["token"]))
        late = asyncio.run(tools["confirm_action"](proposed["token"]))

        self.assertEqual(late["error_code"], "no_pending_action")
        self.assertEqual(self.store.count(), 0)

    def test_proposal_is_validated_before_asking(self):
        tools = self.make_tools()

        secret = asyncio.run(tools["propose_memory"]("fact", "wifi", "mot de passe abc"))
        invalid = asyncio.run(tools["propose_memory"]("nope", "a", "b"))

        self.assertEqual(secret["error_code"], "secret_refused")
        self.assertEqual(invalid["error_code"], "invalid_kind")
        self.assertNotIn("token", secret)
        self.assertNotIn("token", invalid)

    def test_messaging_resolves_alias_from_memory_locally(self):
        tools = self.make_tools()
        self.memory.remember("person", "ma mère", "Maman ❤️")

        result = asyncio.run(
            tools["prepare_send_message"]("WhatsApp", "J'arrive", "ma mere")
        )

        self.assertTrue(result["ok"])
        self.assertTrue(result["recipient_from_memory"])
        self.assertEqual(self.messaging.calls, [("WhatsApp", "Maman ❤️")])
        # The stored contact name is applied locally, not returned to the model.
        self.assertNotIn("Maman", repr(result))
        self.assertEqual(self.interaction.calls, [])  # still not sent

    def test_messaging_without_alias_keeps_recipient(self):
        tools = self.make_tools()

        result = asyncio.run(tools["prepare_send_message"]("WhatsApp", "Salut", "Paul"))

        self.assertFalse(result["recipient_from_memory"])
        self.assertEqual(self.messaging.calls, [("WhatsApp", "Paul")])

    def test_actions_are_journaled_without_content(self):
        tools = self.make_tools()

        prepared = asyncio.run(
            tools["prepare_send_message"]("WhatsApp", "TEXTE_PRIVE", "Paul")
        )
        self.registry.note_user_turn()
        asyncio.run(tools["confirm_action"](prepared["token"]))
        activity = asyncio.run(tools["recent_activity"]())

        self.assertEqual(
            [(e["tool"], e.get("target"), e["ok"]) for e in activity["episodes"]],
            [("confirm_send_message", None, True), ("prepare_send_message", "WhatsApp", True)],
        )
        journal = repr(self.store.recent_episodes())
        self.assertNotIn("TEXTE_PRIVE", journal)
        self.assertNotIn("Paul", journal)

    def test_browse_journal_keeps_only_the_host(self):
        class FakeBrowser:
            def open_url(self, url, browser=None, new_tab=True):
                return ToolResult.success(action="browse_open_url", message="ok")

        tools = {
            tool.info.name: tool
            for tool in create_live_tools(
                browser_capability=FakeBrowser(), memory_capability=self.memory,
            )
        }

        asyncio.run(tools["browse_open_url"]("https://www.example.com/compte?id=42"))

        episode = self.store.recent_episodes()[0]
        self.assertEqual((episode.tool, episode.target), ("browse_open_url", "example.com"))

    def test_journal_host_drops_credentials_port_path_and_query(self):
        from jarvis.live.registry import ToolRegistry

        host = ToolRegistry._journal_host
        self.assertEqual(host("https://user:pw@www.site.fr:8443/a?b=c#d"), "site.fr")
        self.assertEqual(host("lemonde.fr/article"), "lemonde.fr")
        self.assertIsNone(host(""))
        self.assertIsNone(host(None))

    def test_failed_actions_are_journaled_as_failed(self):
        tools = self.make_tools()

        asyncio.run(tools["prepare_send_message"]("WhatsApp", "   "))

        episode = self.store.recent_episodes()[0]
        self.assertFalse(episode.ok)
        self.assertEqual(episode.error_code, "invalid_text")

    def test_journal_failure_never_breaks_a_tool(self):
        tools = {
            tool.info.name: tool
            for tool in create_live_tools(
                interaction_capability=RecordingInteraction(),
                messaging_capability=RecordingMessaging(),
                memory_capability=MemoryCapability(BrokenStore()),
            )
        }

        result = asyncio.run(tools["prepare_send_message"]("WhatsApp", "Salut"))

        self.assertTrue(result["ok"])

    def test_media_tools_apply_music_preference_locally(self):
        class RecordingMedia:
            def __init__(self):
                self.calls = []

            def play_pause(self, *args):
                self.calls.append(("play_pause", args))
                return ToolResult.success(action="play_pause", message="ok")

        media = RecordingMedia()
        tools = {
            tool.info.name: tool
            for tool in create_live_tools(media_capability=media, memory_capability=self.memory)
        }

        asyncio.run(tools["play_pause"]())
        self.memory.remember("preference", "musique", "Spotify")
        result = asyncio.run(tools["play_pause"]())

        self.assertEqual(media.calls, [("play_pause", ()), ("play_pause", ("Spotify",))])
        self.assertNotIn("Spotify", repr(result))

    def test_debug_never_logs_memory_content(self):
        tools = self.make_tools()

        with patch.dict(os.environ, {"JARVIS_DEBUG_LIVE": "1"}):
            output = StringIO()
            with redirect_stdout(output):
                asyncio.run(tools["remember"]("fact", "SECRET_SUBJECT", "SECRET_CONTENT"))
                asyncio.run(tools["recall"]("SECRET_SUBJECT"))

        self.assertNotIn("SECRET_SUBJECT", output.getvalue())
        self.assertNotIn("SECRET_CONTENT", output.getvalue())


if __name__ == "__main__":
    unittest.main()
