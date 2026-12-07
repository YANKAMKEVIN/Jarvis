package com.jarvis.mobile.platform

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Pairing links the system hands to the app: the Mac's QR code read by the phone's own camera opens
 * Jarvis with its jarvis://pair link. The pairing screen takes the link from here.
 */
class IncomingLinks {
    private val pending = MutableStateFlow<String?>(null)
    val link: StateFlow<String?> = pending.asStateFlow()

    fun offer(link: String) {
        pending.value = link
    }

    fun consume() {
        pending.value = null
    }
}
