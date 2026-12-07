package com.jarvis.mobile.ui.conversation

import com.jarvis.mobile.platform.DictationResult
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.SpokenUi
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class ConversationVoiceTest {
    @Test
    fun `envoie ce qui a ete entendu`() {
        assertEquals(ConversationEvent.Dictated("Ouvre Safari"), DictationResult.Heard("Ouvre Safari").toEvent())
    }

    @Test
    fun `ne fait rien quand l'ecoute est abandonnee`() {
        assertNull(DictationResult.Cancelled.toEvent())
    }

    @Test
    fun `signale un telephone sans dictee`() {
        assertEquals(ConversationEvent.DictationUnavailable, DictationResult.Unavailable.toEvent())
    }

    @Test
    fun `lit les mots de Jarvis ou annonce la confirmation`() {
        assertEquals("Safari est ouvert.", SpokenUi.Words("Safari est ouvert.").words("Regarde l'écran."))
        assertEquals("Regarde l'écran.", SpokenUi.ConfirmationNeeded.words("Regarde l'écran."))
    }
}
