package com.jarvis.mobile.domain.usecase

import com.jarvis.mobile.domain.model.PairedGateway
import com.jarvis.mobile.domain.repository.ConversationRepository
import com.jarvis.mobile.domain.repository.PairingRepository
import kotlinx.coroutines.flow.StateFlow

class LoadPairedGatewayUseCase(private val repository: PairingRepository) {
    suspend operator fun invoke(): PairedGateway? = repository.load()
}

class ObservePairedGatewayUseCase(private val repository: PairingRepository) {
    operator fun invoke(): StateFlow<PairedGateway?> = repository.gateway
}

/** Forgets the Mac on this phone, along with the conversation it showed. */
class UnpairUseCase(
    private val pairing: PairingRepository,
    private val conversation: ConversationRepository,
) {
    suspend operator fun invoke() {
        pairing.unpair()
        conversation.clear()
    }
}
