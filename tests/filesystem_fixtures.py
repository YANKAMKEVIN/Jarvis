"""Shared fixture for the filesystem tools tests: a disposable home directory."""

import tempfile
import unittest
from pathlib import Path

from jarvis.tools.filesystem import FileSystemTools, PathResolver


class FileSystemToolsTestBase(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.home = Path(self.tempdir.name).resolve()
        (self.home / "Desktop").mkdir()
        (self.home / "Downloads").mkdir()
        (self.home / "Documents").mkdir()
        self.tools = FileSystemTools(
            resolver=PathResolver(home=self.home),
            list_limit=3,
            find_limit=3,
            max_find_depth=2,
        )

    def tearDown(self):
        self.tempdir.cleanup()

    def write_file(self, relative_path, content="test"):
        path = self.home / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path
