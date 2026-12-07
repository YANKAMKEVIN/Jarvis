package com.jarvis.mobile.presentation.conversation

import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.Confirmation
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.fakes.exchange
import kotlinx.datetime.TimeZone
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class ConversationUiStateMapperTest {
    private val paris = TimeZone.of("Europe/Paris")

    private fun state(
        local: ConversationLocalState = ConversationLocalState(),
        vararg states: ExchangeState,
    ) = conversationUiState(
        "Mac de Kevin",
        ConnectionState.ONLINE,
        states.mapIndexed { index, state -> exchange("m$index", state) },
        local,
        paris,
    )

    @Test
    fun `reprend le nom du Mac la connexion et le brouillon`() {
        val ui = state(ConversationLocalState(draft = "Ouvre Safari"))

        assertEquals("Mac de Kevin", ui.gatewayName)
        assertEquals(ConnectionUi.ONLINE, ui.connection)
        assertEquals("Ouvre Safari", ui.draft)
        assertEquals(emptyList(), ui.items)
    }

    @Test
    fun `traduit chaque etat de connexion`() {
        assertEquals(ConnectionUi.CONNECTING, ConnectionState.CONNECTING.toUi())
        assertEquals(ConnectionUi.ONLINE, ConnectionState.ONLINE.toUi())
        assertEquals(ConnectionUi.OFFLINE, ConnectionState.OFFLINE.toUi())
    }

    @Test
    fun `n'autorise l'envoi que pour un texte non vide pas trop long hors envoi en cours`() {
        assertFalse(state(ConversationLocalState(draft = "   ")).canSend)
        assertTrue(state(ConversationLocalState(draft = " a ")).canSend)
        assertTrue(state(ConversationLocalState(draft = "a".repeat(500))).canSend)
        assertFalse(state(ConversationLocalState(draft = "a".repeat(501))).canSend)
        assertFalse(state(ConversationLocalState(draft = "a", isSending = true)).canSend)
    }

    @Test
    fun `repond a la question seulement si c'est le dernier echange`() {
        assertEquals("m1", state(ConversationLocalState(), ExchangeState.COMPLETED, ExchangeState.NEEDS_CLARIFICATION).answeringId)
        assertNull(state(ConversationLocalState(), ExchangeState.NEEDS_CLARIFICATION, ExchangeState.COMPLETED).answeringId)
        assertNull(state().answeringId)
    }

    @Test
    fun `marque les echanges dont une action est en route`() {
        val ui = state(ConversationLocalState(busyIds = setOf("m1")), ExchangeState.RUNNING, ExchangeState.NEEDS_CONFIRMATION)

        assertEquals(listOf(false, true), ui.items.map { it.isBusy })
    }

    @Test
    fun `transmet l'erreur a montrer`() {
        assertEquals(ConversationErrorUi.Unreachable, state(ConversationLocalState(error = ConversationErrorUi.Unreachable)).error)
    }

    @Test
    fun `traduit chaque etat d'echange`() {
        val expected = mapOf(
            ExchangeState.RUNNING to ExchangeStatusUi.RUNNING,
            ExchangeState.COMPLETED to ExchangeStatusUi.DONE,
            ExchangeState.NEEDS_CONFIRMATION to ExchangeStatusUi.WAITING_CONFIRMATION,
            ExchangeState.NEEDS_CLARIFICATION to ExchangeStatusUi.WAITING_ANSWER,
            ExchangeState.FAILED to ExchangeStatusUi.FAILED,
            ExchangeState.CANCELLED to ExchangeStatusUi.CANCELLED,
        )

        assertEquals(expected, ExchangeState.entries.associateWith { it.toUi() })
    }

    @Test
    fun `presente un echange en cours avec son etape`() {
        val ui = exchange("m1").copy(stepCount = 2, currentStep = "browse_open").toUi(paris, isBusy = false)

        assertEquals("Ouvre Safari", ui.request)
        assertEquals(StepUi.WEB, ui.step)
        assertEquals(2, ui.stepCount)
        assertEquals("01:01", ui.time)
    }

    @Test
    fun `ne montre plus d'etape une fois l'echange termine`() {
        val ui = exchange("m1", ExchangeState.COMPLETED).copy(reply = "C'est fait", currentStep = "open_app").toUi(paris, isBusy = false)

        assertNull(ui.step)
        assertEquals("C'est fait", ui.reply)
    }

    @Test
    fun `presente l'action a confirmer et la question posee`() {
        val confirmation = Confirmation("prepare_send_message", "WhatsApp", "Paul", "J'arrive")
        val waiting = exchange("m1", ExchangeState.NEEDS_CONFIRMATION).copy(confirmation = confirmation).toUi(paris, isBusy = true)
        val asking = exchange("m2", ExchangeState.NEEDS_CLARIFICATION).copy(question = "À quelle heure ?").toUi(paris, isBusy = false)

        assertEquals(ConfirmationUi("WhatsApp", "Paul", "J'arrive"), waiting.confirmation)
        assertTrue(waiting.isBusy)
        assertEquals("À quelle heure ?", asking.question)
    }

    @Test
    fun `range les outils de Jarvis par genre de travail`() {
        val expected = mapOf(
            null to StepUi.THINKING,
            " " to StepUi.THINKING,
            "prepare_send_message" to StepUi.MESSAGE,
            "recall" to StepUi.MEMORY,
            "find_free_slots" to StepUi.CALENDAR,
            "read_note" to StepUi.NOTES,
            "set_volume" to StepUi.MEDIA,
            "capture_screen" to StepUi.SCREEN,
            "browse_open" to StepUi.WEB,
            "web_answer" to StepUi.WEB,
            "search_files" to StepUi.FILES,
            "open_folder" to StepUi.FILES,
            "open_app" to StepUi.APPS,
            "list_windows" to StepUi.APPS,
            "get_weather" to StepUi.OTHER,
        )

        assertEquals(expected, expected.keys.associateWith { stepOf(it) })
    }

    @Test
    fun `ecrit l'heure locale sur deux chiffres`() {
        assertEquals("01:00", timeOf(0, paris))
        assertEquals("00:00", timeOf(0, TimeZone.UTC))
        assertEquals("09:05", timeOf(9 * 3_600_000L + 5 * 60_000L, TimeZone.UTC))
        assertEquals("23:59", timeOf(86_399_000, TimeZone.UTC))
    }

    @Test
    fun `traduit les erreurs de conversation`() {
        assertEquals(ConversationErrorUi.Unreachable, AppError.Unreachable.toConversationError())
        assertEquals(ConversationErrorUi.TextTooLong, AppError.TextTooLong.toConversationError())
        assertEquals(ConversationErrorUi.Refused("Je ne peux pas"), AppError.Rejected("blocked", "Je ne peux pas").toConversationError())
        assertEquals(ConversationErrorUi.Unexpected, AppError.Rejected("blocked", " ").toConversationError())
        assertEquals(ConversationErrorUi.Unexpected, AppError.EmptyText.toConversationError())
    }

    @Test
    fun `dit a voix haute la reponse ou la question et rien sans mots`() {
        assertEquals(SpokenUi.Words("Fait."), exchange("m1", ExchangeState.COMPLETED).copy(reply = " Fait. ").toSpoken())
        assertEquals(SpokenUi.Words("Impossible."), exchange("m1", ExchangeState.FAILED).copy(reply = "Impossible.").toSpoken())
        assertEquals(SpokenUi.Words("Quel Paul ?"), exchange("m1", ExchangeState.NEEDS_CLARIFICATION).copy(question = "Quel Paul ?").toSpoken())
        assertEquals(SpokenUi.ConfirmationNeeded, exchange("m1", ExchangeState.NEEDS_CONFIRMATION).toSpoken())
        assertNull(exchange("m1", ExchangeState.COMPLETED).copy(reply = "  ").toSpoken())
        assertNull(exchange("m1", ExchangeState.FAILED).toSpoken())
        assertNull(exchange("m1", ExchangeState.RUNNING).copy(reply = "En cours").toSpoken())
        assertNull(exchange("m1", ExchangeState.CANCELLED).copy(reply = "Annule").toSpoken())
    }
}
