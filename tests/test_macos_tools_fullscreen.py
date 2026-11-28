"""macOS tools: entering fullscreen and confirming the window state."""
import unittest
from unittest.mock import patch

from jarvis.tools.macos import MacOSTools

from macos_tools_fakes import (
    FakeCompletedProcess,
    MacOSToolsTestBase,
)


class MacOSToolsFullscreenTest(MacOSToolsTestBase):
    def test_move_window_fullscreen_uses_axfullscreen_and_requires_confirmed_state(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True)),
            ],
        ) as run:
            state = MacOSTools().move_window("fullscreen")

        self.assertTrue(state["state_confirmed"])
        self.assertTrue(state["fullscreen"])
        self.assertEqual(state["requested_position"], "fullscreen")
        self.assertIn('AXFullScreen', run.call_args_list[1].args[0][2])

    def test_move_window_fullscreen_observes_delayed_axfullscreen_confirmation(self):
        with patch("jarvis.tools.macos.time.sleep") as sleep:
            with patch(
                "jarvis.tools.macos.subprocess.run",
                side_effect=[
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True)),
                ],
            ):
                state = MacOSTools().move_window("fullscreen")

        self.assertTrue(state["state_confirmed"])
        self.assertTrue(state["fullscreen"])
        self.assertTrue(state["entered_fullscreen"])
        self.assertTrue(state["fullscreen_enter_confirmed"])
        self.assertEqual(state["fullscreen_transition_observations"], 2)
        self.assertEqual(sleep.call_count, 1)

    def test_move_window_fullscreen_confirms_candidate_that_is_not_first_window(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(
                    stdout=self.window_candidates_output(
                        {
                            "index": 1,
                            "role": "AXGroup",
                            "subrole": "AXUnknown",
                            "title": "Transition",
                            "width": 1512,
                            "height": 33,
                        },
                        {
                            "index": 2,
                            "title": "JARVIS",
                            "main": True,
                            "width": 1058,
                            "height": 703,
                        },
                    )
                ),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(
                    stdout=self.window_candidates_output(
                        {
                            "index": 1,
                            "role": "AXGroup",
                            "subrole": "AXUnknown",
                            "title": "Transition",
                            "width": 1512,
                            "height": 33,
                        },
                        {
                            "index": 2,
                            "title": "JARVIS",
                            "main": True,
                            "width": 1512,
                            "height": 982,
                            "fullscreen": True,
                        },
                    )
                ),
            ],
        ) as run:
            state = MacOSTools().move_window("fullscreen", "Safari")

        self.assertTrue(state["state_confirmed"])
        self.assertTrue(state["fullscreen"])
        self.assertEqual(state["window_index"], 2)
        self.assertIn('AXFullScreen" of window 2 to true', run.call_args_list[1].args[0][2])

    def test_move_window_fullscreen_waits_through_transition_candidates(self):
        with patch("jarvis.tools.macos.time.sleep") as sleep:
            with patch(
                "jarvis.tools.macos.subprocess.run",
                side_effect=[
                    FakeCompletedProcess(
                        stdout=self.window_candidates_output(
                            {
                                "index": 2,
                                "title": "JARVIS",
                                "main": True,
                                "width": 1058,
                                "height": 703,
                            },
                        )
                    ),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(
                        stdout=self.window_candidates_output(
                            {
                                "index": 1,
                                "role": "AXGroup",
                                "subrole": "AXUnknown",
                                "title": "Transition",
                                "width": 1512,
                                "height": 33,
                            },
                        )
                    ),
                    FakeCompletedProcess(
                        stdout=self.window_candidates_output(
                            {
                                "index": 2,
                                "title": "JARVIS",
                                "main": True,
                                "width": 1512,
                                "height": 982,
                                "fullscreen": True,
                            },
                        )
                    ),
                ],
            ):
                state = MacOSTools().move_window("fullscreen", "Safari")

        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["window_index"], 2)
        self.assertEqual(state["fullscreen_transition_observations"], 2)
        self.assertEqual(sleep.call_count, 1)

    def test_move_window_fullscreen_does_not_confirm_without_axfullscreen_state(self):
        with patch("jarvis.tools.macos.time.sleep") as sleep:
            with patch(
                "jarvis.tools.macos.subprocess.run",
                side_effect=[
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=""),
                    *[
                        FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False))
                        for _ in range(8)
                    ],
                ],
            ):
                state = MacOSTools().move_window("fullscreen")

        self.assertTrue(state["command_executed"])
        self.assertFalse(state["state_confirmed"])
        self.assertFalse(state["fullscreen"])
        self.assertEqual(state["fullscreen_transition_observations"], 8)
        self.assertEqual(sleep.call_count, 7)

    def test_move_window_rejects_invalid_position_before_macos_command(self):
        with patch("jarvis.tools.macos.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "Position"):
                MacOSTools().move_window("top", "Safari")

        run.assert_not_called()

    def test_window_action_reports_unconfirmed_state_after_exit_zero(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(x=100, y=100)),
                FakeCompletedProcess(stdout=self.visible_frame_output()),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(stdout=self.window_state_output(x=100, y=100)),
            ],
        ):
            state = MacOSTools().move_window("left")

        self.assertTrue(state["command_executed"])
        self.assertFalse(state["state_confirmed"])

    def test_move_window_center_exits_fullscreen_before_resize(self):
        with patch("jarvis.tools.macos.time.sleep") as sleep:
            with patch(
                "jarvis.tools.macos.subprocess.run",
                side_effect=[
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True)),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(
                        stdout=self.window_state_output(
                            x=0,
                            y=33,
                            width=1512,
                            height=123,
                            fullscreen=False,
                        )
                    ),
                    FakeCompletedProcess(
                        stdout=self.window_state_output(
                            x=0,
                            y=33,
                            width=1512,
                            height=878,
                            fullscreen=False,
                        )
                    ),
                    FakeCompletedProcess(
                        stdout=self.window_state_output(
                            x=0,
                            y=33,
                            width=1512,
                            height=878,
                            fullscreen=False,
                        )
                    ),
                    FakeCompletedProcess(
                        stdout=self.window_state_output(
                            x=0,
                            y=33,
                            width=1512,
                            height=878,
                            fullscreen=False,
                        )
                    ),
                    FakeCompletedProcess(stdout=self.visible_frame_output()),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(
                        stdout=self.window_state_output(
                            x=227,
                            y=121,
                            width=1058,
                            height=702,
                            fullscreen=False,
                        )
                    ),
                ],
            ) as run:
                state = MacOSTools().move_window("center", "Safari")

        self.assertTrue(state["exited_fullscreen"])
        self.assertTrue(state["fullscreen_exit_confirmed"])
        self.assertTrue(state["command_executed"])
        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["fullscreen_transition_observations"], 4)
        self.assertEqual(state["fullscreen_settle_observations"], 2)
        self.assertTrue(state["window_ready_for_action"])
        self.assertTrue(state["window_geometry_stable"])
        self.assertEqual(sleep.call_count, 3)
        self.assertIn('AXFullScreen" of window 1 to false', run.call_args_list[1].args[0][2])
        self.assertIn("set position of target_window", run.call_args_list[7].args[0][2])


if __name__ == "__main__":
    unittest.main()
