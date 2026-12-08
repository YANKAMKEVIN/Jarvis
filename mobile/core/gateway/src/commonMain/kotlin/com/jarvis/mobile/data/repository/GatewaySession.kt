package com.jarvis.mobile.data.repository

import com.jarvis.mobile.data.remote.Endpoint
import com.jarvis.mobile.data.remote.GatewayApi
import com.jarvis.mobile.data.remote.GatewayException
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.PairedGateway
import kotlinx.coroutines.channels.ProducerScope
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.flow.firstOrNull
import kotlinx.coroutines.launch

/** An address that answered, and the addresses the Mac says it has now (empty if it did not say). */
data class Answer(val endpoint: Endpoint, val announcedHosts: List<String>)

/** Finds which of the Mac's addresses answers from where the phone is now. */
class EndpointProber(private val api: GatewayApi) {
    /** Asks every address at once and keeps the first that answers; null when none does. */
    suspend fun firstAnswer(candidates: List<Endpoint>): Answer? =
        channelFlow { candidates.forEach { candidate -> launch { probe(candidate) } } }.firstOrNull()

    suspend fun firstReachable(candidates: List<Endpoint>): Endpoint? = firstAnswer(candidates)?.endpoint

    private suspend fun ProducerScope<Answer>.probe(candidate: Endpoint) {
        try {
            send(Answer(candidate, api.hello(candidate).hosts))
        } catch (_: GatewayException) {
            // Not reachable through this address: another one may be.
        }
    }
}

/**
 * Sends authenticated requests to the paired Mac through whichever address works:
 * the home network at home, Tailscale outside. When the Mac announces new addresses (the home
 * router gave it another one), [onAddressesChanged] keeps them for next time.
 */
class GatewaySession(
    private val prober: EndpointProber,
    private val onAddressesChanged: suspend (List<String>) -> Unit = {},
    private val paired: () -> PairedGateway?,
) {
    private var known: Endpoint? = null

    suspend fun <T> call(block: suspend (Endpoint) -> T): T {
        val gateway = paired() ?: throw GatewayException(AppError.NotPaired)
        val first = known?.takeIf { it.belongsTo(gateway) } ?: locate(gateway)
        return try {
            block(first)
        } catch (failure: GatewayException) {
            block(alternativeTo(first, gateway, failure))
        }
    }

    /**
     * The phone may have changed network: another address to retry through, or [failure] rethrown.
     * Never the same address: repeating a request there could run it twice.
     */
    private suspend fun alternativeTo(failed: Endpoint, gateway: PairedGateway, failure: GatewayException): Endpoint {
        if (failure.error != AppError.Unreachable) throw failure
        known = null
        val other = prober.firstAnswer(gateway.endpoints().filter { it.host != failed.host }) ?: throw failure
        return adopt(other, gateway)
    }

    private suspend fun locate(gateway: PairedGateway): Endpoint =
        prober.firstAnswer(gateway.endpoints())?.let { adopt(it, gateway) }
            ?: throw GatewayException(AppError.Unreachable)

    private suspend fun adopt(answer: Answer, gateway: PairedGateway): Endpoint {
        known = answer.endpoint
        val current = updatedHosts(gateway.hosts, answer)
        if (current != gateway.hosts) onAddressesChanged(current)
        return answer.endpoint
    }

    private fun Endpoint.belongsTo(gateway: PairedGateway) =
        host in gateway.hosts && port == gateway.port && fingerprint == gateway.fingerprint && token == gateway.token
}

/**
 * The Mac's own list wins, in its order (Tailscale first); the address that just answered is kept
 * even if the Mac did not list it. Without an announcement nothing changes.
 */
internal fun updatedHosts(known: List<String>, answer: Answer): List<String> =
    if (answer.announcedHosts.none { it.isNotBlank() }) known else (answer.announcedHosts.filter { it.isNotBlank() } + answer.endpoint.host).distinct()

internal fun PairedGateway.endpoints(): List<Endpoint> = hosts.map { Endpoint(it, port, fingerprint, token) }
