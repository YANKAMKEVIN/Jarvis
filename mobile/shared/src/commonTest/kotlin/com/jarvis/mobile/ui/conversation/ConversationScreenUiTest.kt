package com.jarvis.mobile.ui.conversation

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.assertHasClickAction
import androidx.compose.ui.test.assertHeightIsAtLeast
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.runComposeUiTest
import androidx.compose.ui.unit.dp
import com.jarvis.mobile.presentation.conversation.ConfirmationUi
import com.jarvis.mobile.presentation.conversation.ConnectionUi
import com.jarvis.mobile.presentation.conversation.ConversationErrorUi
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.ConversationUiState
import com.jarvis.mobile.presentation.conversation.ExchangeStatusUi
import com.jarvis.mobile.presentation.conversation.ExchangeUi
import com.jarvis.mobile.presentation.conversation.StepUi
import com.jarvis.mobile.ui.setScreen
import kotlin.test.Test
import kotlin.test.assertEquals

@OptIn(ExperimentalTestApi::class)
class ConversationScreenUiTest {
    private val events = mutableListOf<ConversationEvent>()

    private fun item(status: ExchangeStatusUi, request: String = "Ouvre Safari") =
        ExchangeUi("m1", request, "18:02", status, reply = null, step = null, stepCount = 0, confirmation = null, question = null, isBusy = false)

    private fun state(vararg items: ExchangeUi) =
        ConversationUiState(gatewayName = "Mac de Kevin", connection = ConnectionUi.ONLINE, items = items.toList())

