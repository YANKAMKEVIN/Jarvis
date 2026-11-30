"""macOS tools: active window selection, focus, minimize, maximize and half-screen moves."""

import unittest
from unittest.mock import patch

from jarvis.tools.macos import MacOSTools
from macos_tools_fakes import (
    FakeCompletedProcess,
    MacOSToolsTestBase,
)


class MacOSToolsWindowsTest(MacOSToolsTestBase):
    def test_get_active_window_reads_frontmost_window_state(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            return_value=FakeCompletedProcess(
                stdout=self.window_state_output(
                    app="Visual Studio Code",
                    title="main.py",
                    x=10,
                    y=40,
                    width=900,
                    height=700,
                )
            ),
        ) as run:
            state = MacOSTools().get_active_window()

        self.assertEqual(state["target_app"], "Visual Studio Code")
        self.assertEqual(state["window_title"], "main.py")
        self.assertEqual(state["position"], {"x": 10, "y": 40})
        self.assertEqual(state["size"], {"width": 900, "height": 700})
        self.assertFalse(state["fullscreen"])
        self.assertIn(
            "first application process whose frontmost is true",
            run.call_args.args[0][2],
        )

    def test_window_selector_skips_transition_window_and_selects_real_candidate(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            return_value=FakeCompletedProcess(
                stdout=self.window_candidates_output(
                    {
                        "index": 1,
                        "role": "AXGroup",
                        "subrole": "AXUnknown",
                        "title": "Transition",
                        "x": 0,
                        "y": 0,
                        "width": 1512,
                        "height": 33,
                    },
                    {
                        "index": 2,
                        "role": "AXWindow",
                        "subrole": "AXStandardWindow",
                        "title": "JARVIS",
                        "main": True,
                        "x": 227,
                        "y": 121,
                        "width": 1058,
                        "height": 703,
                    },
                )
            ),
        ):
            state = MacOSTools().get_active_window()

        self.assertEqual(state["window_index"], 2)
        self.assertEqual(state["window_title"], "JARVIS")
        self.assertTrue(state["window_main"])
        self.assertEqual(state["window_candidate_count"], 2)
        self.assertEqual(state["window_role"], "AXWindow")

    def test_window_selector_prioritizes_axmain_candidate(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            return_value=FakeCompletedProcess(
                stdout=self.window_candidates_output(
                    {
                        "index": 1,
                        "title": "Focused",
                        "focused": True,
                        "width": 1200,
                        "height": 800,
                    },
                    {
                        "index": 2,
                        "title": "Main",
                        "main": True,
                        "width": 600,
                        "height": 400,
                    },
                )
            ),
        ):
            state = MacOSTools().get_active_window()

        self.assertEqual(state["window_index"], 2)
        self.assertEqual(state["window_title"], "Main")

    def test_window_selector_falls_back_to_axfocused_candidate(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            return_value=FakeCompletedProcess(
                stdout=self.window_candidates_output(
                    {
                        "index": 1,
                        "title": "Other",
                        "width": 1200,
                        "height": 800,
                    },
                    {
                        "index": 2,
                        "title": "Focused",
                        "focused": True,
                        "width": 600,
                        "height": 400,
                    },
                )
            ),
        ):
            state = MacOSTools().get_active_window()

        self.assertEqual(state["window_index"], 2)
        self.assertTrue(state["window_focused"])

    def test_window_selector_is_deterministic_for_multiple_valid_windows(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            return_value=FakeCompletedProcess(
                stdout=self.window_candidates_output(
                    {
                        "index": 1,
                        "title": "Large",
                        "width": 900,
                        "height": 700,
                    },
                    {
                        "index": 2,
                        "title": "Small",
                        "width": 600,
                        "height": 400,
                    },
                )
            ),
        ):
            state = MacOSTools().get_active_window()

        self.assertEqual(state["window_index"], 1)
        self.assertEqual(state["window_title"], "Large")

    def test_get_active_window_raises_explicit_no_window_error(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            return_value=FakeCompletedProcess(
                returncode=1,
                stderr="Aucune fenetre manipulable.",
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "Aucune fenetre"):
                MacOSTools().get_active_window()

    def test_focus_window_sets_frontmost_and_confirms_state(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(app="Safari")),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(stdout=self.window_state_output(app="Safari")),
            ],
        ) as run:
            state = MacOSTools().focus_window("Safari")

        self.assertTrue(state["command_executed"])
        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["target_app"], "Safari")
        self.assertIn("set frontmost", run.call_args_list[1].args[0][2])

    def test_minimize_window_sets_axminimized_and_confirms_state(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(minimized=False)),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(stdout=self.window_state_output(minimized=True)),
            ],
        ) as run:
            state = MacOSTools().minimize_window()

        self.assertTrue(state["command_executed"])
        self.assertTrue(state["state_confirmed"])
        self.assertTrue(state["minimized"])
        self.assertIn("AXMinimized", run.call_args_list[1].args[0][2])

    def test_maximize_window_uses_bounds_without_axfullscreen(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(app="Safari")),
                FakeCompletedProcess(stdout=self.visible_frame_output()),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(
                    stdout=self.window_state_output(
                        app="Safari",
                        x=0,
                        y=33,
                        width=1512,
                        height=878,
                        fullscreen=False,
                    )
                ),
            ],
        ) as run:
            state = MacOSTools().maximize_window("Safari")

        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["requested_position"], "maximize")
        self.assertFalse(state["fullscreen"])
        script = run.call_args_list[2].args[0][2]
        self.assertIn("set size of target_window to {1512, 878}", script)
        self.assertNotIn("to true", script)

    def test_move_window_left_confirms_real_1512_half_screen_geometry(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(app="Safari")),
                FakeCompletedProcess(stdout=self.visible_frame_output()),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(
                    stdout=self.window_state_output(
                        app="Safari",
                        x=0,
                        y=33,
                        width=756,
                        height=878,
                    )
                ),
            ],
        ) as run:
            state = MacOSTools().move_window("left", "Safari")

        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["requested_position"], "left")
        self.assertEqual(state["target_position"], {"x": 0, "y": 33})
        self.assertEqual(state["target_size"], {"width": 756, "height": 878})
        self.assertIn("set position of target_window to {0, 33}", run.call_args_list[2].args[0][2])

    def test_move_window_right_confirms_real_1512_half_screen_geometry(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(app="Safari")),
                FakeCompletedProcess(stdout=self.visible_frame_output()),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(
                    stdout=self.window_state_output(
                        app="Safari",
                        x=756,
                        y=33,
                        width=756,
                        height=878,
                    )
                ),
            ],
        ):
            state = MacOSTools().move_window("right", "Safari")

        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["target_position"], {"x": 756, "y": 33})
        self.assertEqual(state["target_size"], {"width": 756, "height": 878})


if __name__ == "__main__":
    unittest.main()
