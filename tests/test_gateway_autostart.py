"""The launchd agent that starts the gateway with the Mac."""

import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jarvis.gateway import autostart, cli
from jarvis.gateway.autostart import LAUNCHD_LABEL, AutostartPlan


class FakeLaunchd:
    """Scripted launchctl: remembers every command and whether the agent is loaded."""

    def __init__(self, loaded=False, bootstrap_code=0):
        self.loaded = loaded
        self.bootstrap_code = bootstrap_code
        self.commands = []

    def __call__(self, command):
        self.commands.append(list(command))
        verb = command[1]
        if verb == "print":
            return 0 if self.loaded else 113
        if verb == "bootout":
            was_loaded, self.loaded = self.loaded, False
            return 0 if was_loaded else 3
        if verb == "bootstrap":
            self.loaded = self.bootstrap_code == 0
            return self.bootstrap_code
        raise AssertionError(f"unexpected command {command}")

    def verbs(self):
        return [command[1] for command in self.commands]


class AutostartTestCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.plan = AutostartPlan(
            python=Path("/opt/jarvis/.venv/bin/python"),
            port=8765,
            home=self.home,
            uid=501,
            source_root=self.home,
        )
        self.lines = []

    def install(self, launchd, busy=False, platform="darwin"):
        return autostart.install(
            self.plan, self.lines.append, launchd, lambda port: busy, platform=platform
        )


class AgentDefinitionTest(AutostartTestCase):
    def test_runs_the_gateway_with_the_installing_interpreter(self):
        definition = autostart.agent_definition(self.plan)

        self.assertEqual(definition["Label"], LAUNCHD_LABEL)
        self.assertEqual(
            definition["ProgramArguments"],
            ["/opt/jarvis/.venv/bin/python", "-m", "jarvis.gateway", "serve", "--port", "8765"],
        )

    def test_starts_at_login_and_restarts_only_after_a_crash(self):
        definition = autostart.agent_definition(self.plan)

        self.assertIs(definition["RunAtLoad"], True)
        self.assertEqual(definition["KeepAlive"], {"SuccessfulExit": False})
        self.assertEqual(definition["ThrottleInterval"], autostart.RESTART_DELAY_SECONDS)

    def test_logs_to_the_user_library_and_never_carries_secrets(self):
        definition = autostart.agent_definition(self.plan)

        log = str(self.home / "Library" / "Logs" / "Jarvis" / "gateway.log")
        self.assertEqual(definition["StandardOutPath"], log)
        self.assertEqual(definition["StandardErrorPath"], log)
        self.assertEqual(set(definition["EnvironmentVariables"]), {"PATH", "PYTHONUNBUFFERED"})

    def test_falls_back_to_home_when_the_source_folder_is_gone(self):
        plan = AutostartPlan(Path("/p"), 1, self.home, 501, self.home / "missing")

        self.assertEqual(autostart.agent_definition(plan)["WorkingDirectory"], str(self.home))


class InstallTest(AutostartTestCase):
    def test_writes_a_valid_agent_and_loads_it(self):
        launchd = FakeLaunchd()

        code = self.install(launchd)

        self.assertEqual(code, 0)
        written = plistlib.loads(self.plan.plist_path.read_bytes())
        self.assertEqual(written, autostart.agent_definition(self.plan))
        self.assertEqual(launchd.verbs(), ["print", "bootstrap"])
        self.assertEqual(
            launchd.commands[-1],
            ["launchctl", "bootstrap", "gui/501", str(self.plan.plist_path)],
        )
        self.assertTrue(self.plan.log_path.parent.is_dir())
        self.assertIn("demarre maintenant avec le Mac", self.lines[0])

    def test_reinstall_restarts_the_running_agent(self):
        launchd = FakeLaunchd(loaded=True)

        code = self.install(launchd, busy=True)

        self.assertEqual(code, 0)
        self.assertEqual(launchd.verbs(), ["print", "bootout", "bootstrap"])
        self.assertTrue(launchd.loaded)

    def test_refuses_when_a_hand_started_gateway_holds_the_port(self):
        launchd = FakeLaunchd()

        code = self.install(launchd, busy=True)

        self.assertEqual(code, 1)
        self.assertFalse(self.plan.plist_path.exists())
        self.assertEqual(launchd.verbs(), ["print"])
        self.assertIn("port 8765 est deja utilise", self.lines[0])

    def test_reports_when_macos_refuses_the_agent(self):
        code = self.install(FakeLaunchd(bootstrap_code=5))

        self.assertEqual(code, 1)
        self.assertIn("refuse de charger", self.lines[0])

    def test_does_nothing_off_macos(self):
        launchd = FakeLaunchd()

        code = self.install(launchd, platform="linux")

        self.assertEqual(code, 1)
        self.assertEqual(launchd.commands, [])
        self.assertFalse(self.plan.plist_path.exists())

    def test_replaces_the_agent_without_leaving_a_temporary_file(self):
        self.install(FakeLaunchd())
        self.install(FakeLaunchd(loaded=True))

        self.assertEqual(
            [path.name for path in self.plan.plist_path.parent.iterdir()],
            [f"{LAUNCHD_LABEL}.plist"],
        )


