package com.jarvis.mobile.presentation.conversation

import app.cash.turbine.test
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.domain.usecase.AnswerQuestionUseCase
import com.jarvis.mobile.domain.usecase.CancelRequestUseCase
import com.jarvis.mobile.domain.usecase.ConfirmActionUseCase
import com.jarvis.mobile.domain.usecase.ObserveConnectionUseCase
import com.jarvis.mobile.domain.usecase.ObserveExchangesUseCase
import com.jarvis.mobile.domain.usecase.ObservePairedGatewayUseCase
import com.jarvis.mobile.domain.usecase.RejectActionUseCase
import com.jarvis.mobile.domain.usecase.SendRequestUseCase
import com.jarvis.mobile.domain.usecase.SyncConversationUseCase
import com.jarvis.mobile.domain.usecase.UnpairUseCase
import com.jarvis.mobile.fakes.FakeConversationRepository
import com.jarvis.mobile.fakes.FakePairingRepository
import com.jarvis.mobile.fakes.GATEWAY
import com.jarvis.mobile.fakes.exchange
import com.jarvis.mobile.presentation.MainDispatcherTest
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import kotlinx.datetime.TimeZone
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

@OptIn(ExperimentalCoroutinesApi::class)
class ConversationViewModelTest : MainDispatcherTest() {
    private val pairing = FakePairingRepository().apply { gateway.value = GATEWAY }
    private val conversation = FakeConversationRepository()

    private fun viewModel() = ConversationViewModel(
        ConversationUseCases(
            observeGateway = ObservePairedGatewayUseCase(pairing),
            observeExchanges = ObserveExchangesUseCase(conversation),
            observeConnection = ObserveConnectionUseCase(conversation),
            sync = SyncConversationUseCase(conversation),
            send = SendRequestUseCase(conversation),
            answer = AnswerQuestionUseCase(conversation),
            confirm = ConfirmActionUseCase(conversation),
            reject = RejectActionUseCase(conversation),
            cancel = CancelRequestUseCase(conversation),
            unpair = UnpairUseCase(pairing, conversation),
        ),
        TimeZone.UTC,
    )

    @Test
    fun `suit le Mac la connexion et les echanges`() = runTest {
        viewModel().state.test {
            assertEquals(ConversationUiState(), awaitItem())
            assertEquals(ConversationUiState(gatewayName = "Mac de Kevin"), awaitItem())

            conversation.connection.value = ConnectionState.ONLINE
            assertEquals(ConnectionUi.ONLINE, awaitItem().connection)

            conversation.exchanges.value = listOf(exchange("m1"))
            assertEquals(listOf("m1"), awaitItem().items.map { it.id })
        }
    }

    @Test
    fun `lance la synchronisation a l'ouverture`() = runTest {
        viewModel()
        advanceUntilIdle()

        assertEquals(listOf("sync"), conversation.calls)
        assertEquals(0, pairing.unpaired)
    }

    @Test
    fun `retire l'appairage quand le Mac ne reconnait plus ce telephone`() = runTest {
        conversation.syncResult = AppError.Unauthorized
        viewModel()
        advanceUntilIdle()

        assertEquals(1, pairing.unpaired)
        assertNull(pairing.gateway.value)
    }

    @Test
    fun `envoie le texte puis vide le brouillon`() = runTest {
        val viewModel = viewModel()
        viewModel.onEvent(ConversationEvent.DraftChanged("Ouvre Safari"))
        advanceUntilIdle()
        assertTrue(viewModel.state.value.canSend)

        viewModel.onEvent(ConversationEvent.SendClicked)
        advanceUntilIdle()

        assertEquals(listOf("sync", "send:Ouvre Safari"), conversation.calls)
        assertEquals("", viewModel.state.value.draft)
        assertFalse(viewModel.state.value.isSending)
    }

    @Test
    fun `n'envoie rien tant que le brouillon est vide`() = runTest {
        val viewModel = viewModel()
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.SendClicked)
        advanceUntilIdle()

