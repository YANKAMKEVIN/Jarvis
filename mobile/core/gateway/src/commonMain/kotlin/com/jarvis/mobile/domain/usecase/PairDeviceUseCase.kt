package com.jarvis.mobile.domain.usecase

import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.PairedGateway
import com.jarvis.mobile.domain.repository.PairingRepository

/** Pairs this phone with the Mac whose QR code or link was read. */
class PairDeviceUseCase(
    private val parseLink: ParsePairingLinkUseCase,
    private val repository: PairingRepository,
) {
    suspend operator fun invoke(rawLink: String, deviceName: String): AppResult<PairedGateway> =
        when (val link = parseLink(rawLink)) {
            is AppResult.Failure -> link
            is AppResult.Success -> repository.pair(link.value, deviceName.trim().ifEmpty { DEFAULT_NAME })
        }

    private companion object {
        const val DEFAULT_NAME = "Téléphone"
    }
}
