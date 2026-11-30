"""Accessibility tools: attribute errors, focused window, UI inspection and focus depth."""

import ctypes
import unittest
from unittest.mock import Mock

from accessibility_fakes import (
    AccessibilityToolsTestBase,
    FakeAccessibilityBackend,
    FakeFrontmostBackend,
    node,
)
from jarvis.tools.accessibility import (
    AccessibilityError,
    AccessibilityTools,
    ApplicationServicesAccessibilityBackend,
)


class AccessibilityToolsTest(AccessibilityToolsTestBase):
    def test_editability_checks_settable_attribute_without_reading_value(self):
        for status, flag, expected in ((0, True, True), (0, False, False), (-25205, True, False)):
            with self.subTest(status=status, flag=flag):
                backend = object.__new__(ApplicationServicesAccessibilityBackend)
                backend.cf_string = Mock(return_value=42)
                backend.release = Mock()
                backend.copy_attribute = Mock(side_effect=AssertionError("Must not read value"))

                def check(element, attribute, output):
                    ctypes.cast(output, ctypes.POINTER(ctypes.c_bool))[0] = flag
                    return status

                backend.app_services = Mock()
                backend.app_services.AXUIElementIsAttributeSettable.side_effect = check
                self.assertEqual(backend.value_is_settable(123), expected)
                backend.cf_string.assert_called_once_with("AXValue")
                backend.release.assert_called_once_with(42)
                backend.copy_attribute.assert_not_called()

    def test_optional_attribute_soft_errors_degrade_to_none(self):
        for code in ("failure", "cannot_complete", "attribute_unsupported", "no_value"):
            with self.subTest(code=code):
                backend = object.__new__(ApplicationServicesAccessibilityBackend)
                backend.copy_attribute = Mock(side_effect=AccessibilityError("unreadable", code))
                self.assertIsNone(backend.copy_attribute_text(1, "AXTitle"))
                self.assertIsNone(backend.copy_attribute_bool(1, "AXEnabled"))

    def test_hard_attribute_errors_still_propagate(self):
        backend = object.__new__(ApplicationServicesAccessibilityBackend)
        backend.copy_attribute = Mock(
            side_effect=AccessibilityError("bad handle", "invalid_ui_element")
        )
        with self.assertRaises(AccessibilityError):
            backend.copy_attribute_text(1, "AXTitle")
        with self.assertRaises(AccessibilityError):
            backend.copy_attribute_bool(1, "AXEnabled")

    def test_focused_window_falls_back_to_pid_when_system_path_cannot_complete(self):
        backend = FakeFrontmostBackend(
            candidates=[
                {"pid": 123, "owner": "Terminal", "layer": 0},
            ],
            windows_by_pid={123: "window:terminal"},
        )

        result = backend.focused_window()

        self.assertEqual(result, "window:terminal")
        self.assertEqual(backend.system_calls, 1)
        self.assertEqual(backend.visible_calls, 1)
        self.assertEqual(backend.created_apps, ["app:123"])
        self.assertEqual(backend.released, ["app:123"])

    def test_focused_window_skips_system_layers_and_selects_layer_zero_app(self):
        backend = FakeFrontmostBackend(
            candidates=[
                {"pid": 1, "owner": "Control Center", "layer": 25},
                {"pid": 2, "owner": "Window Server", "layer": 24},
                {"pid": 1261, "owner": "Terminal", "layer": 0},
            ],
            windows_by_pid={1261: "window:terminal"},
        )

        result = backend.focused_window()

        self.assertEqual(result, "window:terminal")
        self.assertEqual(backend.created_apps, ["app:1261"])

    def test_focused_window_tries_next_layer_zero_candidate_after_ax_failure(self):
        backend = FakeFrontmostBackend(
            candidates=[
                {"pid": 10, "owner": "First", "layer": 0},
                {"pid": 11, "owner": "Second", "layer": 0},
            ],
            windows_by_pid={
                10: AccessibilityError("cannot read", "cannot_complete"),
                11: "window:second",
            },
        )

        result = backend.focused_window()

        self.assertEqual(result, "window:second")
        self.assertEqual(backend.created_apps, ["app:10", "app:11"])
        self.assertEqual(backend.released, ["app:10", "app:11"])

    def test_focused_window_returns_structured_error_without_valid_candidate(self):
        backend = FakeFrontmostBackend(
            candidates=[
                {"pid": 1, "owner": "Window Server", "layer": 24},
                {"pid": 2, "owner": "Dock", "layer": 0},
            ],
            windows_by_pid={},
        )

        with self.assertRaises(AccessibilityError) as context:
            backend.focused_window()

        self.assertEqual(context.exception.code, "focused_window_unavailable")
        self.assertEqual(context.exception.data["system_error"], "cannot_complete")
        self.assertEqual(context.exception.data["fallback_error"], "no_accessibility_window")
        self.assertEqual(backend.created_apps, [])

    def test_focused_window_permission_refusal_happens_before_traversal(self):
        backend = FakeFrontmostBackend(
            candidates=[{"pid": 123, "owner": "Terminal", "layer": 0}],
            trusted=False,
        )

        with self.assertRaises(AccessibilityError) as context:
            backend.focused_window()

        self.assertEqual(context.exception.code, "accessibility_permission_error")
        self.assertEqual(backend.system_calls, 0)
        self.assertEqual(backend.visible_calls, 0)

    def test_inspect_ui_reads_bounded_tree(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                title="Main",
                children=[
                    node("AXButton", title="Continuer", actions=["AXPress"]),
                    node("AXTextField", title="Recherche", value_summary="hidden"),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.inspect_ui(max_depth=2, max_elements=10)

        self.assertEqual(result["count"], 2)
        self.assertFalse(result["truncated"])
        self.assertEqual(result["max_depth"], 2)
        self.assertEqual(result["max_elements"], 10)
        self.assertEqual(result["elements"][0]["title"], "Continuer")

    def test_inspect_ui_includes_search_fields_without_actions(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                title="Main",
                children=[
                    node(
                        "AXSearchField",
                        description="Search or enter website name",
                        actions=[],
                    ),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.inspect_ui(max_depth=2, max_elements=10)

        self.assertEqual(result["count"], 1)
        self.assertEqual(result["elements"][0]["role"], "AXSearchField")
        self.assertEqual(
            result["elements"][0]["description"],
            "Search or enter website name",
        )

    def test_permission_refusal_is_structured(self):
        tools = AccessibilityTools(backend=FakeAccessibilityBackend(trusted=False))

        with self.assertRaises(AccessibilityError) as context:
            tools.inspect_ui()

        self.assertEqual(context.exception.code, "accessibility_permission_error")

    def test_focus_reaches_search_field_at_recovery_depth(self):
        field = node("AXTextField", description="Search or enter website name")
        tree = field
        for _ in range(6):
            tree = node("AXGroup", children=[tree])
        backend = FakeAccessibilityBackend(tree=tree)
        tools = AccessibilityTools(backend=backend)

        self.assertEqual(tools.inspect_ui()["count"], 0)
        self.assertEqual(tools.inspect_ui(6, 150)["count"], 1)
        result = tools.focus_ui_element("Search or enter website name")

        self.assertTrue(result["state_confirmed"])
        self.assertEqual(len(backend.focus_calls), 1)

    def test_focus_reaches_search_field_after_default_element_limit(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    *[node("AXButton", title=f"Button {i}") for i in range(80)],
                    node("AXTextField", title="Search"),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        self.assertTrue(tools.inspect_ui()["truncated"])
        self.assertTrue(tools.focus_ui_element("Search")["state_confirmed"])

    def test_focus_checks_ambiguity_beyond_default_depth(self):
        deep = node("AXTextField", title="Search")
        for _ in range(5):
            deep = node("AXGroup", children=[deep])
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXTextField", title="Search"),
                    deep,
                ],
            )
        )

        with self.assertRaises(AccessibilityError) as context:
            AccessibilityTools(backend=backend).focus_ui_element("Search")

        self.assertEqual(context.exception.code, "ambiguous_ui_element")
        self.assertEqual(backend.focus_calls, [])

    def test_secure_text_field_does_not_expose_value(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXSecureTextField", title="Mot de passe", value_summary="secret"),
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.inspect_ui()

        self.assertTrue(result["elements"][0]["secure"])
        self.assertNotIn("value", result["elements"][0])
        self.assertNotIn("value_summary", result["elements"][0])

    def test_depth_limit_and_truncation(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXButton", title=f"Button {index}", actions=["AXPress"])
                    for index in range(5)
                ],
            )
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.inspect_ui(max_depth=1, max_elements=3)

        self.assertEqual(result["count"], 3)
        self.assertTrue(result["truncated"])

    def test_partial_ax_error_does_not_destroy_inspection(self):
        backend = FakeAccessibilityBackend(
            tree=node(
                "AXWindow",
                children=[
                    node("AXButton", title="OK", actions=["AXPress"]),
                    node("AXButton", title="Boom", actions=["AXPress"]),
                ],
            ),
            errors={(1,): AccessibilityError("bad child", "cannot_complete")},
        )
        tools = AccessibilityTools(backend=backend)

        result = tools.inspect_ui()

        self.assertEqual(result["count"], 1)
        self.assertEqual(result["diagnostics"][0]["error_code"], "cannot_complete")


if __name__ == "__main__":
    unittest.main()
