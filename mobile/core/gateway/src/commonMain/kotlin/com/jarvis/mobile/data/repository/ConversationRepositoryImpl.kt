package com.jarvis.mobile.data.repository

import com.jarvis.mobile.data.mapper.toDomain
import com.jarvis.mobile.data.remote.Endpoint
import com.jarvis.mobile.data.remote.ExchangeAction
import com.jarvis.mobile.data.remote.ExchangeDto
import com.jarvis.mobile.data.remote.GatewayApi
import com.jarvis.mobile.data.remote.GatewayException
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.model.GatewayEvent
import com.jarvis.mobile.domain.repository.ConversationRepository
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlin.time.Duration
import kotlin.time.Duration.Companion.seconds

class ConversationRepositoryImpl(
    private val api: GatewayApi,
    private val session: GatewaySession,
    private val retryDelays: List<Duration> = DEFAULT_RETRY_DELAYS,
) : ConversationRepository {
    private val exchangeState = MutableStateFlow<List<Exchange>>(emptyList())
    private val connectionState = MutableStateFlow(ConnectionState.CONNECTING)

    override val exchanges: StateFlow<List<Exchange>> = exchangeState.asStateFlow()
    override val connection: StateFlow<ConnectionState> = connectionState.asStateFlow()

    override suspend fun sync(): AppResult.Failure {
        var failures = 0
        while (true) {
            try {
                session.call { endpoint ->
                    follow(endpoint) { failures = 0 }
                }
            } catch (failure: GatewayException) {
                if (failure.error == AppError.Unauthorized || failure.error == AppError.NotPaired) {
                    connectionState.value = ConnectionState.OFFLINE
                    return AppResult.Failure(failure.error)
                }
            }
            // Reached on a failure and when the Mac closes the stream (restart, lagging phone).
            connectionState.value = ConnectionState.OFFLINE
            delay(retryDelays[failures.coerceAtMost(retryDelays.lastIndex)])
            failures++
        }
    }

    /** Loads the conversation, then applies the Mac's events until the stream ends. */
    private suspend fun follow(endpoint: Endpoint, onConnected: () -> Unit) {
        var since = reload(endpoint)
        connectionState.value = ConnectionState.ONLINE
        onConnected()
        api.events(endpoint, since).collect { dto ->
            when (val event = dto.toDomain()) {
                is GatewayEvent.ExchangeChanged -> if (event.seq > since) {
                    upsert(event.exchange)
                    since = event.seq
                }
                is GatewayEvent.Resync -> since = reload(endpoint)
                null -> Unit
            }
        }
    }

    private suspend fun reload(endpoint: Endpoint): Long {
        val list = api.exchanges(endpoint)
        exchangeState.value = list.exchanges.map(ExchangeDto::toDomain).sortedBy { it.createdAtEpochMillis }
        return list.lastSeq
    }

    override suspend fun send(text: String) = request { api.send(it, text) }

    override suspend fun confirm(exchangeId: String) = request { api.act(it, exchangeId, ExchangeAction.CONFIRM) }

    override suspend fun reject(exchangeId: String) = request { api.act(it, exchangeId, ExchangeAction.REJECT) }

    override suspend fun cancel(exchangeId: String) = request { api.act(it, exchangeId, ExchangeAction.CANCEL) }

    override suspend fun answer(exchangeId: String, text: String) = request { api.answer(it, exchangeId, text) }

    override fun clear() {
        exchangeState.value = emptyList()
        connectionState.value = ConnectionState.CONNECTING
    }

    private suspend fun request(block: suspend (Endpoint) -> ExchangeDto): AppResult<Exchange> =
        try {
            val exchange = session.call(block).toDomain()
            // Shown at once, without waiting for the event that will confirm it.
            upsert(exchange)
            AppResult.Success(exchangeState.value.firstOrNull { it.id == exchange.id } ?: exchange)
        } catch (failure: GatewayException) {
            AppResult.Failure(failure.error)
        }

    /**
     * An answer to a request and the event about the same change race each other:
     * whichever comes last must not bring back an older version of the exchange.
     */
    private fun upsert(exchange: Exchange) {
        exchangeState.update { current ->
            val known = current.firstOrNull { it.id == exchange.id }
            if (known != null) {
                if (exchange.revision < known.revision) current else current.map { if (it.id == exchange.id) exchange else it }
            } else {
                (current + exchange).sortedBy { it.createdAtEpochMillis }
            }
        }
    }

    private companion object {
        val DEFAULT_RETRY_DELAYS = listOf(1.seconds, 2.seconds, 5.seconds, 10.seconds, 15.seconds)
    }
}
