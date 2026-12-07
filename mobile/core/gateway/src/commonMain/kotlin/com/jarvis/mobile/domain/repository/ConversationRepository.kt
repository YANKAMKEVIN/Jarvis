package com.jarvis.mobile.domain.repository

import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.Exchange
import kotlinx.coroutines.flow.StateFlow

interface ConversationRepository {
    /** Oldest first. */
    val exchanges: StateFlow<List<Exchange>>
    val connection: StateFlow<ConnectionState>

    /**
     * Keeps the conversation in step with the Mac until cancelled, reconnecting as needed.
     * Returns only when the Mac refuses this phone ([AppResult.Failure] with Unauthorized or NotPaired).
     */
    suspend fun sync(): AppResult.Failure

    suspend fun send(text: String): AppResult<Exchange>

    suspend fun confirm(exchangeId: String): AppResult<Exchange>

    suspend fun reject(exchangeId: String): AppResult<Exchange>

    suspend fun cancel(exchangeId: String): AppResult<Exchange>

    suspend fun answer(exchangeId: String, text: String): AppResult<Exchange>

    /** Empties the conversation shown on this phone (after unpairing). */
    fun clear()
}
