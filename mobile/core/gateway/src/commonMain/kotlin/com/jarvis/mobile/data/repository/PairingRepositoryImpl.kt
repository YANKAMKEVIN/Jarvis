package com.jarvis.mobile.data.repository

import com.jarvis.mobile.data.local.GatewayStore
import com.jarvis.mobile.data.remote.Endpoint
import com.jarvis.mobile.data.remote.GatewayApi
import com.jarvis.mobile.data.remote.GatewayException
import com.jarvis.mobile.data.remote.PairedDto
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.PairedGateway
import com.jarvis.mobile.domain.model.PairingLink
import com.jarvis.mobile.domain.repository.PairingRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class PairingRepositoryImpl(
    private val api: GatewayApi,
    private val prober: EndpointProber,
    private val store: GatewayStore,
) : PairingRepository {
    private val state = MutableStateFlow<PairedGateway?>(null)
    override val gateway: StateFlow<PairedGateway?> = state.asStateFlow()

    override suspend fun load(): PairedGateway? = store.read().also { state.value = it }

    override suspend fun pair(link: PairingLink, deviceName: String): AppResult<PairedGateway> {
        val candidates = link.hosts.map { Endpoint(it, link.port, link.fingerprint) }
        val endpoint = prober.firstReachable(candidates) ?: return AppResult.Failure(AppError.Unreachable)
        val paired = try {
            api.pair(endpoint, link.code, deviceName)
        } catch (failure: GatewayException) {
            return AppResult.Failure(failure.error)
        }
        return remember(link, paired)
    }

    private suspend fun remember(link: PairingLink, paired: PairedDto): AppResult<PairedGateway> {
        if (paired.token.isEmpty()) return AppResult.Failure(AppError.Unexpected)
        val gateway = PairedGateway(
            name = paired.name.ifBlank { link.name },
            hosts = link.hosts,
            port = link.port,
            fingerprint = link.fingerprint,
            token = paired.token,
        )
        store.write(gateway)
        state.value = gateway
        return AppResult.Success(gateway)
    }

    override suspend fun updateHosts(hosts: List<String>) {
        val gateway = state.value ?: return
        if (hosts.isEmpty() || hosts == gateway.hosts) return
        val updated = gateway.copy(hosts = hosts)
        store.write(updated)
        state.value = updated
    }

    override suspend fun unpair() {
        val gateway = state.value
        // Forget locally first: the phone must stop holding the token even if the Mac is off.
        store.clear()
        state.value = null
        if (gateway == null) return
        try {
            prober.firstReachable(gateway.endpoints())?.let { api.unpair(it) }
        } catch (_: GatewayException) {
            // The Mac keeps the device until it is revoked there; nothing more the phone can do.
        }
    }
}
