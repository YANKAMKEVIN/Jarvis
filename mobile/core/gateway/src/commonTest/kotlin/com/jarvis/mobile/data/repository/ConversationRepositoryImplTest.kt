package com.jarvis.mobile.data.repository

import com.jarvis.mobile.data.remote.EventDto
import com.jarvis.mobile.data.remote.ExchangeListDto
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.domain.model.PairedGateway
import com.jarvis.mobile.fakes.FakeGatewayApi
import com.jarvis.mobile.fakes.GATEWAY
import com.jarvis.mobile.fakes.exchangeDto
import com.jarvis.mobile.fakes.exchangeEvent
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue
import kotlin.time.Duration.Companion.seconds

@OptIn(ExperimentalCoroutinesApi::class)
class ConversationRepositoryImplTest {
    private val api = FakeGatewayApi()
    private var paired: PairedGateway? = GATEWAY
    private val repository = ConversationRepositoryImpl(
        api,
        GatewaySession(EndpointProber(api)) { paired },
        retryDelays = listOf(1.seconds, 5.seconds),
    )

    private fun ids() = repository.exchanges.value.map { it.id }

    private fun states() = repository.exchanges.value.map { it.state }

    private fun TestScope.syncing(block: suspend TestScope.() -> Unit) = runTest {
        val job = backgroundScope.launch { repository.sync() }
        runCurrent()
        block()
        job.cancelAndJoin()
    }

    @Test
    fun `charge la conversation puis passe en ligne`() = TestScope().syncing {
        assertEquals(ConnectionState.ONLINE, repository.connection.value)
        assertEquals(listOf(0L), api.streamSince)
    }

    @Test
    fun `la conversation chargee est triee de la plus ancienne a la plus recente`() {
        api.listing = ExchangeListDto(
            listOf(exchangeDto("recent", createdAt = 200.0), exchangeDto("ancien", createdAt = 100.0)),
            lastSeq = 4,
        )

        TestScope().syncing {
            assertEquals(listOf("ancien", "recent"), ids())
            assertEquals(listOf(4L), api.streamSince)
        }
    }

    @Test
    fun `applique les evenements du Mac`() = TestScope().syncing {
        api.streams.single().send(exchangeEvent(1, exchangeDto("m1")))
        api.streams.single().send(exchangeEvent(2, exchangeDto("m2", createdAt = 200.0)))
        api.streams.single().send(exchangeEvent(3, exchangeDto("m1", state = "completed", reply = "Fait.")))
        runCurrent()

        assertEquals(listOf("m1", "m2"), ids())
        assertEquals(listOf(ExchangeState.COMPLETED, ExchangeState.RUNNING), states())
        assertEquals("Fait.", repository.exchanges.value.first().reply)
    }

    @Test
    fun `ignore un evenement deja vu ou inconnu`() {
        api.listing = ExchangeListDto(listOf(exchangeDto("m1", state = "completed")), lastSeq = 5)

        TestScope().syncing {
            api.streams.single().send(exchangeEvent(5, exchangeDto("m1", state = "running")))
            api.streams.single().send(EventDto(type = "type_du_futur", seq = 6))
            runCurrent()

            assertEquals(listOf(ExchangeState.COMPLETED), states())
        }
    }

    @Test
    fun `sur ordre de resynchronisation recharge la conversation`() = TestScope().syncing {
        api.listing = ExchangeListDto(listOf(exchangeDto("m9")), lastSeq = 9)

        api.streams.single().send(EventDto(type = "resync", lastSeq = 9))
        api.streams.single().send(exchangeEvent(9, exchangeDto("m9", state = "failed")))
        api.streams.single().send(exchangeEvent(10, exchangeDto("m9", state = "completed")))
        runCurrent()

        assertEquals(listOf("m9"), ids())
        assertEquals(listOf(ExchangeState.COMPLETED), states())
    }

    @Test
    fun `se reconnecte quand le flux se ferme, en attendant de plus en plus`() = TestScope().syncing {
        api.listings += ExchangeListDto(listOf(exchangeDto("m1")), lastSeq = 3)
        api.streams.single().close()
        runCurrent()
        assertEquals(ConnectionState.OFFLINE, repository.connection.value)

        advanceTimeBy(1.seconds)
        runCurrent()

        assertEquals(ConnectionState.ONLINE, repository.connection.value)
        assertEquals(listOf(0L, 3L), api.streamSince)
        assertEquals(listOf("m1"), ids())
    }

