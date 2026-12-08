"""Shared fakes for the gateway tests: a scriptable backend and a paired client."""

import asyncio

from aiohttp.test_utils import TestClient, TestServer

from jarvis.gateway.devices import DeviceStore
from jarvis.gateway.pairing import PairingCodes
from jarvis.gateway.protocol import ActionResult, Outcome, Progress, StartResult
from jarvis.gateway.server import create_app
from jarvis.gateway.service import GatewayService


class FakeBackend:
    """Missions end when the test calls finish(); every call is recorded."""

    def __init__(self):
        self.user_turns = 0
        self.goals = []
        self.cancelled = []
        self.confirmed = []
        self.rejected = []
        self.progress = {}
        self.read_only = False
        self.start_error = None
        self.confirm_result = ActionResult(True, "Message envoye.")
        self._results = {}

    def note_user_turn(self):
        self.user_turns += 1

    def start_mission(self, goal):
        if self.start_error is not None:
            return StartResult(False, error_code=self.start_error, message="Refuse.")
        self.goals.append(goal)
        mission_id = f"m{len(self.goals)}"
        self._results[mission_id] = asyncio.get_running_loop().create_future()
        return StartResult(True, mission_id=mission_id)

    def finish(self, mission_id, outcome):
        self._results[mission_id].set_result(outcome)

    def crash(self, mission_id):
        self._results[mission_id].set_exception(RuntimeError("boom"))

    async def wait_mission(self, mission_id):
        return await self._results[mission_id]

    def mission_progress(self, mission_id):
        return self.progress.get(mission_id)

    def cancel_mission(self, mission_id):
        self.cancelled.append(mission_id)
        self.finish(mission_id, Outcome("cancelled", "Mission annulee."))
        return True

    async def confirm(self, token):
        self.confirmed.append((token, self.user_turns))
        return self.confirm_result

    async def cancel_pending(self, token):
        self.rejected.append(token)
        return ActionResult(True, "Action annulee, rien n'a ete envoye.")

    def safe_mode(self):
        return self.read_only


async def settle(turns=5):
    """Let watchers and callbacks run."""
    for _ in range(turns):
        await asyncio.sleep(0)


async def until(predicate, timeout=5.0):
    """Wait for a condition that depends on real I/O or worker threads."""
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("condition jamais atteinte")
        await asyncio.sleep(0.01)


class Harness:
    """The gateway app behind an in-process test client, with one paired phone."""

    def __init__(self, tempdir, backend=None, limiter=None, addresses=None):
        self.backend = backend if backend is not None else FakeBackend()
        self.service = GatewayService(self.backend, progress_interval=0.01)
        self.devices = DeviceStore(tempdir / "devices.json")
        self.pairing = PairingCodes(tempdir / "pairing.json")
        self.app = create_app(
            self.service,
            self.devices,
            self.pairing,
            server_name="Mac de test",
            limiter=limiter,
            addresses=addresses,
        )
        self.client = None
        self.token = None

    async def __aenter__(self):
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()
        _, self.token = self.devices.add("Telephone de test")
        return self

    async def __aexit__(self, *exc):
        await self.service.aclose()
        await self.client.close()

    @property
    def auth(self):
        return {"Authorization": f"Bearer {self.token}"}

    async def call(self, method, path, body=None, headers=None):
        response = await self.client.request(
            method, path, json=body, headers=self.auth if headers is None else headers
        )
        return response.status, await response.json()
