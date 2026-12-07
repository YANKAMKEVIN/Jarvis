package com.jarvis.mobile.ui.conversation

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.rememberCoroutineScope
import com.jarvis.mobile.platform.DictationResult
import com.jarvis.mobile.platform.rememberDictation
import com.jarvis.mobile.platform.rememberSpeaker
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.SpokenUi
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.dictation_prompt
import com.jarvis.mobile.resources.spoken_confirmation
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.launch
import org.jetbrains.compose.resources.stringResource

/**
 * Wires the phone's voice to the conversation: reads aloud what [spoken] emits, and returns what
 * the microphone button does, or null when this phone cannot listen.
 */
@Composable
internal fun rememberVoice(spoken: Flow<SpokenUi>, onEvent: (ConversationEvent) -> Unit): (() -> Unit)? {
    val dictation = rememberDictation()
    val speaker = rememberSpeaker()
    val scope = rememberCoroutineScope()
    val prompt = stringResource(Res.string.dictation_prompt)
    val confirmationWords = stringResource(Res.string.spoken_confirmation)
    LaunchedEffect(spoken, speaker, confirmationWords) {
        spoken.collect { speaker?.speak(it.words(confirmationWords)) }
    }
    if (dictation == null) return null
    return {
        // Jarvis stops talking as soon as its owner wants to speak.
        speaker?.stop()
        scope.launch { dictation.listen(prompt).toEvent()?.let(onEvent) }
    }
}

/** What a finished dictation asks of the conversation; nothing when the owner gave up. */
internal fun DictationResult.toEvent(): ConversationEvent? = when (this) {
    is DictationResult.Heard -> ConversationEvent.Dictated(text)
    DictationResult.Cancelled -> null
    DictationResult.Unavailable -> ConversationEvent.DictationUnavailable
}

internal fun SpokenUi.words(confirmationWords: String): String = when (this) {
    is SpokenUi.Words -> text
    SpokenUi.ConfirmationNeeded -> confirmationWords
}
