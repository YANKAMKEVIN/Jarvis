package com.jarvis.mobile.data.remote

import com.jarvis.mobile.domain.model.AppError
import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.plugins.websocket.WebSockets
import io.ktor.client.plugins.websocket.webSocket
import io.ktor.client.request.HttpRequestBuilder
import io.ktor.client.request.bearerAuth
import io.ktor.client.request.request
import io.ktor.client.request.setBody
import io.ktor.client.statement.HttpResponse
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.HttpMethod
import io.ktor.http.HttpStatusCode
import io.ktor.http.URLProtocol
import io.ktor.http.appendPathSegments
import io.ktor.http.contentType
import io.ktor.http.isSuccess
import io.ktor.serialization.kotlinx.json.json
import io.ktor.websocket.Frame
import io.ktor.websocket.readText
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

class KtorGatewayApi(private val clients: PinnedClientFactory) : GatewayApi {
    private val json = Json { ignoreUnknownKeys = true }
    private val clientLock = Mutex()
    private var cached: Pair<String, HttpClient>? = null

    override suspend fun hello(endpoint: Endpoint): HelloDto = call(endpoint, HttpMethod.Get, "hello")

    override suspend fun pair(endpoint: Endpoint, code: String, deviceName: String): PairedDto =
        call(endpoint, HttpMethod.Post, "pair") { jsonBody(PairRequestDto(code, deviceName)) }

    override suspend fun unpair(endpoint: Endpoint) {
        execute(endpoint, HttpMethod.Delete, "device") {}
    }

    override suspend fun exchanges(endpoint: Endpoint): ExchangeListDto = call(endpoint, HttpMethod.Get, "exchanges")

    override suspend fun send(endpoint: Endpoint, text: String): ExchangeDto =
        call(endpoint, HttpMethod.Post, "exchanges") { jsonBody(TextRequestDto(text)) }

    override suspend fun act(endpoint: Endpoint, exchangeId: String, action: ExchangeAction): ExchangeDto =
        call(endpoint, HttpMethod.Post, "exchanges", exchangeId, action.path)

    override suspend fun answer(endpoint: Endpoint, exchangeId: String, text: String): ExchangeDto =
        call(endpoint, HttpMethod.Post, "exchanges", exchangeId, "answer") { jsonBody(TextRequestDto(text)) }

    override fun events(endpoint: Endpoint, since: Long): Flow<EventDto> = flow {
        guarded {
            client(endpoint.fingerprint).webSocket(
                request = {
                    address(endpoint, URLProtocol.WSS, "events")
                    url.parameters.append("since", since.toString())
                },
            ) {
                for (frame in incoming) {
                    if (frame is Frame.Text) emit(json.decodeFromString<EventDto>(frame.readText()))
                }
            }
        }
    }

    private suspend inline fun <reified T> call(
        endpoint: Endpoint,
        method: HttpMethod,
        vararg segments: String,
        crossinline block: HttpRequestBuilder.() -> Unit = {},
    ): T = guarded { execute(endpoint, method, *segments) { block() }.body<T>() }

    private suspend fun execute(
        endpoint: Endpoint,
        method: HttpMethod,
        vararg segments: String,
        block: HttpRequestBuilder.() -> Unit,
    ): HttpResponse = guarded {
        val response = client(endpoint.fingerprint).request {
            this.method = method
            address(endpoint, URLProtocol.HTTPS, *segments)
            block()
        }
        if (!response.status.isSuccess()) throw GatewayException(errorOf(response))
        response
    }

    private fun HttpRequestBuilder.address(endpoint: Endpoint, protocol: URLProtocol, vararg segments: String) {
        url {
            this.protocol = protocol
            host = endpoint.host
            port = endpoint.port
            // Segments are encoded one by one: an identifier can never add or change a path element.
            appendPathSegments(listOf(API_VERSION, *segments), encodeSlash = true)
        }
        endpoint.token?.let { bearerAuth(it) }
    }

    private inline fun <reified T> HttpRequestBuilder.jsonBody(body: T) {
        contentType(ContentType.Application.Json)
        setBody(body)
    }

    private suspend fun errorOf(response: HttpResponse): AppError {
        val body = runCatching { json.decodeFromString<ErrorBodyDto>(response.bodyAsText()).error }.getOrNull()
        return when {
            response.status == HttpStatusCode.Unauthorized -> AppError.Unauthorized
            response.status == HttpStatusCode.TooManyRequests -> AppError.TooManyAttempts
            body?.code == "invalid_code" -> AppError.InvalidCode
            body != null && body.code.isNotEmpty() -> AppError.Rejected(body.code, body.message)
            else -> AppError.Unexpected
        }
    }

    /** One client per paired Mac; a new fingerprint (new pairing) replaces it. */
    private suspend fun client(fingerprint: String): HttpClient = clientLock.withLock {
        cached?.let { (known, client) ->
            if (known == fingerprint) return@withLock client
            client.close()
        }
        val client = clients.create(fingerprint).config {
            expectSuccess = false
            install(ContentNegotiation) { json(json) }
            install(WebSockets) { pingIntervalMillis = PING_INTERVAL_MILLIS }
            install(HttpTimeout) {
                connectTimeoutMillis = CONNECT_TIMEOUT_MILLIS
                requestTimeoutMillis = REQUEST_TIMEOUT_MILLIS
            }
        }
        cached = fingerprint to client
        client
    }

    private companion object {
        const val API_VERSION = "v1"
        const val CONNECT_TIMEOUT_MILLIS = 5_000L
        const val REQUEST_TIMEOUT_MILLIS = 20_000L
        const val PING_INTERVAL_MILLIS = 20_000L
    }
}

/**
 * Turns every failure into a [GatewayException]: an unreadable answer is [AppError.Unexpected],
 * anything else (no route, timeout, refused certificate) is [AppError.Unreachable].
 */
internal inline fun <T> guarded(block: () -> T): T =
    try {
        block()
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (known: GatewayException) {
        throw known
    } catch (unreadable: SerializationException) {
        throw GatewayException(AppError.Unexpected, unreadable)
    } catch (unreadable: io.ktor.serialization.ContentConvertException) {
        throw GatewayException(AppError.Unexpected, unreadable)
    } catch (@Suppress("TooGenericExceptionCaught") failure: Exception) {
        throw GatewayException(AppError.Unreachable, failure)
    }
