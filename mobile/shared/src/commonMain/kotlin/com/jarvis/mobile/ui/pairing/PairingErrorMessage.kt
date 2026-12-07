package com.jarvis.mobile.ui.pairing

import androidx.compose.runtime.Composable
import com.jarvis.mobile.presentation.pairing.PairingErrorUi
import com.jarvis.mobile.resources.Res
import com.jarvis.mobile.resources.pairing_error_invalid_code
import com.jarvis.mobile.resources.pairing_error_invalid_link
import com.jarvis.mobile.resources.pairing_error_scan_failed
import com.jarvis.mobile.resources.pairing_error_too_many_attempts
import com.jarvis.mobile.resources.pairing_error_unexpected
import com.jarvis.mobile.resources.pairing_error_unreachable
import org.jetbrains.compose.resources.stringResource

@Composable
internal fun PairingErrorUi.message(): String = stringResource(
    when (this) {
        PairingErrorUi.INVALID_LINK -> Res.string.pairing_error_invalid_link
        PairingErrorUi.INVALID_CODE -> Res.string.pairing_error_invalid_code
        PairingErrorUi.UNREACHABLE -> Res.string.pairing_error_unreachable
        PairingErrorUi.TOO_MANY_ATTEMPTS -> Res.string.pairing_error_too_many_attempts
        PairingErrorUi.SCAN_FAILED -> Res.string.pairing_error_scan_failed
        PairingErrorUi.UNEXPECTED -> Res.string.pairing_error_unexpected
    },
)
