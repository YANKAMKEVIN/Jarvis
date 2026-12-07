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

/** Finds which of the Mac's addresses answers from where the phone is now. */
class EndpointProber(private val api: GatewayApi) {
    /** Asks every address at once and keeps the first that answers; null when none does. */
    suspend fun firstReachable(candidates: List<Endpoint>): Endpoint? =
        channelFlow { candidates.forEach { candidate -> launch { probe(candidate) } } }.firstOrNull()

    private suspend fun ProducerScope<Endpoint>.probe(candidate: Endpoint) {
        try {
            api.hello(candidate)
            send(candidate)
        } catch (_: GatewayException) {
            // Not reachable through this address: another one may be.
        }
    }
}

/**
 * Sends authenticated requests to the paired Mac through whichever address works:
 * the home network at home, Tailscale outside.
 */
class GatewaySession(
    private val prober: EndpointProber,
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
        val other = prober.firstReachable(gateway.endpoints().filter { it.host != failed.host }) ?: throw failure
        known = other
        return other
    }

    private suspend fun locate(gateway: PairedGateway): Endpoint =
        prober.firstReachable(gateway.endpoints())?.also { known = it }
            ?: throw GatewayException(AppError.Unreachable)

    private fun Endpoint.belongsTo(gateway: PairedGateway) =
        host in gateway.hosts && port == gateway.port && fingerprint == gateway.fingerprint && token == gateway.token
}

internal fun PairedGateway.endpoints(): List<Endpoint> = hosts.map { Endpoint(it, port, fingerprint, token) }
