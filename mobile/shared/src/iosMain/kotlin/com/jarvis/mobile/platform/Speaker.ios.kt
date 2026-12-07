package com.jarvis.mobile.platform

import androidx.compose.runtime.Composable

/** Nothing is read aloud on iOS yet: without dictation no request is ever a spoken one. */
@Composable
actual fun rememberSpeaker(): Speaker? = null
