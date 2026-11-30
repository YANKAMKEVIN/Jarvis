"""Shared fakes for the desktop live runtime tests: session, audio, closeables and polling."""

import asyncio
from types import SimpleNamespace as NS


class FakeSession:
    def __init__(self, mode="ok"):
        self.mode = mode
        self.input, self.output = NS(audio=None), NS(audio=None)
        self.handlers = {}
        self.closed = False
        self.interrupts = 0

    def on(self, name, callback):
        self.handlers[name] = callback

    async def start(self, **kwargs):
        assert kwargs["record"] is False
        if self.mode == "blocked":
            await asyncio.Event().wait()
        if self.mode == "failure":
            raise RuntimeError("SECRET_PROVIDER_PAYLOAD")
        self.handlers["agent_state_changed"](NS(new_state="listening"))

    def generate_reply(self, **kwargs):
        for role, text in (("user", "Bonjour"), ("assistant", "Bonsoir !")):
            self.handlers["conversation_item_added"](
                NS(item=NS(role=role, text_content=text, interrupted=False))
            )

    async def interrupt(self):
        self.interrupts += 1

    async def aclose(self):
        self.closed = True


class FakeAudio:
    def __init__(self, failure=False):
        self.input, self.output = object(), object()
        self.mic_open = self.opened = self.closed = False
        self.failure = failure
        self.cues = []
        self.cue_cleared = False

    def play_cue(self, kind):
        self.cues.append(kind)

    def clear_cue(self):
        self.cue_cleared = True

    def open(self, microphone=True):
        self.opened = True
        self.mic_open = microphone
        if self.failure:
            raise RuntimeError("PRIVATE_AUDIO_DETAILS")

    def set_microphone(self, enabled):
        self.mic_open = enabled

    def close(self):
        self.closed = True
        self.mic_open = False


class FakeCloseable:
    def __init__(self, fail=False):
        self.closed = False
        self.fail = fail

    async def aclose(self):
        self.closed = True
        if self.fail:
            raise RuntimeError("SECRET_CLOSE_PAYLOAD")


def components(mode="ok", audio_failure=False, close_failure=False):
    return NS(
        session=FakeSession(mode),
        audio=FakeAudio(audio_failure),
        model=FakeCloseable(),
        assistant=NS(registry=FakeCloseable(close_failure)),
    )


async def until(predicate):
    for _ in range(100):
        if predicate():
            return
        await asyncio.sleep(0.005)
    assert predicate()


class TurnRegistry(FakeCloseable):
    def __init__(self):
        super().__init__()
        from jarvis.live.confirmation import PendingActionStore

        self.pending_actions = PendingActionStore()

    def note_user_turn(self):
        self.pending_actions.note_user_turn()
