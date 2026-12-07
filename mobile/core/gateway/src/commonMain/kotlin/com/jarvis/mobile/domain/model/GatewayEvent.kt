package com.jarvis.mobile.domain.model

/** What the Mac pushes while the app is connected. */
sealed interface GatewayEvent {
    val seq: Long

    data class ExchangeChanged(override val seq: Long, val exchange: Exchange) : GatewayEvent

    /** The phone missed events that are gone: reload the conversation. */
    data class Resync(override val seq: Long) : GatewayEvent
}
