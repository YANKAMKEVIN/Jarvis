package com.jarvis.mobile.domain.usecase

import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.fakes.FakeConversationRepository
import com.jarvis.mobile.fakes.FakePairingRepository
import com.jarvis.mobile.fakes.GATEWAY
import com.jarvis.mobile.fakes.exchange
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertSame

class PairDeviceUseCaseTest {
    private val repository = FakePairingRepository()
    private val pair = PairDeviceUseCase(ParsePairingLinkUseCase(), repository)
    private val link = "jarvis://pair?v=1&hosts=home&port=8765&fp=${"ab".repeat(32)}&code=abc&name=Mac"

    @Test
    fun `appaire avec le lien lu et le nom du telephone`() = runTest {
        val result = pair(link, "  Galaxy S24 ")

        assertEquals(AppResult.Success(GATEWAY), result)
        assertEquals("abc", repository.pairCalls.single().first.code)
        assertEquals("Galaxy S24", repository.pairCalls.single().second)
    }

    @Test
    fun `donne un nom par defaut au telephone`() = runTest {
        pair(link, "   ")

        assertEquals("Téléphone", repository.pairCalls.single().second)
    }

    @Test
    fun `ne contacte personne si le lien est invalide`() = runTest {
        assertEquals(AppResult.Failure(AppError.InvalidLink), pair("n'importe quoi", "S24"))
        assertEquals(emptyList(), repository.pairCalls)
    }

    @Test
    fun `remonte le refus du Mac`() = runTest {
        repository.pairResult = AppResult.Failure(AppError.InvalidCode)

        assertEquals(AppResult.Failure(AppError.InvalidCode), pair(link, "S24"))
    }
}

class PairingUseCasesTest {
    private val pairing = FakePairingRepository()
    private val conversation = FakeConversationRepository()

    @Test
    fun `charge puis observe le Mac appaire`() = runTest {
        pairing.stored = GATEWAY

        assertNull(ObservePairedGatewayUseCase(pairing)().value)
        assertEquals(GATEWAY, LoadPairedGatewayUseCase(pairing)())
        assertEquals(GATEWAY, ObservePairedGatewayUseCase(pairing)().value)
    }

    @Test
    fun `desappairer oublie le Mac et vide la conversation`() = runTest {
        pairing.gateway.value = GATEWAY
        conversation.exchanges.value = listOf(exchange("m1"))

        UnpairUseCase(pairing, conversation)()

        assertEquals(1, pairing.unpaired)
        assertNull(pairing.gateway.value)
        assertEquals(emptyList(), conversation.exchanges.value)
    }
}

class SendRequestUseCaseTest {
    private val repository = FakeConversationRepository()

    @Test
    fun `envoie le texte nettoye`() = runTest {
        assertEquals(repository.result, SendRequestUseCase(repository)("  Ouvre Safari \n"))
        assertEquals(listOf("send:Ouvre Safari"), repository.calls)
    }

    @Test
    fun `refuse un texte vide ou trop long sans appeler le Mac`() = runTest {
        val send = SendRequestUseCase(repository)

        assertEquals(AppResult.Failure(AppError.EmptyText), send("   "))
        assertEquals(AppResult.Failure(AppError.TextTooLong), send("x".repeat(MAX_REQUEST_LENGTH + 1)))
        assertEquals(repository.result, send("x".repeat(MAX_REQUEST_LENGTH)))
        assertEquals(1, repository.calls.size)
    }

    @Test
    fun `repond a une question avec les memes regles`() = runTest {
        val answer = AnswerQuestionUseCase(repository)

        assertEquals(AppResult.Failure(AppError.EmptyText), answer("m1", ""))
        assertEquals(repository.result, answer("m1", " Paul Martin "))
        assertEquals(listOf("answer:m1:Paul Martin"), repository.calls)
    }
}

class ConversationUseCasesTest {
    private val repository = FakeConversationRepository()

    @Test
    fun `chaque action atteint le depot avec l'echange vise`() = runTest {
        ConfirmActionUseCase(repository)("m1")
        RejectActionUseCase(repository)("m2")
        CancelRequestUseCase(repository)("m3")

        assertEquals(listOf("confirm:m1", "reject:m2", "cancel:m3"), repository.calls)
    }

    @Test
    fun `expose la conversation et la connexion du depot`() {
        assertSame(repository.exchanges, ObserveExchangesUseCase(repository)())
        assertEquals(ConnectionState.CONNECTING, ObserveConnectionUseCase(repository)().value)
    }

    @Test
    fun `la synchronisation rend la raison du refus`() = runTest {
        repository.syncResult = AppError.Unauthorized

        assertEquals(AppResult.Failure(AppError.Unauthorized), SyncConversationUseCase(repository)())
    }
}
