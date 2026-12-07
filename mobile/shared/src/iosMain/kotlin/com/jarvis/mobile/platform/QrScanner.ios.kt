package com.jarvis.mobile.platform

import androidx.compose.runtime.Composable

/**
 * No scanner inside the iOS app yet: the iPhone's own camera reads the QR code and opens the app
 * with its jarvis://pair link, or the link is pasted.
 */
@Composable
actual fun rememberQrScanner(): QrScanner? = null
