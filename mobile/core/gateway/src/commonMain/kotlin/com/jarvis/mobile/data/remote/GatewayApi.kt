package com.jarvis.mobile.data.remote

import com.jarvis.mobile.domain.model.AppError
import kotlinx.coroutines.flow.Flow

/** Where and as whom a request is sent. */
data class Endpoint(
    val host: String,
    val port: Int,
    val fingerprint: String,
    val token: String? = null,
)

enum class ExchangeAction(val path: String) {
    CONFIRM("confirm"),
    REJECT("reject"),
    CANCEL("cancel"),
}

/** A request to the Mac failed for a reason the app knows how to explain. */
class GatewayException(val error: AppError, cause: Throwable? = null) : Exception(error.toString(), cause)

/** The gateway's HTTP and WebSocket API (protocol version 1). Every call throws [GatewayException]. */
interface GatewayApi {
    suspend fun hello(endpoint: Endpoint): HelloDto

    suspend fun pair(endpoint: Endpoint, code: String, deviceName: String): PairedDto

    suspend fun unpair(endpoint: Endpoint)

    suspend fun exchanges(endpoint: Endpoint): ExchangeListDto

    suspend fun send(endpoint: Endpoint, text: String): ExchangeDto

    suspend fun act(endpoint: Endpoint, exchangeId: String, action: ExchangeAction): ExchangeDto

    suspend fun answer(endpoint: Endpoint, exchangeId: String, text: String): ExchangeDto

    /** Events after [since]; completes when the Mac closes the stream. */
    fun events(endpoint: Endpoint, since: Long): Flow<EventDto>
}
