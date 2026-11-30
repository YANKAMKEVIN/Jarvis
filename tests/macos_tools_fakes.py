"""Shared fakes for the macOS tools tests: fake processes and window-state outputs."""

import unittest


class FakeCompletedProcess:
    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


class MacOSToolsTestBase(unittest.TestCase):
    @staticmethod
    def window_state_output(
        app="Safari",
        frontmost=True,
        title="Example",
        x=0,
        y=25,
        width=800,
        height=600,
        minimized=False,
        fullscreen=False,
    ):
        return "\n".join(
            [
                app,
                "true" if frontmost else "false",
                title,
                str(x),
                str(y),
                str(width),
                str(height),
                "true" if minimized else "false",
                "true" if fullscreen else "false",
                "",
            ]
        )

    @staticmethod
    def visible_frame_output(x=0, y=33, width=1512, height=878):
        return f"{x}\n{y}\n{width}\n{height}\n"

    @staticmethod
    def window_candidates_output(*candidates):
        chunks = []

        for index, candidate in enumerate(candidates, start=1):
            chunks.extend(
                [
                    "__JARVIS_WINDOW__",
                    candidate.get("app", "Safari"),
                    "true" if candidate.get("frontmost", True) else "false",
                    str(candidate.get("index", index)),
                    candidate.get("role", "AXWindow"),
                    candidate.get("subrole", "AXStandardWindow"),
                    candidate.get("title", "Example"),
                    "true" if candidate.get("main", False) else "false",
                    "true" if candidate.get("focused", False) else "false",
                    str(candidate.get("x", 0)),
                    str(candidate.get("y", 33)),
                    str(candidate.get("width", 800)),
                    str(candidate.get("height", 600)),
                    "true" if candidate.get("minimized", False) else "false",
                    "true" if candidate.get("fullscreen", False) else "false",
                ]
            )

        return "\n".join(chunks) + "\n"
