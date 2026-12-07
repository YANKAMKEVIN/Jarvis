package com.jarvis.mobile.data.remote

import io.ktor.client.HttpClient
import io.ktor.client.engine.okhttp.OkHttp
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

actual fun platformPinnedClientFactory(): PinnedClientFactory = PinnedClientFactory { fingerprint ->
    val trustManager = FingerprintTrustManager(fingerprint)
    val context = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trustManager), null) }
    HttpClient(OkHttp) {
        engine {
            config {
                sslSocketFactory(context.socketFactory, trustManager)
                // The Mac is reached by address and its certificate names no host:
                // identity comes from the pinned fingerprint, checked by the trust manager.
                hostnameVerifier { _, _ -> true }
            }
        }
    }
}

/** Accepts exactly one server certificate: the one whose SHA-256 was read from the pairing QR code. */
internal class FingerprintTrustManager(private val expected: String) : X509TrustManager {
    override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        val leaf = chain?.firstOrNull() ?: throw CertificateException("No server certificate")
        val actual = MessageDigest.getInstance("SHA-256").digest(leaf.encoded).toHex()
        // Constant-time comparison is not needed: both values are public.
        if (!actual.equals(expected, ignoreCase = true)) {
            throw CertificateException("Certificate does not match the paired Mac")
        }
    }

    override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) =
        throw CertificateException("Client certificates are not used")

    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
}

private fun ByteArray.toHex(): String = joinToString("") { byte -> (byte.toInt() and BYTE_MASK).toString(HEX).padStart(2, '0') }

private const val BYTE_MASK = 0xff
private const val HEX = 16
