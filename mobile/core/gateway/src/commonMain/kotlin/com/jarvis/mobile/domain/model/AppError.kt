package com.jarvis.mobile.domain.model

/** Every way a request to the Mac can fail, as the app distinguishes them. */
sealed interface AppError {
    /** The Mac could not be reached, or it is not the Mac this phone was paired with. */
    data object Unreachable : AppError

    /** The Mac no longer knows this phone: it must be paired again. */
    data object Unauthorized : AppError

    /** No Mac is paired with this phone yet. */
    data object NotPaired : AppError

    /** The scanned or pasted text is not a Jarvis pairing link. */
    data object InvalidLink : AppError

    /** The pairing code is wrong, already used or expired. */
    data object InvalidCode : AppError

    data object TooManyAttempts : AppError

    data object EmptyText : AppError

    data object TextTooLong : AppError

    /** Jarvis understood the request and refused it, with its own explanation. */
    data class Rejected(val code: String, val message: String) : AppError

    /** The Mac answered something this version of the app does not understand. */
    data object Unexpected : AppError
}
