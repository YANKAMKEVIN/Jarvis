package com.jarvis.mobile.platform

import androidx.compose.runtime.Composable

sealed interface QrScanResult {
    data class Read(val content: String) : QrScanResult

    /** The owner closed the scanner without reading anything. */
    data object Cancelled : QrScanResult

    data object Failed : QrScanResult
}

fun interface QrScanner {
    suspend fun scan(): QrScanResult
}

/** The platform's QR code scanner, or null where the app has none: the pairing link is then pasted. */
@Composable
expect fun rememberQrScanner(): QrScanner?
