package com.jarvis.mobile.data.mapper

import com.jarvis.mobile.data.remote.ConfirmationDto
import com.jarvis.mobile.data.remote.EventDto
import com.jarvis.mobile.data.remote.ExchangeDto
import com.jarvis.mobile.domain.model.Confirmation
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.domain.model.GatewayEvent
import com.jarvis.mobile.fakes.exchangeDto
import com.jarvis.mobile.fakes.exchangeEvent
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class ExchangeMapperTest {
    @Test
    fun `convertit un echange en attente de confirmation`() {
        val dto = ExchangeDto(
            id = "m1",
            seq = 14,
            text = "Préviens Paul",
            createdAt = 1765100000.25,
            state = "needs_confirmation",
            reply = "Message préparé.",
            stepCount = 2,
            confirmation = ConfirmationDto("prepare_send_message", "WhatsApp", "Paul", "J'arrive"),
        )

        val exchange = dto.toDomain()

        assertEquals(ExchangeState.NEEDS_CONFIRMATION, exchange.state)
        assertEquals(14, exchange.revision)
        assertEquals(1765100000250, exchange.createdAtEpochMillis)
        assertEquals(Confirmation("prepare_send_message", "WhatsApp", "Paul", "J'arrive"), exchange.confirmation)
        assertEquals("Message préparé.", exchange.reply)
        assertEquals(2, exchange.stepCount)
    }

    @Test
    fun `reconnait chaque etat et traite un etat inconnu comme un echec`() {
        val expected = mapOf(
            "running" to ExchangeState.RUNNING,
            "completed" to ExchangeState.COMPLETED,
            "needs_confirmation" to ExchangeState.NEEDS_CONFIRMATION,
            "needs_clarification" to ExchangeState.NEEDS_CLARIFICATION,
            "cancelled" to ExchangeState.CANCELLED,
            "failed" to ExchangeState.FAILED,
            "etat_du_futur" to ExchangeState.FAILED,
            "" to ExchangeState.FAILED,
        )

        expected.forEach { (wire, state) -> assertEquals(state, exchangeDto("m", state = wire).toDomain().state, wire) }
    }

    @Test
    fun `ne garde une confirmation ou une question que dans l'etat qui les attend`() {
        val stale = ExchangeDto(
            id = "m1",
            state = "completed",
            confirmation = ConfirmationDto("prepare_send_message"),
            question = "Quel Paul ?",
        ).toDomain()
        val asking = ExchangeDto(id = "m2", state = "needs_clarification", question = "Quel Paul ?").toDomain()

        assertNull(stale.confirmation)
        assertNull(stale.question)
        assertEquals("Quel Paul ?", asking.question)
    }

    @Test
    fun `nettoie les champs vides et les compteurs negatifs`() {
        val exchange = ExchangeDto(
            id = "m1",
            state = "needs_confirmation",
            reply = "  ",
            stepCount = -3,
            currentStep = "",
            confirmation = ConfirmationDto("prepare_send_message", app = " ", recipient = "", text = null),
        ).toDomain()

        assertNull(exchange.reply)
        assertNull(exchange.currentStep)
        assertEquals(0, exchange.stepCount)
        assertEquals(Confirmation("prepare_send_message", null, null, null), exchange.confirmation)
    }

    @Test
    fun `convertit les evenements connus et ignore les autres`() {
        val changed = exchangeEvent(7, exchangeDto("m1", state = "completed")).toDomain()

        assertEquals(GatewayEvent.ExchangeChanged(7, exchangeDto("m1", state = "completed", seq = 7).toDomain()), changed)
        assertEquals(GatewayEvent.Resync(12), EventDto(type = "resync", lastSeq = 12).toDomain())
        assertNull(EventDto(type = "resync").toDomain())
        assertNull(EventDto(type = "exchange", seq = 3).toDomain())
        assertNull(exchangeEvent(3, exchangeDto("m1")).copy(seq = null).toDomain())
        assertNull(EventDto(type = "exchange", seq = 3, payload = JsonObject(mapOf("id" to JsonObject(emptyMap())))).toDomain())
        assertNull(EventDto(type = "nouveau", seq = 4, payload = JsonObject(mapOf("id" to JsonPrimitive("m1")))).toDomain())
    }
}
