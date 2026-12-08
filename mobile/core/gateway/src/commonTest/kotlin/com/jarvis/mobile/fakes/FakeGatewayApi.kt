package com.jarvis.mobile.fakes

import com.jarvis.mobile.data.remote.Endpoint
import com.jarvis.mobile.data.remote.EventDto
import com.jarvis.mobile.data.remote.ExchangeAction
import com.jarvis.mobile.data.remote.ExchangeDto
import com.jarvis.mobile.data.remote.ExchangeListDto
import com.jarvis.mobile.data.remote.GatewayApi
import com.jarvis.mobile.data.remote.GatewayException
import com.jarvis.mobile.data.remote.HelloDto
import com.jarvis.mobile.data.remote.PairedDto
import com.jarvis.mobile.domain.model.AppError
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.encodeToJsonElement

/** A scriptable Mac: reachable hosts, canned answers, and a record of every call. */
class FakeGatewayApi : GatewayApi {
    var reachableHosts = setOf("home", "tailscale")

    /** What the Mac says its addresses are now, to a paired phone. */
    var announcedHosts = emptyList<String>()
    var failure: AppError? = null
    var pairResult = PairedDto(token = "token-1", name = "Mac de Kevin")
    var listing = ExchangeListDto()
    var nextExchange = exchangeDto("m1")

    /** When set, the exchange created for a sent text (instead of [nextExchange]). */
    var exchangeFor: ((String) -> ExchangeDto)? = null
    val calls = mutableListOf<String>()
    val listings = ArrayDeque<ExchangeListDto>()

    /** One channel per opened stream; closing it ends that stream. */
    val streams = mutableListOf<Channel<EventDto>>()
    val streamSince = mutableListOf<Long>()
    var streamFailure: AppError? = null

    private fun reach(endpoint: Endpoint, call: String) {
        calls += "$call@${endpoint.host}"
        if (endpoint.host !in reachableHosts) throw GatewayException(AppError.Unreachable)
        failure?.let { throw GatewayException(it) }
    }

    override suspend fun hello(endpoint: Endpoint): HelloDto {
        calls += "hello@${endpoint.host}"
        if (endpoint.host !in reachableHosts) throw GatewayException(AppError.Unreachable)
        return HelloDto(protocol = 1, name = "Mac de Kevin", hosts = if (endpoint.token != null) announcedHosts else emptyList())
    }

    override suspend fun pair(endpoint: Endpoint, code: String, deviceName: String): PairedDto {
        reach(endpoint, "pair:$code:$deviceName")
        return pairResult
    }

    override suspend fun unpair(endpoint: Endpoint) = reach(endpoint, "unpair:${endpoint.token}")

    override suspend fun exchanges(endpoint: Endpoint): ExchangeListDto {
        reach(endpoint, "exchanges")
        return listings.removeFirstOrNull() ?: listing
    }

    override suspend fun send(endpoint: Endpoint, text: String): ExchangeDto {
        reach(endpoint, "send:$text")
        return exchangeFor?.invoke(text) ?: nextExchange
    }

    override suspend fun act(endpoint: Endpoint, exchangeId: String, action: ExchangeAction): ExchangeDto {
        reach(endpoint, "${action.path}:$exchangeId")
        return nextExchange
    }

    override suspend fun answer(endpoint: Endpoint, exchangeId: String, text: String): ExchangeDto {
        reach(endpoint, "answer:$exchangeId:$text")
        return nextExchange
    }

    override fun events(endpoint: Endpoint, since: Long): Flow<EventDto> = flow {
        reach(endpoint, "events:$since")
        streamFailure?.let { throw GatewayException(it) }
        val stream = Channel<EventDto>(Channel.UNLIMITED)
        streams += stream
        streamSince += since
        for (event in stream) emit(event)
    }
}

fun exchangeDto(
    id: String,
    state: String = "running",
    createdAt: Double = 100.0,
    text: String = "Ouvre Safari",
    reply: String? = null,
    seq: Long = 0,
) = ExchangeDto(id = id, seq = seq, text = text, createdAt = createdAt, state = state, reply = reply)

/** As the Mac does: the exchange carried by an event bears that event's number. */
fun exchangeEvent(seq: Long, exchange: ExchangeDto) = EventDto(
    type = "exchange",
    seq = seq,
    payload = Json.encodeToJsonElement(exchange.copy(seq = seq)) as JsonObject,
)
