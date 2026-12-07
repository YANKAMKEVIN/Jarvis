package com.jarvis.mobile.platform

import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.SpeechRecognizer
import kotlinx.coroutines.channels.SendChannel

/** Turns the recogniser's callbacks into [DictationEvent]s, and closes the flow on the last one. */
internal class DictationListener(private val events: SendChannel<DictationEvent>) : RecognitionListener {
    override fun onReadyForSpeech(params: Bundle?) {
        events.trySend(DictationEvent.Ready)
    }

    override fun onRmsChanged(rmsdB: Float) {
        events.trySend(DictationEvent.Level(levelOf(rmsdB)))
    }

    override fun onPartialResults(partialResults: Bundle?) {
        partialResults.sentence()?.let { events.trySend(DictationEvent.Partial(it)) }
    }

    override fun onResults(results: Bundle?) {
        end(results.sentence()?.let { DictationEvent.Heard(it) } ?: DictationEvent.NothingHeard)
    }

    override fun onError(error: Int) {
        end(
            when (error) {
                SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> DictationEvent.NothingHeard
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> DictationEvent.Denied
                else -> DictationEvent.Failed
            },
        )
    }

    override fun onBeginningOfSpeech() = Unit

    override fun onEndOfSpeech() = Unit

    override fun onBufferReceived(buffer: ByteArray?) = Unit

    override fun onEvent(eventType: Int, params: Bundle?) = Unit

    private fun end(last: DictationEvent) {
        events.trySend(last)
        events.close()
    }
}

private fun Bundle?.sentence(): String? =
    this?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim()?.takeIf { it.isNotEmpty() }

/** The recogniser reports loudness from about -2 dB (silence) to 10 dB (a loud voice). */
internal fun levelOf(rmsdB: Float): Float = ((rmsdB - QUIET_DB) / (LOUD_DB - QUIET_DB)).coerceIn(0f, 1f)

private const val QUIET_DB = -2f
private const val LOUD_DB = 10f