        assertEquals(listOf("sync"), conversation.calls)
    }

    @Test
    fun `n'envoie qu'une fois quand on touche deux fois`() = runTest {
        val viewModel = viewModel()
        viewModel.onEvent(ConversationEvent.DraftChanged("Ouvre Safari"))
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.SendClicked)
        viewModel.onEvent(ConversationEvent.SendClicked)
        advanceUntilIdle()

        assertEquals(1, conversation.calls.count { it.startsWith("send") })
    }

    @Test
    fun `garde le texte et montre l'erreur quand l'envoi echoue`() = runTest {
        conversation.result = AppResult.Failure(AppError.Unreachable)
        val viewModel = viewModel()
        viewModel.onEvent(ConversationEvent.DraftChanged("Ouvre Safari"))
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.SendClicked)
        advanceUntilIdle()

        assertEquals("Ouvre Safari", viewModel.state.value.draft)
        assertEquals(ConversationErrorUi.Unreachable, viewModel.state.value.error)

        viewModel.onEvent(ConversationEvent.ErrorDismissed)
        advanceUntilIdle()
        assertNull(viewModel.state.value.error)
    }

    @Test
    fun `repond a la question de Jarvis au lieu d'ouvrir une demande`() = runTest {
        conversation.exchanges.value = listOf(exchange("m1", ExchangeState.NEEDS_CLARIFICATION))
        val viewModel = viewModel()
        viewModel.onEvent(ConversationEvent.DraftChanged("À 18 h"))
        advanceUntilIdle()
        assertEquals("m1", viewModel.state.value.answeringId)

        viewModel.onEvent(ConversationEvent.SendClicked)
        advanceUntilIdle()

        assertEquals(listOf("sync", "answer:m1:À 18 h"), conversation.calls)
    }

    @Test
    fun `confirme refuse et annule l'echange touche`() = runTest {
        val viewModel = viewModel()
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.ConfirmClicked("m1"))
        viewModel.onEvent(ConversationEvent.RejectClicked("m2"))
        viewModel.onEvent(ConversationEvent.CancelClicked("m3"))
        advanceUntilIdle()

        assertEquals(listOf("sync", "confirm:m1", "reject:m2", "cancel:m3"), conversation.calls)
    }

    @Test
    fun `ignore un second appui sur un echange deja en route`() = runTest {
        conversation.exchanges.value = listOf(exchange("m1", ExchangeState.NEEDS_CONFIRMATION))
        val viewModel = viewModel()
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.ConfirmClicked("m1"))
        viewModel.onEvent(ConversationEvent.ConfirmClicked("m1"))
        viewModel.onEvent(ConversationEvent.RejectClicked("m1"))
        advanceUntilIdle()

        assertEquals(listOf("sync", "confirm:m1"), conversation.calls)
        assertFalse(viewModel.state.value.items.single().isBusy)
    }

    @Test
    fun `montre le refus de Jarvis avec ses mots`() = runTest {
        conversation.result = AppResult.Failure(AppError.Rejected("confirmation_needs_user_turn", "Dis-le moi d'abord"))
        val viewModel = viewModel()
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.ConfirmClicked("m1"))
        advanceUntilIdle()

        assertEquals(ConversationErrorUi.Refused("Dis-le moi d'abord"), viewModel.state.value.error)
    }

    @Test
    fun `ne montre pas d'erreur quand le telephone a ete revoque`() = runTest {
        conversation.result = AppResult.Failure(AppError.Unauthorized)
        val viewModel = viewModel()
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.CancelClicked("m1"))
        advanceUntilIdle()

        assertNull(viewModel.state.value.error)
    }

    @Test
    fun `retire l'appairage a la demande`() = runTest {
        val viewModel = viewModel()
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.UnpairClicked)
        advanceUntilIdle()

        assertEquals(1, pairing.unpaired)
        assertTrue("clear" in conversation.calls)
    }

    @Test
    fun `repart de zero avec un Mac relie de nouveau`() = runTest {
        val viewModel = viewModel()
        viewModel.onEvent(ConversationEvent.DraftChanged("Ouvre Safari"))
        advanceUntilIdle()
        viewModel.onEvent(ConversationEvent.UnpairClicked)
        advanceUntilIdle()
        assertEquals("", viewModel.state.value.draft)

        pairing.gateway.value = GATEWAY
        advanceUntilIdle()

        assertEquals(2, conversation.calls.count { it == "sync" })
        assertEquals("Mac de Kevin", viewModel.state.value.gatewayName)
    }

    @Test
    fun `ne synchronise pas sans Mac relie`() = runTest {
        pairing.gateway.value = null
        viewModel()
        advanceUntilIdle()

        assertEquals(emptyList(), conversation.calls)
    }

    @Test
    fun `envoie la phrase dictee sans toucher au brouillon`() = runTest {
        val viewModel = viewModel()
        viewModel.onEvent(ConversationEvent.DraftChanged("Et"))
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.Dictated("Ouvre Safari"))
        advanceUntilIdle()

        assertEquals(listOf("sync", "send:Ouvre Safari"), conversation.calls)
        assertEquals("Et", viewModel.state.value.draft)
        assertFalse(viewModel.state.value.isSending)
    }

    @Test
    fun `ignore une dictee vide`() = runTest {
        val viewModel = viewModel()

        viewModel.onEvent(ConversationEvent.Dictated("  "))
        advanceUntilIdle()

        assertEquals(listOf("sync"), conversation.calls)
    }

    @Test
    fun `lit a voix haute la reponse d'une demande dictee`() = runTest {
        val viewModel = viewModel()
        viewModel.spoken.test {
            viewModel.onEvent(ConversationEvent.Dictated("Ouvre Safari"))
            advanceUntilIdle()
            conversation.exchanges.value = listOf(exchange("m1"))
            advanceUntilIdle()
            expectNoEvents()

            conversation.exchanges.value = listOf(exchange("m1", ExchangeState.COMPLETED).copy(reply = "Safari est ouvert."))
            assertEquals(SpokenUi.Words("Safari est ouvert."), awaitItem())

            conversation.exchanges.value = listOf(exchange("m1", ExchangeState.COMPLETED).copy(reply = "Encore."))
            advanceUntilIdle()
            expectNoEvents()
        }
    }

    @Test
    fun `ne lit pas la reponse d'une demande ecrite`() = runTest {
        val viewModel = viewModel()
        viewModel.spoken.test {
            viewModel.onEvent(ConversationEvent.DraftChanged("Ouvre Safari"))
            advanceUntilIdle()
            viewModel.onEvent(ConversationEvent.SendClicked)
            advanceUntilIdle()
            conversation.exchanges.value = listOf(exchange("m1", ExchangeState.COMPLETED).copy(reply = "Safari est ouvert."))
            advanceUntilIdle()

            expectNoEvents()
        }
    }

    @Test
    fun `annonce qu'une confirmation attend apres une demande dictee`() = runTest {
        val viewModel = viewModel()
        viewModel.spoken.test {
            viewModel.onEvent(ConversationEvent.Dictated("Préviens Paul"))
            advanceUntilIdle()
            conversation.exchanges.value = listOf(exchange("m1", ExchangeState.NEEDS_CONFIRMATION))

            assertEquals(SpokenUi.ConfirmationNeeded, awaitItem())
        }
    }

    @Test
    fun `repond a voix haute a la question de Jarvis puis lit la suite`() = runTest {
        conversation.exchanges.value = listOf(exchange("m1", ExchangeState.NEEDS_CLARIFICATION).copy(question = "Quel Paul ?"))
        val viewModel = viewModel()
        advanceUntilIdle()
        viewModel.spoken.test {
            viewModel.onEvent(ConversationEvent.Dictated("Paul Martin"))
            // The Mac takes the answer and goes back to work before the request returns.
            conversation.exchanges.value = listOf(exchange("m1"))
            advanceUntilIdle()
            expectNoEvents()

            conversation.exchanges.value = listOf(exchange("m1", ExchangeState.COMPLETED).copy(reply = "C'est note."))
            assertEquals(SpokenUi.Words("C'est note."), awaitItem())
        }
        assertEquals(listOf("sync", "answer:m1:Paul Martin"), conversation.calls)
    }

    @Test
    fun `garde la phrase dictee dans le brouillon quand l'envoi echoue`() = runTest {
        conversation.result = AppResult.Failure(AppError.Unreachable)
        val viewModel = viewModel()

        viewModel.onEvent(ConversationEvent.Dictated("Ouvre Safari"))
        advanceUntilIdle()

        assertEquals("Ouvre Safari", viewModel.state.value.draft)
        assertEquals(ConversationErrorUi.Unreachable, viewModel.state.value.error)
    }

    @Test
    fun `ne remplace pas un brouillon en cours par une dictee qui echoue`() = runTest {
        conversation.result = AppResult.Failure(AppError.Unreachable)
        val viewModel = viewModel()
        viewModel.onEvent(ConversationEvent.DraftChanged("Et"))
        advanceUntilIdle()

        viewModel.onEvent(ConversationEvent.Dictated("Ouvre Safari"))
        advanceUntilIdle()

        assertEquals("Et", viewModel.state.value.draft)
    }

    @Test
    fun `dit pourquoi l'ecoute n'a pas pu se faire`() = runTest {
        val viewModel = viewModel()
        val shown = listOf(
            ConversationEvent.DictationUnavailable,
            ConversationEvent.MicrophoneDenied,
            ConversationEvent.DictationFailed,
        ).map { event ->
            viewModel.onEvent(event)
            advanceUntilIdle()
            viewModel.state.value.error
        }

        assertEquals(
            listOf(ConversationErrorUi.NoDictation, ConversationErrorUi.MicrophoneDenied, ConversationErrorUi.ListeningFailed),
            shown,
        )
    }

    @Test
    fun `oublie les lectures en attente quand le telephone est delie`() = runTest {
        val viewModel = viewModel()
        viewModel.spoken.test {
            viewModel.onEvent(ConversationEvent.Dictated("Ouvre Safari"))
            advanceUntilIdle()
            pairing.gateway.value = null
            advanceUntilIdle()
            conversation.exchanges.value = listOf(exchange("m1", ExchangeState.COMPLETED).copy(reply = "Safari est ouvert."))
            advanceUntilIdle()

            expectNoEvents()
        }
    }
}
