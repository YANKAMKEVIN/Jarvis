package com.jarvis.mobile.ui.app

import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.Confirmation
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.domain.repository.ConversationRepository
import com.jarvis.mobile.fakes.exchange
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.flow.MutableStateFlow

/** A Mac that always wants to send a WhatsApp message to Paul, and does once the owner agrees. */
class ScriptedConversationRepository : ConversationRepository {
    override val exchanges = MutableStateFlow<List<Exchange>>(emptyList())
    override val connection = MutableStateFlow(ConnectionState.CONNECTING)

    override suspend fun sync(): AppResult.Failure {
        connection.value = ConnectionState.ONLINE
        awaitCancellation()
    }

    override suspend fun send(text: String): AppResult<Exchange> {
        val asked = exchange("m${exchanges.value.size + 1}", ExchangeState.NEEDS_CONFIRMATION, text)
            .copy(confirmation = Confirmation("prepare_send_message", "WhatsApp", "Paul", "J’arrive."))
        exchanges.value += asked
        return AppResult.Success(asked)
    }

    override suspend fun confirm(exchangeId: String) = settle(exchangeId, ExchangeState.COMPLETED, "Message envoyé à Paul.")

    override suspend fun reject(exchangeId: String) = settle(exchangeId, ExchangeState.CANCELLED, null)

    override suspend fun cancel(exchangeId: String) = settle(exchangeId, ExchangeState.CANCELLED, null)

    override suspend fun answer(exchangeId: String, text: String) = settle(exchangeId, ExchangeState.COMPLETED, text)

    override fun clear() {
        exchanges.value = emptyList()
        connection.value = ConnectionState.CONNECTING
    }

    private fun settle(exchangeId: String, state: ExchangeState, reply: String?): AppResult<Exchange> {
        val settled = exchanges.value.first { it.id == exchangeId }.copy(state = state, reply = reply, confirmation = null)
        exchanges.value = exchanges.value.map { if (it.id == exchangeId) settled else it }
        return AppResult.Success(settled)
    }
}
