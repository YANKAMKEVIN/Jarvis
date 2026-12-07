package com.jarvis.mobile.data.remote

import io.ktor.client.HttpClient
import io.ktor.client.engine.darwin.Darwin
import kotlinx.cinterop.ExperimentalForeignApi
import kotlinx.cinterop.addressOf
import kotlinx.cinterop.convert
import kotlinx.cinterop.usePinned
import platform.CoreCrypto.CC_SHA256
import platform.CoreCrypto.CC_SHA256_DIGEST_LENGTH
import platform.CoreFoundation.CFDataGetBytePtr
import platform.CoreFoundation.CFDataGetLength
import platform.CoreFoundation.CFRelease
import platform.Foundation.NSURLAuthenticationChallenge
import platform.Foundation.NSURLAuthenticationMethodServerTrust
import platform.Foundation.NSURLCredential
import platform.Foundation.NSURLSessionAuthChallengeCancelAuthenticationChallenge
import platform.Foundation.NSURLSessionAuthChallengeUseCredential
import platform.Foundation.credentialForTrust
import platform.Foundation.serverTrust
import platform.Security.SecCertificateCopyData
import platform.Security.SecTrustGetCertificateAtIndex
import platform.Security.SecTrustGetCertificateCount

@OptIn(ExperimentalForeignApi::class)
actual fun platformPinnedClientFactory(): PinnedClientFactory = PinnedClientFactory { fingerprint ->
    HttpClient(Darwin) {
        engine {
            handleChallenge { _, _, challenge, completionHandler ->
                val trust = challenge.protectionSpace.serverTrust
                if (trust != null && leafFingerprint(challenge) == fingerprint.lowercase()) {
                    completionHandler(NSURLSessionAuthChallengeUseCredential, NSURLCredential.credentialForTrust(trust))
                } else {
                    completionHandler(NSURLSessionAuthChallengeCancelAuthenticationChallenge, null)
                }
            }
        }
    }
}

/** SHA-256 (lowercase hex) of the server's own certificate, or null when there is none to check. */
@OptIn(ExperimentalForeignApi::class)
private fun leafFingerprint(challenge: NSURLAuthenticationChallenge): String? {
    val space = challenge.protectionSpace
    val trust = space.serverTrust?.takeIf { space.authenticationMethod == NSURLAuthenticationMethodServerTrust }
    val certificate = trust?.takeIf { SecTrustGetCertificateCount(it) > 0 }?.let { SecTrustGetCertificateAtIndex(it, 0) }
    val data = certificate?.let { SecCertificateCopyData(it) } ?: return null
    try {
        val digest = UByteArray(CC_SHA256_DIGEST_LENGTH)
        digest.usePinned { pinned ->
            CC_SHA256(CFDataGetBytePtr(data), CFDataGetLength(data).convert(), pinned.addressOf(0))
        }
        return digest.joinToString("") { it.toString(HEX).padStart(2, '0') }
    } finally {
        CFRelease(data)
    }
}

private const val HEX = 16
