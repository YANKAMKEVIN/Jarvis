package com.jarvis.mobile.data.remote

import java.io.File
import java.nio.file.Files
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import kotlin.test.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertFailsWith

class FingerprintTrustManagerTest {
    private val certificate = selfSignedCertificate("jarvis-test")
    private val fingerprint = MessageDigest.getInstance("SHA-256").digest(certificate.encoded)
        .joinToString("") { "%02x".format(it) }

    @Test
    fun `accepte le certificat du Mac appaire, quelle que soit la casse de l'empreinte`() {
        FingerprintTrustManager(fingerprint).checkServerTrusted(arrayOf(certificate), "ECDHE_ECDSA")
        FingerprintTrustManager(fingerprint.uppercase()).checkServerTrusted(arrayOf(certificate), "ECDHE_ECDSA")
    }

    @Test
    fun `refuse tout autre certificat`() {
        val other = selfSignedCertificate("autre-serveur")

        assertFailsWith<CertificateException> {
            FingerprintTrustManager(fingerprint).checkServerTrusted(arrayOf(other), "ECDHE_ECDSA")
        }
        assertFailsWith<CertificateException> {
            FingerprintTrustManager(fingerprint).checkServerTrusted(arrayOf(other, certificate), "ECDHE_ECDSA")
        }
    }

    @Test
    fun `refuse une chaine vide ou absente`() {
        assertFailsWith<CertificateException> { FingerprintTrustManager(fingerprint).checkServerTrusted(emptyArray(), "RSA") }
        assertFailsWith<CertificateException> { FingerprintTrustManager(fingerprint).checkServerTrusted(null, "RSA") }
    }

    @Test
    fun `ne fait confiance a aucun client ni a aucune autorite`() {
        val manager = FingerprintTrustManager(fingerprint)

        assertFailsWith<CertificateException> { manager.checkClientTrusted(arrayOf(certificate), "RSA") }
        assertContentEquals(emptyArray(), manager.acceptedIssuers)
    }
}

/** A throwaway certificate made by the JDK's own keytool: no key is kept in the repository. */
private fun selfSignedCertificate(name: String): X509Certificate {
    val directory = Files.createTempDirectory("jarvis-cert").toFile()
    try {
        val store = File(directory, "test.p12")
        val keytool = File(System.getProperty("java.home"), "bin/keytool").path
        val command = listOf(
            keytool, "-genkeypair", "-alias", "test", "-keyalg", "EC", "-dname", "CN=$name", "-validity", "2",
            "-storetype", "PKCS12", "-keystore", store.path, "-storepass", "changeit", "-keypass", "changeit",
        )
        val exit = ProcessBuilder(command).redirectErrorStream(true).start().also { it.inputStream.readBytes() }.waitFor()
        check(exit == 0) { "keytool failed" }
        val keyStore = KeyStore.getInstance("PKCS12")
        store.inputStream().use { keyStore.load(it, "changeit".toCharArray()) }
        return keyStore.getCertificate("test") as X509Certificate
    } finally {
        directory.deleteRecursively()
    }
}
