package com.jarvis.mobile.data.remote

import com.jarvis.mobile.domain.model.AppError
import io.ktor.client.HttpClient
import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.MockRequestHandleScope
import io.ktor.client.engine.mock.respond
import io.ktor.client.engine.mock.toByteArray
import io.ktor.client.request.HttpRequestData
import io.ktor.client.request.HttpResponseData
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull

class KtorGatewayApiTest {
    private val endpoint = Endpoint("192.168.1.20", 8765, "ab".repeat(32), "token-1")
    private val requests = mutableListOf<HttpRequestData>()
    private val bodies = mutableListOf<String>()
    private val fingerprints = mutableListOf<String>()

    private fun api(handler: suspend MockRequestHandleScope.(HttpRequestData) -> HttpResponseData): KtorGatewayApi =
        KtorGatewayApi { fingerprint ->
            fingerprints += fingerprint
            HttpClient(
                MockEngine { request ->
                    requests += request
                    bodies += request.body.toByteArray().decodeToString()
                    handler(request)
                },
            )
        }

    private fun MockRequestHandleScope.json(body: String, status: HttpStatusCode = HttpStatusCode.OK) =
        respond(body, status, headersOf(HttpHeaders.ContentType, "application/json"))

    private val exchangeJson =
        """{"id":"m1","text":"Ouvre Safari","created_at":12.5,"state":"running","reply":null,"step_count":0,
           "current_step":null,"confirmation":null,"question":null,"champ_futur":1}"""

    @Test
    fun `hello interroge le Mac sans jeton`() = runTest {
        val api = api { json("""{"protocol":1,"name":"Mac de Kevin"}""") }

        val hello = api.hello(endpoint.copy(token = null))

        assertEquals(HelloDto(1, "Mac de Kevin"), hello)
        assertEquals("https://192.168.1.20:8765/v1/hello", requests.single().url.toString())
        assertNull(requests.single().headers[HttpHeaders.Authorization])
    }

    @Test
    fun `l'appairage envoie le code et le nom du telephone`() = runTest {
        val api = api { json("""{"token":"secret","device":{"id":"d1"},"protocol":1,"name":"Mac"}""") }

        val paired = api.pair(endpoint.copy(token = null), "c-d_e", "Galaxy S24")

        assertEquals(PairedDto("secret", "Mac", 1), paired)
        assertEquals("POST", requests.single().method.value)
        assertEquals("/v1/pair", requests.single().url.encodedPath)
        assertEquals("""{"code":"c-d_e","device_name":"Galaxy S24"}""", bodies.single())
    }

    @Test
    fun `une demande part avec le jeton et revient en echange`() = runTest {
        val api = api { json(exchangeJson, HttpStatusCode.Created) }

        val exchange = api.send(endpoint, "Ouvre Safari")

        assertEquals("m1", exchange.id)
        assertEquals(12.5, exchange.createdAt)
        assertEquals("Bearer token-1", requests.single().headers[HttpHeaders.Authorization])
        assertEquals("/v1/exchanges", requests.single().url.encodedPath)
        assertEquals("""{"text":"Ouvre Safari"}""", bodies.single())
    }

    @Test
    fun `chaque action vise sa route`() = runTest {
        val api = api { json(exchangeJson) }

        api.act(endpoint, "m1", ExchangeAction.CONFIRM)
        api.act(endpoint, "m1", ExchangeAction.REJECT)
        api.act(endpoint, "m1", ExchangeAction.CANCEL)
        api.answer(endpoint, "m1", "Paul Martin")
        api.exchanges(endpoint)
        api.unpair(endpoint)

        assertEquals(
            listOf(
                "POST /v1/exchanges/m1/confirm",
                "POST /v1/exchanges/m1/reject",
                "POST /v1/exchanges/m1/cancel",
                "POST /v1/exchanges/m1/answer",
                "GET /v1/exchanges",
                "DELETE /v1/device",
            ),
            requests.map { "${it.method.value} ${it.url.encodedPath}" },
        )
        assertEquals("""{"text":"Paul Martin"}""", bodies[3])
    }

    @Test
    fun `la liste des echanges porte le dernier numero d'evenement`() = runTest {
        val api = api { json("""{"exchanges":[$exchangeJson],"last_seq":7}""") }

        val list = api.exchanges(endpoint)

        assertEquals(7, list.lastSeq)
        assertEquals(listOf("m1"), list.exchanges.map { it.id })
    }

    @Test
    fun `un identifiant d'echange ne peut pas changer de route`() = runTest {
        val api = api { json(exchangeJson) }

        api.act(endpoint, "../device", ExchangeAction.CONFIRM)

        assertEquals("/v1/exchanges/..%2Fdevice/confirm", requests.single().url.encodedPath)
    }

    @Test
    fun `traduit les refus du Mac`() = runTest {
        val cases = listOf(
            Triple(HttpStatusCode.Unauthorized, """{"error":{"code":"unauthorized","message":"x"}}""", AppError.Unauthorized),
            Triple(HttpStatusCode.TooManyRequests, """{"error":{"code":"too_many_attempts","message":"x"}}""", AppError.TooManyAttempts),
            Triple(HttpStatusCode.Forbidden, """{"error":{"code":"invalid_code","message":"x"}}""", AppError.InvalidCode),
            Triple(
                HttpStatusCode.Conflict,
                """{"error":{"code":"task_queue_full","message":"Six missions sont deja en cours."}}""",
                AppError.Rejected("task_queue_full", "Six missions sont deja en cours."),
            ),
            Triple(HttpStatusCode.InternalServerError, "<html>oups</html>", AppError.Unexpected),
            Triple(HttpStatusCode.BadGateway, """{"error":{}}""", AppError.Unexpected),
        )

        cases.forEach { (status, body, expected) ->
            val api = api { json(body, status) }
            val failure = assertFailsWith<GatewayException> { api.send(endpoint, "x") }
            assertEquals(expected, failure.error, status.toString())
        }
    }

    @Test
    fun `une reponse illisible n'est pas prise pour une panne de reseau`() = runTest {
        val api = api { json("""{"pas":"un echange"}""") }

        assertEquals(AppError.Unexpected, assertFailsWith<GatewayException> { api.send(endpoint, "x") }.error)
    }

    @Test
    fun `une panne de connexion devient Mac injoignable`() = runTest {
        val api = api { throw IllegalStateException("connexion refusee") }

        assertEquals(AppError.Unreachable, assertFailsWith<GatewayException> { api.hello(endpoint) }.error)
    }

    @Test
    fun `un client par Mac appaire, remplace quand l'empreinte change`() = runTest {
        val api = api { json("""{"protocol":1}""") }

        api.hello(endpoint)
        api.hello(endpoint.copy(host = "100.64.0.7"))
        api.hello(endpoint.copy(fingerprint = "cd".repeat(32)))

        assertEquals(listOf("ab".repeat(32), "cd".repeat(32)), fingerprints)
    }
}