class UninstallAndStatusTest(AutostartTestCase):
    def test_uninstall_stops_and_removes_the_agent(self):
        launchd = FakeLaunchd()
        self.install(launchd)
        self.lines.clear()

        code = autostart.uninstall(self.plan, self.lines.append, launchd, platform="darwin")

        self.assertEqual(code, 0)
        self.assertFalse(self.plan.plist_path.exists())
        self.assertFalse(launchd.loaded)
        self.assertIn("retire", self.lines[0])

    def test_uninstall_when_nothing_is_installed(self):
        code = autostart.uninstall(self.plan, self.lines.append, FakeLaunchd(), platform="darwin")

        self.assertEqual(code, 0)
        self.assertIn("n'etait pas installe", self.lines[0])

    def test_status_tells_the_three_states_apart(self):
        launchd = FakeLaunchd()
        states = []

        def check():
            self.lines.clear()
            code = autostart.status(self.plan, self.lines.append, launchd, platform="darwin")
            states.append((code, self.lines[0]))

        check()
        self.install(launchd)
        check()
        launchd.loaded = False
        check()

        self.assertEqual([code for code, _ in states], [1, 0, 1])
        self.assertIn("non installe", states[0][1])
        self.assertIn("passerelle chargee", states[1][1])
        self.assertIn("non charge", states[2][1])

    def test_status_and_uninstall_do_nothing_off_macos(self):
        launchd = FakeLaunchd()

        codes = (
            autostart.status(self.plan, self.lines.append, launchd, platform="linux"),
            autostart.uninstall(self.plan, self.lines.append, launchd, platform="linux"),
        )

        self.assertEqual(codes, (1, 1))
        self.assertEqual(launchd.commands, [])


class SystemHelpersTest(unittest.TestCase):
    def test_a_missing_or_stuck_command_counts_as_a_failure(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(autostart.run_command(["launchctl", "print", "x"]), 127)

    def test_run_command_returns_the_exit_code(self):
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=3)) as run:
            self.assertEqual(autostart.run_command(["launchctl", "bootout", "x"]), 3)

        self.assertEqual(run.call_args.args[0], ["launchctl", "bootout", "x"])

    def test_port_probe_sees_a_listening_socket(self):
        import socket

        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            port = server.getsockname()[1]
            self.assertTrue(autostart.port_in_use(port))
        self.assertFalse(autostart.port_in_use(port))

    def test_current_plan_points_at_this_interpreter_and_user(self):
        import os
        import sys

        plan = AutostartPlan.current(9000)

        self.assertEqual((plan.python, plan.port), (Path(sys.executable), 9000))
        self.assertEqual((plan.home, plan.uid), (Path.home(), os.getuid()))
        self.assertTrue((plan.source_root / "pyproject.toml").is_file())
        self.assertEqual(plan.service, f"gui/{os.getuid()}/{LAUNCHD_LABEL}")


class CliTest(unittest.TestCase):
    def run_cli(self, *argv):
        lines = []
        with (
            tempfile.TemporaryDirectory() as directory,
            mock.patch.dict("os.environ", {"JARVIS_GATEWAY_DIR": directory}),
            mock.patch.object(autostart, "install", return_value=0) as install,
            mock.patch.object(autostart, "uninstall", return_value=0) as uninstall,
            mock.patch.object(autostart, "status", return_value=1) as status,
        ):
            code = cli.main(list(argv), lines.append)
        return code, install, uninstall, status

    def test_each_action_reaches_its_function(self):
        code, install, uninstall, status = self.run_cli("autostart", "install", "--port", "9001")
        self.assertEqual((code, install.call_count, uninstall.call_count), (0, 1, 0))
        self.assertEqual(install.call_args.args[0].port, 9001)

        code, install, uninstall, status = self.run_cli("autostart", "uninstall")
        self.assertEqual((code, uninstall.call_count), (0, 1))

        code, install, uninstall, status = self.run_cli("autostart", "status")
        self.assertEqual((code, status.call_count, install.call_count), (1, 1, 0))


if __name__ == "__main__":
    unittest.main()
