package com.jarvis.mobile.ui.conversation

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import com.jarvis.mobile.platform.rememberDictation
import com.jarvis.mobile.platform.rememberSpeaker
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.SpokenUi
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.spoken_confirmation
import kotlinx.coroutines.flow.Flow
import org.jetbrains.compose.resources.stringResource

/**
 * Wires the phone's voice to the conversation: reads aloud what [spoken] emits, and returns the
 * listening the microphone button starts, or null when this phone cannot listen.
 */
@Composable
internal fun rememberVoice(spoken: Flow<SpokenUi>, onEvent: (ConversationEvent) -> Unit): VoiceSession? {
    val dictation = rememberDictation()
    val speaker = rememberSpeaker()
    val scope = rememberCoroutineScope()
    val currentOnEvent = rememberUpdatedState(onEvent)
    val confirmationWords = stringResource(Res.string.spoken_confirmation)
    LaunchedEffect(spoken, speaker, confirmationWords) {
        spoken.collect { speaker?.speak(it.words(confirmationWords)) }
    }
    return remember(dictation, speaker, scope) {
        dictation?.let { VoiceSession(it, scope, onEvent = { event -> currentOnEvent.value(event) }, onStart = { speaker?.stop() }) }
    }
}

internal fun SpokenUi.words(confirmationWords: String): String = when (this) {
    is SpokenUi.Words -> text
    SpokenUi.ConfirmationNeeded -> confirmationWords
}