    @Test
    fun `Mac injoignable, reessaie et garde ce qui etait affiche`() {
        api.listing = ExchangeListDto(listOf(exchangeDto("m1")), lastSeq = 1)

        TestScope().syncing {
            api.reachableHosts = emptySet()
            api.streams.single().close()
            runCurrent()
            advanceTimeBy(1.seconds)
            runCurrent()
            advanceTimeBy(4.seconds)
            runCurrent()
            assertEquals(ConnectionState.OFFLINE, repository.connection.value)
            assertEquals(listOf("m1"), ids())
            assertEquals(1, api.streams.size)

            api.reachableHosts = setOf("tailscale")
            advanceTimeBy(1.seconds)
            runCurrent()

            assertEquals(ConnectionState.ONLINE, repository.connection.value)
            assertEquals(2, api.streams.size)
        }
    }

    @Test
    fun `s'arrete quand le Mac ne reconnait plus le telephone`() = runTest {
        api.failure = AppError.Unauthorized

        assertEquals(AppResult.Failure(AppError.Unauthorized), repository.sync())
        assertEquals(ConnectionState.OFFLINE, repository.connection.value)
    }

    @Test
    fun `s'arrete sans appairage`() = runTest {
        paired = null

        assertEquals(AppResult.Failure(AppError.NotPaired), repository.sync())
    }

    @Test
    fun `une demande envoyee s'affiche sans attendre l'evenement`() = runTest {
        api.nextExchange = exchangeDto("m1", text = "Ouvre Safari")

        val result = repository.send("Ouvre Safari")

        assertTrue(result is AppResult.Success)
        assertEquals(listOf("m1"), ids())
        assertTrue(api.calls.any { it.startsWith("send:Ouvre Safari@") })
    }

    @Test
    fun `confirmer, refuser, annuler et repondre mettent l'echange a jour`() = runTest {
        repository.send("Préviens Paul")
        api.nextExchange = exchangeDto("m1", state = "completed", reply = "Message envoyé.", seq = 2)

        val confirmed = repository.confirm("m1")
        repository.reject("m1")
        repository.cancel("m1")
        repository.answer("m1", "Paul Martin")

        assertEquals("Message envoyé.", (confirmed as AppResult.Success).value.reply)
        assertEquals(listOf(ExchangeState.COMPLETED), states())
        assertEquals(
            listOf("confirm:m1", "reject:m1", "cancel:m1", "answer:m1:Paul Martin"),
            api.calls.filterNot { it.startsWith("hello") || it.startsWith("send") }.map { it.substringBefore('@') },
        )
    }

    @Test
    fun `une reponse en retard ne ramene pas une version plus ancienne`() = TestScope().syncing {
        api.streams.single().send(exchangeEvent(1, exchangeDto("m1")))
        api.streams.single().send(exchangeEvent(3, exchangeDto("m1", state = "cancelled")))
        runCurrent()
        // The answer to "cancel" was built before the mission stopped: it still says "running".
        api.nextExchange = exchangeDto("m1", state = "running", seq = 2)

        val result = repository.cancel("m1")

        assertEquals(listOf(ExchangeState.CANCELLED), states())
        assertEquals(ExchangeState.CANCELLED, (result as AppResult.Success).value.state)
    }

    @Test
    fun `un evenement en retard ne ramene pas une version plus ancienne`() = TestScope().syncing {
        api.nextExchange = exchangeDto("m1", state = "completed", seq = 4)
        repository.confirm("m1")

        api.streams.single().send(exchangeEvent(3, exchangeDto("m1", state = "needs_confirmation")))
        api.streams.single().send(exchangeEvent(4, exchangeDto("m1", state = "completed")))
        runCurrent()

        assertEquals(listOf(ExchangeState.COMPLETED), states())
    }

    @Test
    fun `un refus du Mac est rendu tel quel et n'ajoute rien`() = runTest {
        api.failure = AppError.Rejected("task_queue_full", "Six missions sont déjà en cours.")

        val result = repository.send("Encore une")

        assertEquals(AppResult.Failure(AppError.Rejected("task_queue_full", "Six missions sont déjà en cours.")), result)
        assertEquals(emptyList(), ids())
    }

    @Test
    fun `vider remet la conversation a zero`() = runTest {
        repository.send("Ouvre Safari")

        repository.clear()

        assertEquals(emptyList(), ids())
        assertEquals(ConnectionState.CONNECTING, repository.connection.value)
    }

    @Test
    fun `les envois simultanes sont tous conserves`() = runTest {
        api.exchangeFor = { text -> exchangeDto(text, createdAt = text.length.toDouble()) }
        val sends = (1..20).map { index -> async { repository.send("Demande $index") } }
        sends.forEach { it.await() }

        assertEquals(20, ids().size)
    }
}
