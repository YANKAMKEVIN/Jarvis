package com.jarvis.mobile.data.repository

import com.jarvis.mobile.data.remote.Endpoint
import com.jarvis.mobile.data.remote.GatewayException
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.PairedGateway
import com.jarvis.mobile.fakes.FakeGatewayApi
import com.jarvis.mobile.fakes.GATEWAY
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull

class GatewaySessionTest {
    private val api = FakeGatewayApi()
    private var paired: PairedGateway? = GATEWAY
    private val session = GatewaySession(EndpointProber(api)) { paired }

    private suspend fun hostUsed(): String = session.call { it.host }

    @Test
    fun `sans appairage aucune requete ne part`() = runTest {
        paired = null

        assertEquals(AppError.NotPaired, assertFailsWith<GatewayException> { hostUsed() }.error)
        assertEquals(emptyList(), api.calls)
    }

    @Test
    fun `utilise l'adresse qui repond et s'en souvient`() = runTest {
        api.reachableHosts = setOf("home")

        assertEquals("home", hostUsed())
        assertEquals("home", hostUsed())

        assertEquals(1, api.calls.count { it == "hello@home" })
    }

    @Test
    fun `la requete porte le jeton et l'empreinte du Mac appaire`() = runTest {
        val endpoint = session.call { it }

        assertEquals(Endpoint(endpoint.host, 8765, GATEWAY.fingerprint, "token-1"), endpoint)
    }

    @Test
    fun `aucune adresse ne repond`() = runTest {
        api.reachableHosts = emptySet()

        assertEquals(AppError.Unreachable, assertFailsWith<GatewayException> { hostUsed() }.error)
    }

    @Test
    fun `en changeant de reseau la requete repart par l'autre adresse`() = runTest {
        api.reachableHosts = setOf("home")
        hostUsed()
        api.reachableHosts = setOf("tailscale")
        val attempts = mutableListOf<String>()

        val host = session.call { endpoint ->
            attempts += endpoint.host
            if (endpoint.host !in api.reachableHosts) throw GatewayException(AppError.Unreachable)
            endpoint.host
        }

        assertEquals("tailscale", host)
        assertEquals(listOf("home", "tailscale"), attempts)
        assertEquals("tailscale", hostUsed())
    }

    @Test
    fun `une requete echouee n'est jamais rejouee sur la meme adresse`() = runTest {
        api.reachableHosts = setOf("home")
        var attempts = 0

        val failure = assertFailsWith<GatewayException> {
            session.call<Unit> {
                attempts++
                throw GatewayException(AppError.Unreachable)
            }
        }

        assertEquals(AppError.Unreachable, failure.error)
        assertEquals(1, attempts)
    }

    @Test
    fun `un refus du Mac n'est pas une raison de changer d'adresse`() = runTest {
        var attempts = 0

        val failure = assertFailsWith<GatewayException> {
            session.call<Unit> {
                attempts++
                throw GatewayException(AppError.Unauthorized)
            }
        }

        assertEquals(AppError.Unauthorized, failure.error)
        assertEquals(1, attempts)
    }

    @Test
    fun `un nouvel appairage ne reutilise pas l'adresse de l'ancien`() = runTest {
        api.reachableHosts = setOf("home", "bureau")
        assertEquals("home", session.call { it.host }.also { api.reachableHosts = setOf("bureau") })
        paired = GATEWAY.copy(hosts = listOf("bureau"), token = "token-2")

        val endpoint = session.call { it }

        assertEquals("bureau", endpoint.host)
        assertEquals("token-2", endpoint.token)
    }

    @Test
    fun `la sonde rend null quand rien ne repond`() = runTest {
        api.reachableHosts = emptySet()

        assertNull(EndpointProber(api).firstReachable(GATEWAY.endpoints()))
        assertNull(EndpointProber(api).firstReachable(emptyList()))
    }
}
