package com.jarvis.mobile.ui.conversation

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.jarvis.mobile.platform.Dictation
import com.jarvis.mobile.platform.DictationEvent
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/** What the listening screen shows. */
data class ListeningUi(
    /** False until the microphone is really open. */
    val isReady: Boolean = false,
    /** What has been understood so far. */
    val transcript: String = "",
)

/**
 * One listening at a time: follows the phone's speech recognition, exposes what the listening
 * screen shows, and hands the sentence (or the reason there is none) to the conversation.
 */
internal class VoiceSession(
    private val dictation: Dictation,
    private val scope: CoroutineScope,
    private val onEvent: (ConversationEvent) -> Unit,
    /** Called as listening starts: Jarvis stops talking when its owner wants to speak. */
    private val onStart: () -> Unit = {},
) {
    /** Null when not listening. */
    var listening: ListeningUi? by mutableStateOf(null)
        private set

    /** Loudness of the voice, 0 to 1. Read while drawing, so it never recomposes the screen. */
    var level: Float by mutableFloatStateOf(0f)
        private set

    private var job: Job? = null

    fun start() {
        if (job?.isActive == true) return
        onStart()
        listening = ListeningUi()
        job = scope.launch {
            try {
                dictation.listen().collect(::follow)
            } finally {
                listening = null
                level = 0f
            }
        }
    }

    /** The owner gave up: closes the microphone and sends nothing. */
    fun stop() {
        job?.cancel()
    }

    private fun follow(event: DictationEvent) {
        when (event) {
            DictationEvent.Ready -> listening = listening?.copy(isReady = true)
            is DictationEvent.Level -> level = event.level
            is DictationEvent.Partial -> listening = listening?.copy(isReady = true, transcript = event.text)
            is DictationEvent.Heard -> onEvent(ConversationEvent.Dictated(event.text))
            DictationEvent.NothingHeard -> Unit
            DictationEvent.Denied -> onEvent(ConversationEvent.MicrophoneDenied)
            DictationEvent.Unavailable -> onEvent(ConversationEvent.DictationUnavailable)
            DictationEvent.Failed -> onEvent(ConversationEvent.DictationFailed)
        }
    }
}
