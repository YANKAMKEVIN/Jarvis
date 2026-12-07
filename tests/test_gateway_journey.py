"""Full journey over real TLS: pair by QR code, ask, confirm, follow events.

The client pins the certificate fingerprint carried by the pairing link, as
the phone app does, and Jarvis runs its real registry with a scripted planner.
"""

import asyncio
import io
import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import aiohttp

from gateway_fakes import until
from jarvis.gateway import cli, runner
from jarvis.gateway.backend import RegistryBackend
from jarvis.gateway.pairing import PairingCodes, parse_pairing_uri
from jarvis.gateway.tls import load_or_create
from jarvis.planner.models import ModelTurn, ScriptedModel
from planner_tasks_fakes import call, make_registry

TURNS = [
    ModelTurn(tool_calls=[call("is_app_running", app_name="WhatsApp")]),
    ModelTurn(
        tool_calls=[
            call("prepare_send_message", app_name="WhatsApp", recipient="Paul", text="J'arrive")
        ]
    ),
]


class Journey:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.identity = load_or_create(self.directory)

    async def __aenter__(self):
        self.registry, _, _ = make_registry(ScriptedModel(list(TURNS)), self.directory)
        self.site, self.service = await runner.start_site(
            RegistryBackend.create(self.registry),
            self.directory,
            self.identity,
            "127.0.0.1",
            0,
            "Mac de test",
        )
        self.port = self.site.addresses[0][1]
        lines = []
        cli.show_pairing(self.directory, self.port, ["127.0.0.1"], lines.append)
        self.link = next(
            (line.split(" : ", 1)[1] for line in lines if line.startswith("Lien")), None
        )
        return self

    async def __aexit__(self, *exc):
        await self.site.cleanup()
        await self.service.aclose()
        await self.registry.aclose()

    def session(self, fingerprint, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        connector = aiohttp.TCPConnector(ssl=aiohttp.Fingerprint(bytes.fromhex(fingerprint)))
        return aiohttp.ClientSession(
            f"https://127.0.0.1:{self.port}", connector=connector, headers=headers
        )


def run(scenario):
    async def wrapper():
        with tempfile.TemporaryDirectory() as directory:
            # Without the QR library the pairing link is printed, which the
            # test reads the way the phone reads the QR code.
            with mock.patch.object(cli, "render_qr", return_value=""):
                async with Journey(directory) as journey:
                    return await scenario(journey)

    return asyncio.run(wrapper())


class JourneyTest(unittest.TestCase):
    def test_pair_ask_follow_and_confirm(self):
        async def scenario(journey):
            pairing = parse_pairing_uri(journey.link)
            async with journey.session(pairing["fingerprint"]) as anonymous:
                response = await anonymous.post(
                    "/v1/pair", json={"code": pairing["code"], "device_name": "Galaxy S24"}
                )
                paired = await response.json()
            async with journey.session(pairing["fingerprint"], paired["token"]) as phone:
                created = await (
                    await phone.post("/v1/exchanges", json={"text": "Previens Paul que j'arrive"})
                ).json()
                socket = await phone.ws_connect("/v1/events?since=0")
                events = []
                while not events or events[-1]["payload"]["state"] == "running":
                    events.append(await socket.receive_json(timeout=10))
                sent_before = list(journey.registry.interaction.calls)
                confirmed = await (
                    await phone.post(f"/v1/exchanges/{created['id']}/confirm")
                ).json()
                final = await socket.receive_json(timeout=10)
                await socket.close()
            return pairing, paired, events, sent_before, confirmed, final

        pairing, paired, events, sent_before, confirmed, final = run(scenario)

        self.assertEqual(pairing["hosts"], ["127.0.0.1"])
        self.assertEqual(paired["device"]["name"], "Galaxy S24")
        waiting = events[-1]["payload"]
        self.assertEqual(waiting["state"], "needs_confirmation")
        self.assertEqual(waiting["step_count"], 2)
        self.assertEqual(
            (waiting["confirmation"]["recipient"], waiting["confirmation"]["text"]),
            ("Paul", "J'arrive"),
        )
        self.assertEqual(sent_before, [], "rien ne part avant la confirmation")
        self.assertEqual(confirmed["state"], "completed")
        self.assertEqual(final["payload"]["state"], "completed")
        self.assertEqual([event["seq"] for event in events], list(range(1, len(events) + 1)))

    def test_another_certificate_or_plain_http_is_refused(self):
        async def scenario(journey):
            failures = []
            async with journey.session("00" * 32) as impostor_check:
                try:
                    await impostor_check.get("/v1/hello")
                except aiohttp.ClientError as error:
                    failures.append(type(error).__name__)
            async with aiohttp.ClientSession() as plain:
                try:
                    await plain.get(f"http://127.0.0.1:{journey.port}/v1/hello")
                except aiohttp.ClientError as error:
                    failures.append("plain refused")
            return failures

        self.assertEqual(run(scenario), ["ServerFingerprintMismatch", "plain refused"])

    def test_pairing_code_from_the_link_cannot_be_reused(self):
        async def scenario(journey):
            pairing = parse_pairing_uri(journey.link)
            async with journey.session(pairing["fingerprint"]) as anonymous:
                first = await anonymous.post("/v1/pair", json={"code": pairing["code"]})
                second = await anonymous.post("/v1/pair", json={"code": pairing["code"]})
                return first.status, second.status

        self.assertEqual(run(scenario), (200, 403))


class ServeTest(unittest.TestCase):
    def test_serve_starts_shows_pairing_and_stops_on_signal(self):
        lines = []

        async def scenario(directory):
            registry, _, _ = make_registry(ScriptedModel([]), directory)
            with (
                mock.patch("jarvis.live.registry.create_live_registry", return_value=registry),
                mock.patch.object(runner.network, "reachable_hosts", return_value=["127.0.0.1"]),
                mock.patch.object(cli, "render_qr", return_value=""),
            ):
                serving = asyncio.ensure_future(
                    runner.run(Path(directory), "127.0.0.1", 0, lines.append)
                )
                await until(lambda: any(line.startswith("Lien") for line in lines))
                os.kill(os.getpid(), signal.SIGTERM)
                await asyncio.wait_for(serving, 10)
            return PairingCodes(Path(directory) / "pairing.json").pending()

        with tempfile.TemporaryDirectory() as directory:
            pending = asyncio.run(scenario(directory))

        self.assertTrue(pending)
        self.assertTrue(lines[0].startswith("Passerelle Jarvis demarree"))

    def test_environment_files_fill_only_planner_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            first, second = Path(directory) / "desktop.env", Path(directory) / ".env"
            first.write_text("JARVIS_PLANNER_BACKEND=gemini\nSECRET_AUTRE=non\n")
            second.write_text("JARVIS_PLANNER_BACKEND=ollama\nJARVIS_PLANNER_MODEL=granite\n")
            with mock.patch.dict(os.environ, {"JARVIS_PLANNER_TIMEOUT": "5"}, clear=True):
                runner.load_environment([first, second, Path(directory) / "absent.env"])
                loaded = dict(os.environ)

        self.assertEqual(
            loaded,
            {
                "JARVIS_PLANNER_TIMEOUT": "5",
                "JARVIS_PLANNER_BACKEND": "gemini",
                "JARVIS_PLANNER_MODEL": "granite",
            },
        )

    def test_default_environment_files(self):
        names = [path.name for path in runner.environment_files()]

        self.assertEqual(names, ["desktop.env", ".env"])

    def test_serve_loads_environment_then_runs(self):
        async def fake_run(directory, host, port, out, demo):
            out(f"{host}:{port}:{demo}")

        lines = []
        with (
            mock.patch.object(runner, "load_environment") as load,
            mock.patch.object(runner, "run", fake_run),
        ):
            code = runner.serve(Path("."), "127.0.0.1", 1234, lines.append)
            demo = runner.serve(Path("."), "127.0.0.1", 1234, lines.append, demo=True)

        self.assertEqual(
            (code, demo, lines), (0, 0, ["127.0.0.1:1234:False", "127.0.0.1:1234:True"])
        )
        load.assert_called_once_with()

    def test_demo_serves_without_the_jarvis_runtime(self):
        lines = []

        async def scenario(directory):
            with (
                mock.patch("jarvis.live.registry.create_live_registry", side_effect=AssertionError),
                mock.patch.object(runner.network, "reachable_hosts", return_value=["127.0.0.1"]),
                mock.patch.object(cli, "render_qr", return_value=""),
            ):
                serving = asyncio.ensure_future(
                    runner.run(Path(directory), "127.0.0.1", 0, lines.append, demo=True)
                )
                await until(lambda: any(line.startswith("Lien") for line in lines))
                os.kill(os.getpid(), signal.SIGTERM)
                await asyncio.wait_for(serving, 10)

        with tempfile.TemporaryDirectory() as directory:
            asyncio.run(scenario(directory))

        self.assertIn("demonstration", lines[0])


class CliTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        patcher = mock.patch.dict(os.environ, {"JARVIS_GATEWAY_DIR": self._temp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.lines = []

    def main(self, *argv):
        return cli.main(list(argv), self.lines.append)

    def test_pair_prints_a_qr_code_and_the_addresses(self):
        with mock.patch.object(cli.network, "reachable_hosts", return_value=["100.64.0.7"]):
            code = self.main("pair", "--port", "9000")

        text = "\n".join(self.lines)
        self.assertEqual(code, 0)
        self.assertIn("█", text)
        self.assertIn("100.64.0.7:9000", text)
        self.assertNotIn("jarvis://", text, "le code ne s'affiche en clair que sans QR")
        self.assertTrue(PairingCodes(Path(self._temp.name) / "pairing.json").pending())

    def test_pair_can_also_print_the_link_to_paste(self):
        with mock.patch.object(cli.network, "reachable_hosts", return_value=["100.64.0.7"]):
            self.main("pair", "--link")

        link = next(line.split(" : ", 1)[1] for line in self.lines if line.startswith("Lien"))
        self.assertEqual(parse_pairing_uri(link)["hosts"], ["100.64.0.7"])
        self.assertIn("█", "\n".join(self.lines))

    def test_pair_without_network(self):
        with mock.patch.object(cli.network, "reachable_hosts", return_value=[]):
            code = self.main("pair")

        self.assertEqual(code, 1)
        self.assertFalse((Path(self._temp.name) / "pairing.json").exists())

    def test_devices_and_revoke(self):
        from jarvis.gateway.devices import DeviceStore

        self.assertEqual(self.main("devices"), 0)
        store = DeviceStore(Path(self._temp.name) / "devices.json")
        device, token = store.add("Galaxy S24")
        store.authenticate(token)
        self.assertEqual(self.main("devices"), 0)
        self.assertEqual(self.main("revoke", device.id), 0)
        self.assertEqual(self.main("revoke", device.id), 1)

        self.assertEqual(self.lines[0], "Aucun telephone appaire.")
        self.assertIn("Galaxy S24", self.lines[1])
        self.assertIn(device.id, self.lines[1])
        self.assertNotIn("jamais", self.lines[1])
        self.assertNotIn(token, "\n".join(self.lines))

    def test_serve_is_dispatched_to_the_runner(self):
        with mock.patch.object(runner, "serve", return_value=0) as serve:
            code = self.main("serve", "--host", "127.0.0.1", "--port", "9001")

            self.main("serve", "--demo")

        self.assertEqual(code, 0)
        self.assertEqual(serve.call_args_list[0].args[1:3], ("127.0.0.1", 9001))
        self.assertEqual(
            [call.kwargs for call in serve.call_args_list], [{"demo": False}, {"demo": True}]
        )

    def test_port_comes_from_the_environment_when_valid(self):
        with mock.patch.dict(os.environ, {"JARVIS_GATEWAY_PORT": "9100"}):
            self.assertEqual(cli.default_port(), 9100)
        with mock.patch.dict(os.environ, {"JARVIS_GATEWAY_PORT": "abc"}):
            self.assertEqual(cli.default_port(), 8765)

    def test_qr_rendering_degrades_without_the_library(self):
        import builtins

        real_import = builtins.__import__

        def no_segno(name, *args, **kwargs):
            if name == "segno":
                raise ImportError(name)
            return real_import(name, *args, **kwargs)

        with mock.patch.object(builtins, "__import__", no_segno):
            self.assertEqual(cli.render_qr("jarvis://pair?v=1"), "")
        self.assertIn("█", cli.render_qr("jarvis://pair?v=1"))

    def test_server_name_has_no_domain(self):
        with mock.patch("socket.gethostname", return_value="kevins-mac.home"):
            self.assertEqual(cli.server_name(), "kevins-mac")
        with mock.patch("socket.gethostname", return_value=""):
            self.assertEqual(cli.server_name(), "Mac")


if __name__ == "__main__":
    unittest.main()
