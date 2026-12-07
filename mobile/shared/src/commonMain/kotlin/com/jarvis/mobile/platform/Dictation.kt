package com.jarvis.mobile.platform

import androidx.compose.runtime.Composable

sealed interface DictationResult {
    data class Heard(val text: String) : DictationResult

    /** The owner closed the listening screen, or said nothing. */
    data object Cancelled : DictationResult

    /** This phone has no speech recognition to open. */
    data object Unavailable : DictationResult
}

fun interface Dictation {
    /** Listens to one sentence. [prompt] is what the listening screen shows. */
    suspend fun listen(prompt: String): DictationResult
}

/** The platform's speech recognition, or null where the app has none: requests are then typed. */
@Composable
expect fun rememberDictation(): Dictation?
