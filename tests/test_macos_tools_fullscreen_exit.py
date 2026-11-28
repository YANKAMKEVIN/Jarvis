"""macOS tools: leaving fullscreen safely before resizing, minimizing or maximizing."""
import unittest
from unittest.mock import patch

from jarvis.tools.macos import MacOSTools

from macos_tools_fakes import (
    FakeCompletedProcess,
    MacOSToolsTestBase,
)


class MacOSToolsFullscreenExitTest(MacOSToolsTestBase):
    def test_fullscreen_exit_ignores_transition_candidate_until_real_window_is_stable(self):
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
                                "width": 1512,
                                "height": 982,
                                "fullscreen": True,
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
                                "width": 1058,
                                "height": 703,
                                "fullscreen": False,
                            },
                        )
                    ),
                    FakeCompletedProcess(
                        stdout=self.window_candidates_output(
                            {
                                "index": 2,
                                "title": "JARVIS",
                                "main": True,
                                "width": 1058,
                                "height": 703,
                                "fullscreen": False,
                            },
                        )
                    ),
                    FakeCompletedProcess(
                        stdout=self.window_candidates_output(
                            {
                                "index": 2,
                                "title": "JARVIS",
                                "main": True,
                                "width": 1058,
                                "height": 703,
                                "fullscreen": False,
                            },
                        )
                    ),
                    FakeCompletedProcess(stdout=self.visible_frame_output()),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(
                        stdout=self.window_candidates_output(
                            {
                                "index": 2,
                                "title": "JARVIS",
                                "main": True,
                                "x": 0,
                                "y": 33,
                                "width": 756,
                                "height": 878,
                            },
                        )
                    ),
                ],
            ) as run:
                state = MacOSTools().move_window("left", "Safari")

        self.assertTrue(state["fullscreen_exit_confirmed"])
        self.assertTrue(state["window_geometry_stable"])
        self.assertTrue(state["window_ready_for_action"])
        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["window_index"], 2)
        self.assertEqual(sleep.call_count, 3)
        self.assertIn('AXFullScreen" of window 2 to false', run.call_args_list[1].args[0][2])
        self.assertIn("window 2", run.call_args_list[7].args[0][2])

    def test_move_window_left_exits_fullscreen_before_resize(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True)),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                FakeCompletedProcess(stdout=self.visible_frame_output()),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(
                    stdout=self.window_state_output(
                        x=0,
                        y=33,
                        width=756,
                        height=878,
                        fullscreen=False,
                    )
                ),
            ],
        ):
            state = MacOSTools().move_window("left", "Safari")

        self.assertTrue(state["fullscreen_exit_confirmed"])
        self.assertTrue(state["window_geometry_stable"])
        self.assertTrue(state["window_ready_for_action"])
        self.assertTrue(state["state_confirmed"])

    def test_move_window_right_waits_until_fullscreen_exit_ready_before_resize(self):
        with patch("jarvis.tools.macos.time.sleep") as sleep:
            with patch(
                "jarvis.tools.macos.subprocess.run",
                side_effect=[
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True)),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=self.visible_frame_output()),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(
                        stdout=self.window_state_output(
                            x=756,
                            y=33,
                            width=756,
                            height=878,
                            fullscreen=False,
                        )
                    ),
                ],
            ):
                state = MacOSTools().move_window("right", "Safari")

        self.assertTrue(state["window_ready_for_action"])
        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["fullscreen_settle_observations"], 2)
        self.assertEqual(sleep.call_count, 2)

    def test_minimize_window_exits_fullscreen_before_minimizing(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True)),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(stdout=self.window_state_output(minimized=True)),
            ],
        ) as run:
            state = MacOSTools().minimize_window("Safari")

        self.assertTrue(state["exited_fullscreen"])
        self.assertTrue(state["fullscreen_exit_confirmed"])
        self.assertTrue(state["window_geometry_stable"])
        self.assertTrue(state["window_ready_for_action"])
        self.assertTrue(state["minimized"])
        self.assertTrue(state["state_confirmed"])
        self.assertIn('AXMinimized', run.call_args_list[5].args[0][2])

    def test_maximize_window_exits_fullscreen_before_maximizing(self):
        with patch("jarvis.tools.macos.time.sleep") as sleep:
            with patch(
                "jarvis.tools.macos.subprocess.run",
                side_effect=[
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True)),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=False)),
                    FakeCompletedProcess(stdout=self.visible_frame_output()),
                    FakeCompletedProcess(stdout=""),
                    FakeCompletedProcess(
                        stdout=self.window_state_output(
                            x=0,
                            y=33,
                            width=1512,
                            height=878,
                            fullscreen=False,
                        )
                    ),
                ],
            ):
                state = MacOSTools().maximize_window("Safari")

        self.assertTrue(state["window_ready_for_action"])
        self.assertTrue(state["state_confirmed"])
        self.assertEqual(state["requested_position"], "maximize")
        self.assertEqual(sleep.call_count, 2)

    def test_maximize_window_restores_minimized_window_before_maximizing(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            side_effect=[
                FakeCompletedProcess(stdout=self.window_state_output(minimized=True)),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(stdout=self.window_state_output(minimized=False)),
                FakeCompletedProcess(stdout=self.visible_frame_output()),
                FakeCompletedProcess(stdout=""),
                FakeCompletedProcess(
                    stdout=self.window_state_output(
                        x=0,
                        y=33,
                        width=1512,
                        height=878,
                        minimized=False,
                    )
                ),
            ],
        ) as run:
            state = MacOSTools().maximize_window("Safari")

        self.assertTrue(state["restored_minimized"])
        self.assertTrue(state["minimized_restore_confirmed"])
        self.assertTrue(state["state_confirmed"])
        self.assertFalse(state["minimized"])
        self.assertIn('AXMinimized" of window 1 to false', run.call_args_list[1].args[0][2])

    def test_fullscreen_exit_failure_does_not_attempt_resize(self):
        with patch("jarvis.tools.macos.time.sleep") as sleep:
            with patch(
                "jarvis.tools.macos.subprocess.run",
                side_effect=[
                    FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True)),
                    FakeCompletedProcess(stdout=""),
                    *[
                        FakeCompletedProcess(stdout=self.window_state_output(fullscreen=True))
                        for _ in range(8)
                    ],
                ],
            ) as run:
                state = MacOSTools().move_window("left", "Safari")

        self.assertTrue(state["exited_fullscreen"])
        self.assertFalse(state["fullscreen_exit_confirmed"])
        self.assertFalse(state["window_ready_for_action"])
        self.assertFalse(state["command_executed"])
        self.assertFalse(state["state_confirmed"])
        self.assertEqual(sleep.call_count, 7)
        self.assertEqual(run.call_count, 10)
        self.assertFalse(
            any(
                "set position of target_window" in call.args[0][2]
                for call in run.call_args_list
            )
        )

    def test_process_present_without_window_reports_no_window(self):
        with patch(
            "jarvis.tools.macos.subprocess.run",
            return_value=FakeCompletedProcess(
                returncode=1,
                stderr="Aucune fenetre manipulable.",
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "Aucune fenetre"):
                MacOSTools().move_window("right", "Codex")


if __name__ == "__main__":
    unittest.main()
