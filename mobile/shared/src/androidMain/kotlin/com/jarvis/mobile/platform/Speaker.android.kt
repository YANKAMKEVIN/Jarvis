package com.jarvis.mobile.platform

import android.content.Context
import android.speech.tts.TextToSpeech
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import java.util.Locale

@Composable
actual fun rememberSpeaker(): Speaker? {
    val context = LocalContext.current.applicationContext
    val speaker = remember(context) { SystemSpeaker(context) }
    DisposableEffect(speaker) { onDispose { speaker.release() } }
    return speaker
}

/** The phone's own text-to-speech engine, in French. Everything happens on the main thread. */
private class SystemSpeaker(context: Context) : Speaker {
    private var isReady = false
    private var isReleased = false

    /** What was asked before the engine finished starting. */
    private var waiting: String? = null
    private val engine = TextToSpeech(context) { status -> onStarted(status) }

    private fun onStarted(status: Int) {
        if (status != TextToSpeech.SUCCESS || isReleased) return
        engine.setLanguage(Locale.FRENCH)
        isReady = true
        waiting?.let(::speak)
        waiting = null
    }

    override fun speak(text: String) {
        if (isReleased) return
        if (isReady) engine.speak(text, TextToSpeech.QUEUE_FLUSH, null, UTTERANCE_ID) else waiting = text
    }

    override fun stop() {
        waiting = null
        if (isReady && !isReleased) engine.stop()
    }

    fun release() {
        isReleased = true
        waiting = null
        engine.shutdown()
    }
}

private const val UTTERANCE_ID = "jarvis-reply"
