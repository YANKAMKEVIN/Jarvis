"""Opening, switching and closing LocalAudio's PortAudio streams, and their health check."""

from __future__ import annotations

from jarvis.desktop import live_audio as _live_audio  # late lookups: patchable, no cycle
from jarvis.desktop.devices import AudioDeviceError


class LocalAudioStreams:
    """Methods of LocalAudio; relies on the attributes it sets up."""

    def check_health(self):
        now = self.clock()
        if now - self.last_default_check >= 2:
            self.last_default_check = now
            defaults = self.read_defaults()
            if defaults is not None and self.default_snapshot is not None:
                if (self.input_device is None and defaults[0] != self.default_snapshot[0]) or (
                    self.output_device is None and defaults[1] != self.default_snapshot[1]
                ):
                    raise AudioDeviceError(
                        "Le périphérique système a changé. Reconnexion audio nécessaire."
                    )
        try:
            healthy = (
                self.speaker is not None
                and self.speaker.active
                and (not self.mic_open or (self.microphone is not None and self.microphone.active))
            )
        except Exception:
            healthy = False
        if not healthy:
            raise AudioDeviceError(
                "Un périphérique audio s’est arrêté. Vérifiez sa connexion et les choix dans Réglages."
            )
        if (
            self.last_output_callback is not None
            and now - self.last_output_callback > _live_audio.CALLBACK_TIMEOUT_SECONDS
        ):
            raise AudioDeviceError(
                "La sortie audio ne fournit plus de données. Reconnexion audio nécessaire."
            )
        if (
            self.mic_open
            and self.last_input_callback is not None
            and now - self.last_input_callback > _live_audio.CALLBACK_TIMEOUT_SECONDS
        ):
            raise AudioDeviceError(
                "Le microphone ne fournit plus de données. Reconnexion audio nécessaire."
            )

    def open(self, microphone=True):
        self.default_snapshot = self.read_defaults()
        # Voice processing follows the system devices only: an explicit choice
        # in Réglages keeps PortAudio and the half-duplex guard.
        if self.echo_cancel_factory and self.input_device is None and self.output_device is None:
            engine = None
            try:
                engine = self.echo_cancel_factory()
                self.streams = engine
                self.echo_cancelled = True
                self._open_streams(microphone)
                return
            except Exception as error:
                self.echo_cancel_error = f"{type(error).__name__}: {error}"
                _live_audio.logger.warning(
                    "Echo cancellation unavailable, half duplex kept: %s", self.echo_cancel_error
                )
                self.echo_cancelled = False
                self._close_streams()
                if engine is not None:
                    try:
                        engine.shutdown()
                    except Exception:
                        pass
                self.streams = self.devices
        try:
            self._open_streams(microphone)
        except Exception:
            self.close()
            raise

    def _open_streams(self, microphone):
        self.speaker = self.streams.RawOutputStream(
            device=self.output_device,
            samplerate=_live_audio.SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=_live_audio.BLOCK_SAMPLES,
            callback=self._output_callback,
        )
        self.last_output_callback = self.clock()
        self.speaker.start()
        if microphone:
            self.set_microphone(True)

    def set_microphone(self, enabled):
        if enabled:
            self.input.clear()
            try:
                if self.microphone is None:
                    self.microphone = self.streams.RawInputStream(
                        device=self.input_device,
                        samplerate=_live_audio.SAMPLE_RATE,
                        channels=1,
                        dtype="int16",
                        blocksize=_live_audio.BLOCK_SAMPLES,
                        callback=self._input_callback,
                    )
                self.last_input_callback = self.clock()
                self.microphone.start()
                self.mic_open = True
            except Exception:
                self.mic_open = False
                if self.microphone is not None:
                    self.microphone.close()
                    self.microphone = None
                raise
        else:
            self.mic_open = False  # Stop capture before asking PortAudio to stop.
            if self.microphone is not None:
                self.microphone.stop()
            self.input.clear()

    def finish_push_to_talk(self):
        # Close the single capture stream first, retain its final queued frames,
        # then send a bounded synthetic silence tail to Gemini's turn detector.
        with self.capture_lock:
            was_open = self.mic_open
            self.mic_open = False
        if self.microphone is not None:
            self.microphone.stop()
        if was_open:
            self.input.tail_frames = 45

    def close(self):
        self.mic_open = False
        if self.wake is not None:
            self.wake.close()
        self.clear_cue()
        self.stop_music()
        self.input.closed = True
        self.input.clear()
        self.output.closed = True
        self.output.clear_buffer()
        if self._close_streams():
            raise RuntimeError("Audio device cleanup failed") from None

    def _close_streams(self):
        failures = []
        for name in ("microphone", "speaker"):
            stream = getattr(self, name)
            if stream is not None:
                try:
                    stream.abort()
                except Exception:
                    pass
                try:
                    stream.close()
                except Exception as error:
                    failures.append(error)
                finally:
                    setattr(self, name, None)
        return failures
