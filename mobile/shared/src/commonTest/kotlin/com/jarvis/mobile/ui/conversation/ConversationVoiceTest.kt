package com.jarvis.mobile.ui.conversation

import com.jarvis.mobile.platform.Dictation
import com.jarvis.mobile.platform.DictationEvent
import com.jarvis.mobile.presentation.conversation.ConversationEvent
import com.jarvis.mobile.presentation.conversation.SpokenUi
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.consumeAsFlow
import kotlinx.coroutines.flow.onCompletion
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** A phone whose microphone the test drives, one listening at a time. */
private class ScriptedDictation : Dictation {
    var heard = Channel<DictationEvent>(Channel.UNLIMITED)
    var opened = 0
    var closed = 0

    override fun listen() = heard.also { opened++ }.consumeAsFlow().onCompletion {
        closed++
        heard = Channel(Channel.UNLIMITED)
    }

    fun say(vararg events: DictationEvent) = events.forEach { heard.trySend(it) }

    fun end(last: DictationEvent) {
        heard.trySend(last)
        heard.close()
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
class ConversationVoiceTest {
    private val dictation = ScriptedDictation()
    private val events = mutableListOf<ConversationEvent>()
    private var starts = 0

    // The listening lives in the background scope: runCurrent runs it, advanceUntilIdle would not wait for it.
    private fun TestScope.session() = VoiceSession(dictation, backgroundScope, events::add, onStart = { starts++ })

    @Test
    fun `montre l'ecoute puis envoie la phrase entendue`() = runTest {
        val session = session()
        assertNull(session.listening)

        session.start()
        runCurrent()
        assertEquals(ListeningUi(), session.listening)

        dictation.say(DictationEvent.Ready, DictationEvent.Level(0.6f), DictationEvent.Partial("Ouvre"))
        runCurrent()
        assertEquals(ListeningUi(isReady = true, transcript = "Ouvre"), session.listening)
        assertEquals(0.6f, session.level)

        dictation.end(DictationEvent.Heard("Ouvre Safari"))
        runCurrent()

        assertEquals(listOf<ConversationEvent>(ConversationEvent.Dictated("Ouvre Safari")), events)
        assertNull(session.listening)
        assertEquals(0f, session.level)
        assertEquals(1, starts)
    }

    @Test
    fun `signale que le micro est ouvert avant le premier mot`() = runTest {
        val session = session()
        session.start()
        runCurrent()

        dictation.say(DictationEvent.Ready)
        runCurrent()

        assertEquals(ListeningUi(isReady = true), session.listening)
    }

    @Test
    fun `n'envoie rien apres un silence`() = runTest {
        val session = session()
        session.start()
        runCurrent()

        dictation.end(DictationEvent.NothingHeard)
        runCurrent()

        assertTrue(events.isEmpty())
        assertNull(session.listening)
    }

    @Test
    fun `dit pourquoi l'ecoute est impossible`() = runTest {
        val session = session()
        listOf(DictationEvent.Denied, DictationEvent.Unavailable, DictationEvent.Failed).forEach { reason ->
            session.start()
            runCurrent()
            dictation.end(reason)
            runCurrent()
        }

        assertEquals(
            listOf(ConversationEvent.MicrophoneDenied, ConversationEvent.DictationUnavailable, ConversationEvent.DictationFailed),
            events,
        )
        assertNull(session.listening)
    }

    @Test
    fun `ferme le micro sans rien envoyer quand on annule`() = runTest {
        val session = session()
        session.start()
        runCurrent()
        dictation.say(DictationEvent.Partial("Ouvre"))
        runCurrent()

        session.stop()
        runCurrent()

        assertTrue(events.isEmpty())
        assertNull(session.listening)
        assertEquals(1, dictation.closed)
    }

    @Test
    fun `n'ouvre qu'une ecoute a la fois puis accepte la suivante`() = runTest {
        val session = session()
        session.start()
        session.start()
        runCurrent()
        assertEquals(1, dictation.opened)

        dictation.end(DictationEvent.NothingHeard)
        runCurrent()
        session.start()
        runCurrent()

        assertEquals(2, dictation.opened)
        assertEquals(2, starts)
    }

    @Test
    fun `lit les mots de Jarvis ou annonce la confirmation`() {
        assertEquals("Safari est ouvert.", SpokenUi.Words("Safari est ouvert.").words("Regarde l'écran."))
        assertEquals("Regarde l'écran.", SpokenUi.ConfirmationNeeded.words("Regarde l'écran."))
    }
}
