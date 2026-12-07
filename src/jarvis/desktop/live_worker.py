"""Qt bridge; asyncio and all Live SDK objects stay on this worker thread."""

import asyncio

from PySide6.QtCore import QThread, Signal

from jarvis.desktop.live_runtime import LiveRuntime


class LiveWorker(QThread):
    event = Signal(object)

    def __init__(self, parent=None, runtime_factory=LiveRuntime):
        super().__init__(parent)
        self.runtime = runtime_factory(self.event.emit)

    def run(self):
        try:
            asyncio.run(self.runtime.run())
        except Exception:
            self.event.emit(
                {
                    "type": "state",
                    "state": "error",
                    "mic_open": False,
                    "message": "La session vocale n’a pas pu se fermer correctement. Vérifiez les actions en cours avant de réessayer.",
                }
            )

    def stop(self):
        self.runtime.stop()

    def set_muted(self, muted):
        self.runtime.set_muted(muted)

    def set_push_to_talk(self, enabled):
        self.runtime.set_push_to_talk(enabled)

    def set_wake_word(self, enabled):
        self.runtime.set_wake_word(enabled)

    def finish_push_to_talk(self):
        self.runtime.finish_push_to_talk()

    def interrupt(self):
        self.runtime.interrupt()

    def run_routine(self, name):
        return self.runtime.run_routine(name)

    def announce(self, message):
        return self.runtime.announce(message)

    def set_sounds(self, enabled):
        self.runtime.set_sounds(enabled)

    def play_dance_music(self, seconds):
        return self.runtime.play_dance_music(seconds)

    def stop_dance_music(self):
        self.runtime.stop_dance_music()

    def cancel_task(self, task_id=None):
        return self.runtime.cancel_task(task_id)

    def set_profile(self, profile):
        self.runtime.set_profile(profile)

    def request_action(self, name, arguments):
        return self.runtime.request_action(name, arguments)

    def send_text(self, text):
        return self.runtime.send_text(text)

    def resolve_pending(self, token, confirm):
        return self.runtime.resolve_pending(token, confirm)

    def set_voice(self, voice):
        self.runtime.set_voice(voice)

    def set_devices(self, input_choice, output_choice):
        self.runtime.set_devices(input_choice, output_choice)
