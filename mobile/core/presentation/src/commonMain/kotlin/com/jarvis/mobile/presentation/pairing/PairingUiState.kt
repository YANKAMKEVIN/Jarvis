package com.jarvis.mobile.presentation.pairing

data class PairingUiState(
    /** The pairing link typed or pasted, when the QR code cannot be scanned. */
    val link: String = "",
    val isPairing: Boolean = false,
    val error: PairingErrorUi? = null,
) {
    val canSubmit: Boolean get() = link.isNotBlank() && !isPairing
}

enum class PairingErrorUi {
    INVALID_LINK,
    INVALID_CODE,
    UNREACHABLE,
    TOO_MANY_ATTEMPTS,
    SCAN_FAILED,
    UNEXPECTED,
}

sealed interface PairingEvent {
    data class LinkChanged(val text: String) : PairingEvent

    data object SubmitClicked : PairingEvent

    /** The camera read a QR code. */
    data class CodeScanned(val content: String) : PairingEvent

    /** The scanner could not start or read anything usable. */
    data object ScanFailed : PairingEvent

    data object ErrorDismissed : PairingEvent
}
