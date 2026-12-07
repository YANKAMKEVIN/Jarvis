package com.jarvis.mobile.domain.usecase

import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.PairingLink
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class ParsePairingLinkUseCaseTest {
    private val parse = ParsePairingLinkUseCase()
    private val fingerprint = "ab".repeat(32)

    private fun link(
        version: String = "1",
        hosts: String = "100.64.0.7%2C192.168.1.20",
        port: String = "8765",
        fp: String = fingerprint,
        code: String = "c-d_e",
    ) = "jarvis://pair?v=$version&hosts=$hosts&port=$port&fp=$fp&code=$code&name=Mac%20de%20K%C3%A9vin"

    @Test
    fun `lit le lien produit par le Mac`() {
        assertEquals(
            AppResult.Success(
                PairingLink(listOf("100.64.0.7", "192.168.1.20"), 8765, fingerprint, "c-d_e", "Mac de Kévin"),
            ),
            parse("  ${link()}\n"),
        )
    }

    @Test
    fun `accepte une empreinte en majuscules et la normalise`() {
        val parsed = parse(link(fp = fingerprint.uppercase())) as AppResult.Success

        assertEquals(fingerprint, parsed.value.fingerprint)
    }

    @Test
    fun `accepte un nom de machine et une adresse IPv6`() {
        val parsed = parse(link(hosts = "mac.tailnet.ts.net,fd7a:115c:a1e0::1")) as AppResult.Success

        assertEquals(listOf("mac.tailnet.ts.net", "fd7a:115c:a1e0::1"), parsed.value.hosts)
    }

    @Test
    fun `refuse tout ce qui n'est pas un lien d'appairage complet`() {
        val invalid = listOf(
            "",
            "https://example.com",
            "jarvis://autre?v=1",
            link(version = "2"),
            link(hosts = ""),
            link(hosts = "evil.com/path"),
            link(hosts = "user@evil.com"),
            link(hosts = "a".repeat(254)),
            link(port = "0"),
            link(port = "70000"),
            link(port = "abc"),
            link(fp = "abc"),
            link(fp = "zz".repeat(32)),
            link(code = ""),
            link(code = "%ZZ"),
            link(code = "%E9"),
            link(code = "abc%4"),
        )

        invalid.forEach { assertEquals(AppResult.Failure(AppError.InvalidLink), parse(it), it) }
    }

    @Test
    fun `decode les sequences pourcent en UTF-8`() {
        assertEquals("Mac de Kévin & co", percentDecode("Mac%20de%20K%C3%A9vin%20%26%20co"))
        assertEquals("sans rien", percentDecode("sans rien"))
        assertNull(percentDecode("%"))
        assertNull(percentDecode("%C3"))
    }
}