    @Test
    fun `accueille avec le nom du Mac et la connexion et des demandes a essayer`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state(), events::add) }

        onNodeWithText("Mac de Kevin").assertIsDisplayed()
        onNodeWithText("En ligne").assertIsDisplayed()
        onNodeWithText("Que puis-je faire sur ton Mac ?").assertIsDisplayed()
        onNodeWithText("Mets la musique en pause").performScrollTo().assertHasClickAction().assertHeightIsAtLeast(48.dp).performClick()

        assertEquals(listOf<ConversationEvent>(ConversationEvent.DraftChanged("Mets la musique en pause")), events)
    }

    @Test
    fun `dit quand le Mac est injoignable`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state().copy(connection = ConnectionUi.OFFLINE), events::add) }

        onNodeWithText("Hors ligne").assertIsDisplayed()
    }

    @Test
    fun `n'envoie que lorsque c'est possible`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state().copy(draft = "Ouvre Safari", canSend = true), events::add) }

        onNodeWithContentDescription("Envoyer").assertIsEnabled().assertHeightIsAtLeast(48.dp).performClick()

        assertEquals(listOf<ConversationEvent>(ConversationEvent.SendClicked), events)
    }

    @Test
    fun `garde l'envoi ferme sans texte et transmet la saisie`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state(), events::add) }

        onNodeWithContentDescription("Envoyer").assertIsNotEnabled()
        onNode(hasSetTextAction()).performTextInput("Bonjour")

        assertEquals(listOf<ConversationEvent>(ConversationEvent.DraftChanged("Bonjour")), events)
    }

    @Test
    fun `montre ce que fait Jarvis et laisse annuler`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state(item(ExchangeStatusUi.RUNNING).copy(step = StepUi.WEB)), events::add) }

        onNodeWithText("Ouvre Safari").assertIsDisplayed()
        onNodeWithText("18:02").assertIsDisplayed()
        onNodeWithText("EN COURS").assertIsDisplayed()
        onNodeWithText("Je cherche sur le web…").assertIsDisplayed()
        onNodeWithText("Annuler").assertHeightIsAtLeast(48.dp).performClick()

        assertEquals(listOf<ConversationEvent>(ConversationEvent.CancelClicked("m1")), events)
    }

    @Test
    fun `montre exactement ce qui partira avant de confirmer`() = runComposeUiTest {
        val waiting = item(ExchangeStatusUi.WAITING_CONFIRMATION, "Préviens Paul")
            .copy(confirmation = ConfirmationUi("WhatsApp", "Paul", "J’arrive dans dix minutes."))
        setScreen { ConversationScreenContent(state(waiting), events::add) }

        onNodeWithText("Je peux envoyer ?").assertIsDisplayed()
        onNodeWithText("WhatsApp").assertIsDisplayed()
        onNodeWithText("Paul").assertIsDisplayed()
        onNodeWithText("J’arrive dans dix minutes.").assertIsDisplayed()
        onNodeWithText("Confirmer").assertHeightIsAtLeast(48.dp).performClick()
        onNodeWithText("Refuser").assertHeightIsAtLeast(48.dp).performClick()

        assertEquals(listOf(ConversationEvent.ConfirmClicked("m1"), ConversationEvent.RejectClicked("m1")), events)
    }

    @Test
    fun `fige les boutons d'un echange deja en route`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state(item(ExchangeStatusUi.WAITING_CONFIRMATION).copy(isBusy = true)), events::add) }

        onNodeWithText("Confirmer").assertIsNotEnabled()
        onNodeWithText("Refuser").assertIsNotEnabled()
    }

    @Test
    fun `fait repondre a la question de Jarvis`() = runComposeUiTest {
        val asking = item(ExchangeStatusUi.WAITING_ANSWER, "Rappelle-moi d’appeler Paul").copy(question = "À quelle heure ?")
        setScreen { ConversationScreenContent(state(asking).copy(answeringId = "m1"), events::add) }

        onNodeWithText("UNE PRÉCISION").assertIsDisplayed()
        onNodeWithText("À quelle heure ?").assertIsDisplayed()
        onNodeWithText("Ta réponse").assertIsDisplayed()
    }

    @Test
    fun `rend la reponse de Jarvis`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state(item(ExchangeStatusUi.DONE).copy(reply = "Safari est ouvert.")), events::add) }

        onNodeWithText("FAIT").assertIsDisplayed()
        onNodeWithText("Safari est ouvert.").assertIsDisplayed()
    }

    @Test
    fun `dit l'echec meme sans explication`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state(item(ExchangeStatusUi.FAILED)), events::add) }

        onNodeWithText("ÉCHEC").assertIsDisplayed()
        onNodeWithText("Je n’ai pas pu terminer.").assertIsDisplayed()
    }

    @Test
    fun `dit qu'une demande a ete annulee`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state(item(ExchangeStatusUi.CANCELLED)), events::add) }

        onNodeWithText("ANNULÉ").assertIsDisplayed()
        onNodeWithText("Demande annulée.").assertIsDisplayed()
    }

    @Test
    fun `montre le refus de Jarvis avec ses mots et le laisse fermer`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state().copy(error = ConversationErrorUi.Refused("Dis-le moi d’abord.")), events::add) }

        onNodeWithText("Dis-le moi d’abord.").assertIsDisplayed()
        onNodeWithContentDescription("Fermer").performClick()

        assertEquals(listOf<ConversationEvent>(ConversationEvent.ErrorDismissed), events)
    }

    @Test
    fun `demande deux fois avant de delier le telephone`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state(), events::add) }

        onNodeWithContentDescription("Options").performClick()
        onNodeWithText("Délier ce téléphone").performClick()
        onNodeWithText("Délier ce téléphone ?").assertIsDisplayed()
        assertEquals(emptyList<ConversationEvent>(), events)

        onNodeWithText("Délier").performClick()

        assertEquals(listOf<ConversationEvent>(ConversationEvent.UnpairClicked), events)
    }

    @Test
    fun `propose le micro tant que rien n'est ecrit`() = runComposeUiTest {
        var taps = 0
        setScreen { ConversationScreenContent(state(), events::add, onMicClick = { taps++ }) }

        onNodeWithContentDescription("Parler à Jarvis").assertIsEnabled().assertHeightIsAtLeast(48.dp).performClick()

        assertEquals(1, taps)
        assertEquals(emptyList<ConversationEvent>(), events)
        onNodeWithContentDescription("Envoyer").assertDoesNotExist()
    }

    @Test
    fun `rend le bouton a l'envoi des qu'un texte est ecrit`() = runComposeUiTest {
        var taps = 0
        setScreen { ConversationScreenContent(state().copy(draft = "Ouvre Safari", canSend = true), events::add, onMicClick = { taps++ }) }

        onNodeWithContentDescription("Parler à Jarvis").assertDoesNotExist()
        onNodeWithContentDescription("Envoyer").performClick()

        assertEquals(0, taps)
        assertEquals(listOf<ConversationEvent>(ConversationEvent.SendClicked), events)
    }

    @Test
    fun `retire le micro pendant un envoi`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state().copy(isSending = true), events::add, onMicClick = {}) }

        onNodeWithContentDescription("Parler à Jarvis").assertDoesNotExist()
        onNodeWithContentDescription("Envoyer").assertIsNotEnabled()
    }

    @Test
    fun `dit quand le telephone ne sait pas ecouter`() = runComposeUiTest {
        setScreen { ConversationScreenContent(state().copy(error = ConversationErrorUi.NoDictation), events::add) }

        onNodeWithText("La dictée vocale n’est pas disponible sur ce téléphone. Écris ta demande.").assertIsDisplayed()
    }

    @Test
    fun `dit quand le micro est refuse ou que l'ecoute echoue`() = runComposeUiTest {
        var error: ConversationErrorUi by mutableStateOf(ConversationErrorUi.MicrophoneDenied)
        setScreen { ConversationScreenContent(state().copy(error = error), events::add) }

        onNodeWithText("Sans accès au micro, je ne peux pas t’écouter. Autorise-le dans les réglages du téléphone, ou écris ta demande.")
            .assertIsDisplayed()

        error = ConversationErrorUi.ListeningFailed
        onNodeWithText("Je n’ai pas réussi à t’écouter. Réessaie, ou écris ta demande.").assertIsDisplayed()
    }
}
