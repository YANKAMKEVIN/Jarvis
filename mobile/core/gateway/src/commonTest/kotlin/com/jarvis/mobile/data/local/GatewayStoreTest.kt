package com.jarvis.mobile.data.local

import com.jarvis.mobile.fakes.FakeSecureStore
import com.jarvis.mobile.fakes.GATEWAY
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class GatewayStoreTest {
    private val secure = FakeSecureStore()
    private val store = GatewayStore(secure)

    @Test
    fun `relit le Mac appaire tel qu'il a ete enregistre`() = runTest {
        assertNull(store.read())

        store.write(GATEWAY)

        assertEquals(GATEWAY, GatewayStore(secure).read())
        assertTrue("\"version\":1" in secure.values.getValue("paired_gateway"))
    }

    @Test
    fun `oublie le Mac`() = runTest {
        store.write(GATEWAY)

        store.clear()

        assertNull(store.read())
        assertTrue(secure.values.isEmpty())
    }

    @Test
    fun `une entree illisible ou d'un autre format impose un nouvel appairage`() = runTest {
        val unusable = listOf(
            "pas du json",
            "[]",
            "{}",
            """{"version":2,"hosts":["home"],"token":"t"}""",
            """{"version":1,"hosts":[],"token":"t"}""",
            """{"version":1,"hosts":["home"],"token":""}""",
            """{"version":1,"hosts":"home","token":"t"}""",
        )

        unusable.forEach { raw ->
            secure.values["paired_gateway"] = raw
            assertNull(store.read(), raw)
        }
    }

    @Test
    fun `ignore les champs ajoutes par une version plus recente`() = runTest {
        secure.values["paired_gateway"] =
            """{"version":1,"name":"Mac","hosts":["home"],"port":8765,"fingerprint":"ab","token":"t","futur":true}"""

        assertEquals("t", store.read()?.token)
    }
}
