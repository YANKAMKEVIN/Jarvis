package com.jarvis.mobile.platform

import androidx.compose.runtime.Composable

/** No listening inside the iOS app yet: the keyboard's own microphone key dictates into the field. */
@Composable
actual fun rememberDictation(): Dictation? = null
