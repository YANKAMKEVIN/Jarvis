"""Filesystem tools: home boundary, credentials, executables, confirmations and aliases."""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from jarvis.tools.filesystem import FileSystemError

from filesystem_fixtures import (
    FileSystemToolsTestBase,
)


class FileSystemSafetyTest(FileSystemToolsTestBase):
    def test_outside_home_and_path_traversal_are_refused(self):
        outside = Path(self.tempdir.name).parent / "outside-jarvis-test.txt"

        with self.assertRaises(FileSystemError) as absolute:
            self.tools.get_file_info(str(outside))

        with self.assertRaises(FileSystemError) as traversal:
            self.tools.create_folder("Documents/../../outside")

        self.assertEqual(absolute.exception.code, "path_not_found")
        self.assertEqual(traversal.exception.code, "outside_home")

    def test_symlink_pointing_outside_home_is_refused_for_mutation(self):
        outside_dir = Path(self.tempdir.name).parent
        symlink_path = self.home / "Documents/outside-link"
        symlink_path.symlink_to(outside_dir)

        with self.assertRaises(FileSystemError) as context:
            self.tools.rename_file(str(symlink_path), "renamed-link")

        self.assertEqual(context.exception.code, "outside_home")
        self.assertTrue(symlink_path.is_symlink())

    def test_permission_denied_is_reported(self):
        with patch("pathlib.Path.iterdir", side_effect=PermissionError("denied")):
            with self.assertRaises(FileSystemError) as context:
                self.tools.list_files("Documents")

        self.assertEqual(context.exception.code, "permission_denied")

    def test_open_file_and_folder_use_macos_open_without_shell(self):
        file_path = self.write_file("Documents/file.txt")
        folder_path = self.home / "Documents"
        completed = Mock(returncode=0, stderr="", stdout="")

        with patch("jarvis.tools.filesystem.subprocess.run", return_value=completed) as run:
            file_result = self.tools.open_file(str(file_path))
            folder_result = self.tools.open_folder(str(folder_path))

        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[0], ["open", str(file_path)])
        self.assertEqual(run.call_args_list[1].args[0], ["open", str(folder_path)])
        self.assertFalse(file_result["state_confirmed"])
        self.assertFalse(folder_result["state_confirmed"])

    def test_read_text_refuses_credential_files(self):
        sensitive = [
            ".ssh/id_ed25519",
            ".ssh/config",
            ".aws/credentials",
            ".gnupg/pubring.kbx.txt",
            ".config/gcloud/application_default_credentials.json",
            "Library/Keychains/login.txt",
            "Documents/projet/.env",
            "Documents/projet/.env.local",
            ".netrc",
            "Documents/cert.PEM",
        ]
        for relative in sensitive:
            path = self.write_file(relative, "SECRET")
            with self.subTest(relative=relative):
                with self.assertRaises(FileSystemError) as context:
                    self.tools.read_text(str(path))
                self.assertEqual(context.exception.code, "sensitive_path_refused")

    def test_read_text_refuses_symlink_to_credentials(self):
        target = self.write_file(".ssh/id_rsa", "SECRET")
        link = self.home / "Documents/notes.txt"
        link.symlink_to(target)

        with self.assertRaises(FileSystemError) as context:
            self.tools.read_text(str(link))

        self.assertEqual(context.exception.code, "sensitive_path_refused")

    def test_read_text_still_reads_ordinary_files(self):
        self.write_file("Documents/Cookies/recette.txt", "farine")
        self.write_file("Documents/environment.md", "notes")

        self.assertEqual(
            self.tools.read_text("Documents/Cookies/recette.txt")["text"], "farine"
        )
        self.assertEqual(self.tools.read_text("Documents/environment.md")["text"], "notes")

    def test_open_file_refuses_executable_types_without_running_open(self):
        names = ["run.command", "x.terminal", "install.sh", "Setup.pkg", "s.SCPT"]
        paths = [self.write_file(f"Downloads/{name}") for name in names]
        bare = self.write_file("Downloads/payload")
        bare.chmod(0o755)
        app = self.home / "Downloads/Evil.app"
        (app / "Contents").mkdir(parents=True)

        with patch("jarvis.tools.filesystem.subprocess.run") as run:
            for path in [*paths, bare]:
                with self.assertRaises(FileSystemError) as context:
                    self.tools.open_file(str(path))
                self.assertEqual(context.exception.code, "executable_refused")
            with self.assertRaises(FileSystemError) as context:
                self.tools.open_folder(str(app))
            self.assertEqual(context.exception.code, "executable_refused")

        run.assert_not_called()

    def test_open_file_refuses_symlink_to_executable(self):
        target = self.write_file("Downloads/run.command")
        link = self.home / "Documents/notes.txt"
        link.symlink_to(target)

        with patch("jarvis.tools.filesystem.subprocess.run") as run:
            with self.assertRaises(FileSystemError) as context:
                self.tools.open_file(str(link))

        self.assertEqual(context.exception.code, "executable_refused")
        run.assert_not_called()

    def test_open_file_asks_confirmation_for_scripts_without_running_open(self):
        names = ["tool.py", "Gem.RB", "app.jar", "x.pl", "index.php"]
        paths = [self.write_file(f"Downloads/{name}") for name in names]

        with patch("jarvis.tools.filesystem.subprocess.run") as run:
            for path in paths:
                with self.assertRaises(FileSystemError) as context:
                    self.tools.open_file(str(path))
                self.assertEqual(context.exception.code, "script_needs_confirmation")
                self.assertEqual(context.exception.data["path"], str(path))

        run.assert_not_called()

    def test_open_file_opens_script_once_confirmed(self):
        script = self.write_file("Downloads/tool.py")
        completed = Mock(returncode=0, stderr="", stdout="")

        with patch(
            "jarvis.tools.filesystem.subprocess.run", return_value=completed
        ) as run:
            result = self.tools.open_file(str(script), allow_script=True)

        self.assertEqual(run.call_args.args[0], ["open", str(script)])
        self.assertGreater(run.call_args.kwargs["timeout"], 0)
        self.assertTrue(result["command_executed"])

    def test_open_file_symlink_to_script_asks_confirmation(self):
        target = self.write_file("Downloads/tool.py")
        link = self.home / "Documents/notes.txt"
        link.symlink_to(target)

        with patch("jarvis.tools.filesystem.subprocess.run") as run:
            with self.assertRaises(FileSystemError) as context:
                self.tools.open_file(str(link))

        self.assertEqual(context.exception.code, "script_needs_confirmation")
        run.assert_not_called()

    def test_confirmation_never_unlocks_real_executables(self):
        command = self.write_file("Downloads/run.command")
        disguised = self.home / "Documents/tool.py"
        disguised.symlink_to(command)
        bare = self.write_file("Downloads/payload")
        bare.chmod(0o755)

        with patch("jarvis.tools.filesystem.subprocess.run") as run:
            for path in (command, disguised, bare):
                with self.assertRaises(FileSystemError) as context:
                    self.tools.open_file(str(path), allow_script=True)
                self.assertEqual(context.exception.code, "executable_refused")

        run.assert_not_called()

    def test_open_file_uses_a_timeout_and_reports_it(self):
        import subprocess

        file_path = self.write_file("Documents/file.txt")
        with patch(
            "jarvis.tools.filesystem.subprocess.run",
            side_effect=subprocess.TimeoutExpired(["open"], 15),
        ) as run:
            with self.assertRaises(FileSystemError) as context:
                self.tools.open_file(str(file_path))

        self.assertEqual(context.exception.code, "open_timeout")
        self.assertGreater(run.call_args.kwargs["timeout"], 0)

    def test_unresolved_reference_is_refused(self):
        with self.assertRaises(FileSystemError) as context:
            self.tools.open_file("ce fichier")

        self.assertEqual(context.exception.code, "unresolved_reference")

    def test_aliases_resolve_to_home_directories(self):
        self.assertEqual(
            self.tools.list_files("Bureau")["path"],
            str(self.home / "Desktop"),
        )
        self.assertEqual(
            self.tools.list_files("Téléchargements")["path"],
            str(self.home / "Downloads"),
        )
        self.assertEqual(self.tools.list_files("maison")["path"], str(self.home))

    def test_bundles_are_reported_but_not_recursed(self):
        bundle = self.home / "Documents/Test.app"
        nested = bundle / "Contents"
        nested.mkdir(parents=True)
        (nested / "inside.txt").write_text("test", encoding="utf-8")

        listed = self.tools.list_files("Documents")
        found = self.tools.find_files("inside", "Documents")

        self.assertEqual(listed["results"][0]["kind"], "bundle")
        self.assertEqual(found["result_count"], 0)


if __name__ == "__main__":
    unittest.main()
