package com.jarvis.mobile.fakes

import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.ConnectionState
import com.jarvis.mobile.domain.model.Exchange
import com.jarvis.mobile.domain.model.ExchangeState
import com.jarvis.mobile.domain.model.PairedGateway
import com.jarvis.mobile.domain.model.PairingLink
import com.jarvis.mobile.domain.repository.ConversationRepository
import com.jarvis.mobile.domain.repository.PairingRepository
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.flow.MutableStateFlow

val GATEWAY = PairedGateway("Mac de Kevin", listOf("tailscale", "home"), 8765, "ab".repeat(32), "token-1")

fun exchange(id: String, state: ExchangeState = ExchangeState.RUNNING, text: String = "Ouvre Safari") =
    Exchange(id, 0, text, 100_000, state, null, 0, null, null, null)

class FakePairingRepository : PairingRepository {
    override val gateway = MutableStateFlow<PairedGateway?>(null)
    var stored: PairedGateway? = null
    var pairResult: AppResult<PairedGateway> = AppResult.Success(GATEWAY)
    val pairCalls = mutableListOf<Pair<PairingLink, String>>()
    var unpaired = 0

    override suspend fun load(): PairedGateway? = stored.also { gateway.value = it }

    override suspend fun pair(link: PairingLink, deviceName: String): AppResult<PairedGateway> {
        pairCalls += link to deviceName
        return pairResult.also { if (it is AppResult.Success) gateway.value = it.value }
    }

    override suspend fun updateHosts(hosts: List<String>) {
        gateway.value = gateway.value?.copy(hosts = hosts)
    }

    override suspend fun unpair() {
        unpaired++
        gateway.value = null
    }
}

class FakeConversationRepository : ConversationRepository {
    override val exchanges = MutableStateFlow<List<Exchange>>(emptyList())
    override val connection = MutableStateFlow(ConnectionState.CONNECTING)
    val calls = mutableListOf<String>()
    var result: AppResult<Exchange> = AppResult.Success(exchange("m1"))
    var syncResult: AppError? = null

    override suspend fun sync(): AppResult.Failure {
        calls += "sync"
        return syncResult?.let { AppResult.Failure(it) } ?: awaitCancellation()
    }

    override suspend fun send(text: String) = record("send:$text")

    override suspend fun confirm(exchangeId: String) = record("confirm:$exchangeId")

    override suspend fun reject(exchangeId: String) = record("reject:$exchangeId")

    override suspend fun cancel(exchangeId: String) = record("cancel:$exchangeId")

    override suspend fun answer(exchangeId: String, text: String) = record("answer:$exchangeId:$text")

    override fun clear() {
        calls += "clear"
        exchanges.value = emptyList()
    }

    private fun record(call: String): AppResult<Exchange> {
        calls += call
        return result
    }
}
