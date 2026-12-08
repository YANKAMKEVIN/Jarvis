package com.jarvis.mobile.data.repository

import com.jarvis.mobile.data.local.GatewayStore
import com.jarvis.mobile.data.remote.PairedDto
import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.PairedGateway
import com.jarvis.mobile.domain.model.PairingLink
import com.jarvis.mobile.fakes.FakeGatewayApi
import com.jarvis.mobile.fakes.FakeSecureStore
import com.jarvis.mobile.fakes.GATEWAY
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class PairingRepositoryImplTest {
    private val api = FakeGatewayApi()
    private val secure = FakeSecureStore()
    private val repository = PairingRepositoryImpl(api, EndpointProber(api), GatewayStore(secure))
    private val link = PairingLink(listOf("tailscale", "home"), 8765, "ab".repeat(32), "c-d_e", "Mac du QR")

    @Test
    fun `l'appairage enregistre le Mac et son jeton`() = runTest {
        api.reachableHosts = setOf("home")

        val result = repository.pair(link, "Galaxy S24")

        val expected = PairedGateway("Mac de Kevin", listOf("tailscale", "home"), 8765, "ab".repeat(32), "token-1")
        assertEquals(AppResult.Success(expected), result)
        assertEquals(expected, repository.gateway.value)
        assertEquals(expected, GatewayStore(secure).read())
        assertTrue("pair:c-d_e:Galaxy S24@home" in api.calls)
    }

    @Test
    fun `garde le nom du QR code si le Mac n'en donne pas`() = runTest {
        api.pairResult = PairedDto(token = "t", name = " ")

        val result = repository.pair(link, "S24") as AppResult.Success

        assertEquals("Mac du QR", result.value.name)
    }

    @Test
    fun `Mac injoignable rien n'est enregistre`() = runTest {
        api.reachableHosts = emptySet()

        assertEquals(AppResult.Failure(AppError.Unreachable), repository.pair(link, "S24"))
        assertNull(repository.gateway.value)
        assertTrue(secure.values.isEmpty())
    }

    @Test
    fun `code refuse rien n'est enregistre`() = runTest {
        api.failure = AppError.InvalidCode

        assertEquals(AppResult.Failure(AppError.InvalidCode), repository.pair(link, "S24"))
        assertTrue(secure.values.isEmpty())
    }

    @Test
    fun `un jeton vide n'est pas un appairage`() = runTest {
        api.pairResult = PairedDto(token = "")

        assertEquals(AppResult.Failure(AppError.Unexpected), repository.pair(link, "S24"))
        assertNull(repository.gateway.value)
    }

    @Test
    fun `au demarrage le Mac enregistre est recharge`() = runTest {
        GatewayStore(secure).write(GATEWAY)

        assertNull(repository.gateway.value)
        assertEquals(GATEWAY, repository.load())
        assertEquals(GATEWAY, repository.gateway.value)
    }

    @Test
    fun `desappairer efface le jeton et previent le Mac`() = runTest {
        repository.pair(link, "S24")

        repository.unpair()

        assertNull(repository.gateway.value)
        assertTrue(secure.values.isEmpty())
        assertTrue(api.calls.any { it.startsWith("unpair:token-1@") })
    }

    @Test
    fun `desappairer fonctionne Mac eteint ou jeton deja revoque`() = runTest {
        repository.pair(link, "S24")
        api.reachableHosts = emptySet()
        repository.unpair()
        assertTrue(secure.values.isEmpty())

        api.reachableHosts = setOf("home")
        repository.pair(link, "S24")
        api.failure = AppError.Unauthorized
        repository.unpair()

        assertNull(repository.gateway.value)
        assertTrue(secure.values.isEmpty())
    }

    @Test
    fun `desappairer sans Mac ne contacte personne`() = runTest {
        repository.unpair()

        assertEquals(emptyList(), api.calls)
    }

    @Test
    fun `les nouvelles adresses du Mac sont gardees pour la prochaine fois`() = runTest {
        api.reachableHosts = setOf("home")
        repository.pair(link, "Galaxy S24")

        repository.updateHosts(listOf("tailscale", "nouvelle-box"))

        assertEquals(listOf("tailscale", "nouvelle-box"), repository.gateway.value?.hosts)
        assertEquals(listOf("tailscale", "nouvelle-box"), GatewayStore(secure).read()?.hosts)
    }

    @Test
    fun `sans appairage ou sans adresse rien n'est ecrit`() = runTest {
        repository.updateHosts(listOf("tailscale"))
        assertNull(repository.gateway.value)
        assertNull(GatewayStore(secure).read())

        api.reachableHosts = setOf("home")
        repository.pair(link, "Galaxy S24")
        repository.updateHosts(emptyList())

        assertEquals(listOf("tailscale", "home"), GatewayStore(secure).read()?.hosts)
    }
}
