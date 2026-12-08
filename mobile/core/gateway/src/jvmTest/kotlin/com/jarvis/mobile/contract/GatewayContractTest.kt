package com.jarvis.mobile.contract

import com.jarvis.mobile.data.local.GatewayStore
import com.jarvis.mobile.data.local.SecureStore
import com.jarvis.mobile.data.remote.KtorGatewayApi
import com.jarvis.mobile.data.remote.platformPinnedClientFactory
import com.jarvis.mobile.data.repository.ConversationRepositoryImpl
import com.jarvis.mobile.data.repository.EndpointProber
import com.jarvis.mobile.data.repository.GatewaySession
import com.jarvis.mobile.data.repository.PairingRepositoryImpl
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.domain.usecase.ParsePairingLinkUseCase
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertIs
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue
import kotlin.time.Duration.Companion.seconds

/**
 * The app's real client against a real gateway (`jarvis-gateway serve --demo`), over pinned TLS.
 * Runs when JARVIS_GATEWAY_LINK holds a fresh pairing link, as in the CI; skipped otherwise,
 * unless JARVIS_GATEWAY_CONTRACT_REQUIRED is set (the CI sets it, so a missing link fails there).
 */
class GatewayContractTest {
    private val link = System.getenv("JARVIS_GATEWAY_LINK")

    private class MemoryStore : SecureStore {
        val values = mutableMapOf<String, String>()

        override suspend fun read(key: String) = values[key]

        override suspend fun write(key: String, value: String) {
            values[key] = value
        }

        override suspend fun remove(key: String) {
            values.remove(key)
        }
    }

    @Test
    fun `appairage demande confirmation question annulation et revocation`() {
        if (link.isNullOrBlank()) {
            check(System.getenv("JARVIS_GATEWAY_CONTRACT_REQUIRED").isNullOrBlank()) { "No pairing link: the gateway did not start" }
            return
        }
        runBlocking {
            withTimeout(60.seconds) { journey(link) }
        }
    }

    private suspend fun journey(rawLink: String) {
        val parsed = assertIs<AppResult.Success<*>>(ParsePairingLinkUseCase()(rawLink)).value
        val pairingLink = parsed as com.jarvis.mobile.domain.model.PairingLink
        val api = KtorGatewayApi(platformPinnedClientFactory())
        val prober = EndpointProber(api)

        // Another certificate than the one in the QR code: the Mac is treated as unreachable.
        val impostor = PairingRepositoryImpl(api, prober, GatewayStore(MemoryStore()))
        assertEquals(
            AppResult.Failure(AppError.Unreachable),
            impostor.pair(pairingLink.copy(fingerprint = "00".repeat(32)), "Intrus"),
        )

        val pairing = PairingRepositoryImpl(api, prober, GatewayStore(MemoryStore()))
        val gateway = assertIs<AppResult.Success<*>>(pairing.pair(pairingLink, "Test de contrat"))
        assertNotNull(gateway.value)
        // The code is single use.
        assertEquals(AppResult.Failure(AppError.InvalidCode), impostor.pair(pairingLink, "Rejeu"))

        val conversation = ConversationRepositoryImpl(api, GatewaySession(prober, pairing::updateHosts) { pairing.gateway.value })
        val scope = CoroutineScope(Dispatchers.Default)
        scope.launch { conversation.sync() }
        try {
            conversation.connection.first { it == ConnectionState.ONLINE }
            // The Mac announced its addresses to the paired phone; the one that answered is kept.
            assertTrue(pairingLink.hosts.first() in pairing.gateway.value?.hosts.orEmpty())

            val plain = sent(conversation.send("Ouvre Safari"))
            assertEquals(ExchangeState.COMPLETED, conversation.settled(plain.id).state)

            val message = sent(conversation.send("Préviens Paul que j'arrive"))
            val waiting = conversation.settled(message.id)
            assertEquals(ExchangeState.NEEDS_CONFIRMATION, waiting.state)
            assertEquals("Paul", waiting.confirmation?.recipient)
            val confirmed = sent(conversation.confirm(message.id))
            assertEquals(ExchangeState.COMPLETED, confirmed.state)
            assertNull(confirmed.confirmation)
            assertIs<AppError.Rejected>(assertIs<AppResult.Failure>(conversation.confirm(message.id)).error)

            val refused = sent(conversation.send("Envoie un message à Paul"))
            conversation.settled(refused.id)
            assertEquals(ExchangeState.CANCELLED, sent(conversation.reject(refused.id)).state)

            val reminder = sent(conversation.send("Rappelle-moi d'appeler Paul"))
            assertNotNull(conversation.settled(reminder.id).question)
            val answered = sent(conversation.answer(reminder.id, "18 h"))
            assertTrue(answered.id != reminder.id)

            val long = sent(conversation.send("Attends"))
            sent(conversation.cancel(long.id))
            assertEquals(ExchangeState.CANCELLED, conversation.settled(long.id).state)

            assertEquals(ExchangeState.FAILED, conversation.settled(sent(conversation.send("Plante")).id).state)
        } finally {
            scope.cancel()
        }

        pairing.unpair()
        assertNull(pairing.gateway.value)
        assertEquals(AppResult.Failure(AppError.NotPaired), conversation.send("Encore là ?"))
    }

    private fun sent(result: AppResult<Exchange>): Exchange = assertIs<AppResult.Success<Exchange>>(result).value

    /** Waits, through the event stream, until the exchange leaves the running state. */
    private suspend fun ConversationRepositoryImpl.settled(id: String): Exchange =
        exchanges.first { list -> list.any { it.id == id && it.state != ExchangeState.RUNNING } }.first { it.id == id }
}
