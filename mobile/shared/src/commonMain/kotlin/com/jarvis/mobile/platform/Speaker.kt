package com.jarvis.mobile.platform

import androidx.compose.runtime.Composable

interface Speaker {
    /** Says [text] aloud, instead of whatever was being said. */
    fun speak(text: String)

    fun stop()
}

/** The platform's voice, or null where the app has none: answers are then only shown. */
@Composable
expect fun rememberSpeaker(): Speaker?
