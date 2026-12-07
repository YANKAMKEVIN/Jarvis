package com.jarvis.mobile.data.mapper

import com.jarvis.mobile.data.remote.ConfirmationDto
import com.jarvis.mobile.data.remote.EventDto
import com.jarvis.mobile.data.remote.ExchangeDto
import com.jarvis.mobile.domain.model.Confirmation
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.domain.model.GatewayEvent
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.decodeFromJsonElement

private const val MILLIS_PER_SECOND = 1000
private val lenientJson = Json { ignoreUnknownKeys = true }

fun ExchangeDto.toDomain(): Exchange {
    val state = stateOf(state)
    return Exchange(
        id = id,
        revision = seq,
        text = text,
        createdAtEpochMillis = (createdAt * MILLIS_PER_SECOND).toLong(),
        state = state,
        reply = reply?.takeIf { it.isNotBlank() },
        stepCount = stepCount.coerceAtLeast(0),
        currentStep = currentStep?.takeIf { it.isNotBlank() },
        // Only an exchange that waits for the owner carries something to confirm.
        confirmation = confirmation?.takeIf { state == ExchangeState.NEEDS_CONFIRMATION }?.toDomain(),
        question = question?.takeIf { state == ExchangeState.NEEDS_CLARIFICATION && it.isNotBlank() },
    )
}

fun ConfirmationDto.toDomain() = Confirmation(
    tool = tool,
    app = app?.takeIf { it.isNotBlank() },
    recipient = recipient?.takeIf { it.isNotBlank() },
    text = text?.takeIf { it.isNotBlank() },
)

/** A state this version does not know is shown as a failure rather than as "in progress" forever. */
private fun stateOf(wire: String): ExchangeState = when (wire) {
    "running" -> ExchangeState.RUNNING
    "completed" -> ExchangeState.COMPLETED
    "needs_confirmation" -> ExchangeState.NEEDS_CONFIRMATION
    "needs_clarification" -> ExchangeState.NEEDS_CLARIFICATION
    "cancelled" -> ExchangeState.CANCELLED
    else -> ExchangeState.FAILED
}

/** Null for an event this version does not know: it is skipped, not fatal. */
fun EventDto.toDomain(): GatewayEvent? = when (type) {
    "resync" -> lastSeq?.let { GatewayEvent.Resync(it) }
    "exchange" -> {
        val exchange = payload?.let {
            try {
                lenientJson.decodeFromJsonElement<ExchangeDto>(it)
            } catch (_: SerializationException) {
                null
            }
        }
        if (seq != null && exchange != null) GatewayEvent.ExchangeChanged(seq, exchange.toDomain()) else null
    }
    else -> null
}
