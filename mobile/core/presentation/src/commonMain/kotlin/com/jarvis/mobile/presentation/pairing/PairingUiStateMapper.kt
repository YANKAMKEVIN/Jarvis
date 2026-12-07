package com.jarvis.mobile.presentation.pairing

import com.jarvis.mobile.domain.model.AppError

fun AppError.toPairingError(): PairingErrorUi = when (this) {
    AppError.InvalidLink -> PairingErrorUi.INVALID_LINK
    AppError.InvalidCode -> PairingErrorUi.INVALID_CODE
    AppError.Unreachable -> PairingErrorUi.UNREACHABLE
    AppError.TooManyAttempts -> PairingErrorUi.TOO_MANY_ATTEMPTS
    else -> PairingErrorUi.UNEXPECTED
}
