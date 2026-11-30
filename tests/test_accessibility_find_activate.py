"""Accessibility tools: finding elements (short queries, accents, roles), focus and activation."""

import unittest

from accessibility_fakes import (
    AccessibilityToolsTestBase,
    FakeAccessibilityBackend,
    node,
)
from jarvis.tools.accessibility import (
    AccessibilityError,
    AccessibilityTools,
    match_elements,
    normalize_text,
)


class AccessibilityFindActivateTest(AccessibilityToolsTestBase):
    def test_find_exact_and_accent_normalized(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXButton", title="Été Noël", actions=["AXPress"]),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.find_ui_elements("ete noel")

        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"][0]["title"], "Été Noël")

    def test_short_query_b_does_not_match_barre_by_substring(self):
        tools = AccessibilityTools(
            backend=FakeAccessibilityBackend(
                tree=node(
                    "AXWindow",
                    children=[
                        node(
                            "AXCheckBox",
                            title="",
                            description="barré",
                            subrole="AXSegment",
                            actions=["AXPress"],
                        ),
                    ],
                )
            )
        )

        with self.assertRaises(AccessibilityError) as context:
            tools.find_ui_elements("B")

        self.assertEqual(context.exception.code, "ui_element_not_found")

    def test_short_query_b_matches_exact_label(self):
        tools = AccessibilityTools(
            backend=FakeAccessibilityBackend(
                tree=node(
                    "AXWindow",
                    children=[
                        node("AXButton", title="B", actions=["AXPress"]),
                        node("AXCheckBox", description="barré", actions=["AXPress"]),
                    ],
                )
            )
        )

        result = tools.find_ui_elements("B")

        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"][0]["title"], "B")

    def test_short_query_plus_matches_exact_label(self):
        tools = AccessibilityTools(
            backend=FakeAccessibilityBackend(
                tree=node(
                    "AXWindow",
                    children=[
                        node("AXButton", title="+", actions=["AXPress"]),
                    ],
                )
            )
        )

        result = tools.find_ui_elements("+")

        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"][0]["title"], "+")

    def test_short_query_plus_does_not_match_unrelated_text(self):
        tools = AccessibilityTools(
            backend=FakeAccessibilityBackend(
                tree=node(
                    "AXWindow",
                    children=[
                        node("AXButton", title="Ajouter", actions=["AXPress"]),
                        node("AXStaticText", title="Aucun rapport"),
                    ],
                )
            )
        )

        with self.assertRaises(AccessibilityError) as context:
            tools.find_ui_elements("+")

        self.assertEqual(context.exception.code, "ui_element_not_found")

    def test_normal_query_gras_matches_gras(self):
        tools = AccessibilityTools(
            backend=FakeAccessibilityBackend(
                tree=node(
                    "AXWindow",
                    children=[
                        node("AXCheckBox", description="gras", actions=["AXPress"]),
                    ],
                )
            )
        )

        result = tools.find_ui_elements("gras")

        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"][0]["description"], "gras")

    def test_normal_substring_query_still_matches_long_accessible_label(self):
        tools = AccessibilityTools(
            backend=FakeAccessibilityBackend(
                tree=node(
                    "AXWindow",
                    children=[
                        node("AXTextField", title="champ de recherche intelligente"),
                    ],
                )
            )
        )

        result = tools.find_ui_elements("recherche")

        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"][0]["title"], "champ de recherche intelligente")

    def test_find_role_filter(self):
        elements = [
            {"role": "AXButton", "title": "Recherche"},
            {"role": "AXTextField", "title": "Recherche"},
        ]

        matches = match_elements(
            elements, normalize_text("Recherche"), normalize_text("AXTextField")
        )

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["role"], "AXTextField")

    def test_find_no_result(self):
        tools = AccessibilityTools(backend=FakeAccessibilityBackend())

        with self.assertRaises(AccessibilityError) as context:
            tools.find_ui_elements("Absent")

        self.assertEqual(context.exception.code, "ui_element_not_found")

    def test_focus_reresolves_and_confirms(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXTextField", title="Recherche"),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.focus_ui_element("Recherche")

        self.assertTrue(result["command_executed"])
        self.assertTrue(result["state_confirmed"])
        self.assertEqual(backend.focus_calls, ["Recherche"])
        self.assertGreaterEqual(backend.focused_calls, 1)

    def test_focus_non_confirmed(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXTextField", title="Recherche", focus_confirms=False),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.focus_ui_element("Recherche")

        self.assertTrue(result["command_executed"])
        self.assertFalse(result["state_confirmed"])

    def test_activate_requires_axpress(self):
        tools = AccessibilityTools(
            backend=FakeAccessibilityBackend(
                tree=node(
                    "AXWindow",
                    children=[
                        node("AXStaticText", title="Info"),
                    ],
                )
            )
        )

        with self.assertRaises(AccessibilityError) as context:
            tools.activate_ui_element("Info")

        self.assertEqual(context.exception.code, "ui_action_unsupported")

    def test_activate_disabled_refuses(self):
        tools = AccessibilityTools(
            backend=FakeAccessibilityBackend(
                tree=node(
                    "AXWindow",
                    children=[
                        node("AXButton", title="Continuer", enabled=False, actions=["AXPress"]),
                    ],
                )
            )
        )

        with self.assertRaises(AccessibilityError) as context:
            tools.activate_ui_element("Continuer")

        self.assertEqual(context.exception.code, "ui_element_disabled")

    def test_activate_button_is_executed_but_not_confirmed(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXButton", title="Continuer", actions=["AXPress"]),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.activate_ui_element("Continuer")

        self.assertTrue(result["command_executed"])
        self.assertFalse(result["state_confirmed"])
        self.assertEqual(backend.press_calls, ["Continuer"])

    def test_activate_checkbox_can_be_confirmed_by_state_change(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXCheckBox", title="Se souvenir", selected=False, actions=["AXPress"]),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.activate_ui_element("Se souvenir")

        self.assertTrue(result["state_confirmed"])

    def test_activate_short_query_b_does_not_press_barre_false_positive(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node(
                        "AXCheckBox",
                        description="barré",
                        subrole="AXSegment",
                        actions=["AXPress"],
                    ),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        with self.assertRaises(AccessibilityError) as context:
            tools.activate_ui_element("B")

        self.assertEqual(context.exception.code, "ui_element_not_found")
        self.assertEqual(backend.press_calls, [])

    def test_ambiguous_resolution_prevents_action(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXButton", title="Continuer", actions=["AXPress"]),
                    node("AXButton", title="Continuer", actions=["AXPress"]),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        with self.assertRaises(AccessibilityError) as context:
            tools.activate_ui_element("Continuer")

        self.assertEqual(context.exception.code, "ambiguous_ui_element")
        self.assertEqual(backend.press_calls, [])


if __name__ == "__main__":
    unittest.main()
