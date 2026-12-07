package com.jarvis.mobile.domain.usecase

import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.repository.ConversationRepository
import kotlinx.coroutines.flow.StateFlow

class ObserveExchangesUseCase(private val repository: ConversationRepository) {
    operator fun invoke(): StateFlow<List<Exchange>> = repository.exchanges
}

class ObserveConnectionUseCase(private val repository: ConversationRepository) {
    operator fun invoke(): StateFlow<ConnectionState> = repository.connection
}

/** Follows the Mac until cancelled; returns only when the Mac refuses this phone. */
class SyncConversationUseCase(private val repository: ConversationRepository) {
    suspend operator fun invoke(): AppResult.Failure = repository.sync()
}

/** Lets Jarvis run the action it prepared. */
class ConfirmActionUseCase(private val repository: ConversationRepository) {
    suspend operator fun invoke(exchangeId: String): AppResult<Exchange> = repository.confirm(exchangeId)
}

/** Discards the action Jarvis prepared: nothing is sent. */
class RejectActionUseCase(private val repository: ConversationRepository) {
    suspend operator fun invoke(exchangeId: String): AppResult<Exchange> = repository.reject(exchangeId)
}

class CancelRequestUseCase(private val repository: ConversationRepository) {
    suspend operator fun invoke(exchangeId: String): AppResult<Exchange> = repository.cancel(exchangeId)
}
