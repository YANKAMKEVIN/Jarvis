package com.jarvis.mobile.platform

import androidx.compose.runtime.Composable
import kotlinx.coroutines.flow.Flow

/** What happens while the phone listens to one sentence. */
sealed interface DictationEvent {
    /** The microphone is open: the owner can speak. */
    data object Ready : DictationEvent

    /** How loud the voice is right now, from 0 (silence) to 1. */
    data class Level(val level: Float) : DictationEvent

    /** What has been understood so far; replaced by each new one. */
    data class Partial(val text: String) : DictationEvent

    /** The whole sentence. Ends the listening. */
    data class Heard(val text: String) : DictationEvent

    /** Silence, or nothing that could be understood. Ends the listening. */
    data object NothingHeard : DictationEvent

    /** The owner refused the microphone. Ends the listening. */
    data object Denied : DictationEvent

    /** This phone has no speech recognition. Ends the listening. */
    data object Unavailable : DictationEvent

    /** The recognition gave up (no network, busy service). Ends the listening. */
    data object Failed : DictationEvent
}

fun interface Dictation {
    /** Listens to one sentence while collected; cancelling the collection closes the microphone. */
    fun listen(): Flow<DictationEvent>
}

/** The platform's speech recognition, or null where the app has none: requests are then typed. */
@Composable
expect fun rememberDictation(): Dictation?
