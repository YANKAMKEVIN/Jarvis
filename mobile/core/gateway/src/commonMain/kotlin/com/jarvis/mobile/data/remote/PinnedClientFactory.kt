package com.jarvis.mobile.data.remote

import io.ktor.client.HttpClient

/**
 * Builds an HTTP client that trusts one certificate only: the one whose SHA-256 fingerprint
 * (lowercase hex of the DER encoding) was read from the pairing QR code.
 */
fun interface PinnedClientFactory {
    fun create(fingerprint: String): HttpClient
}

/** The platform's client: OkHttp on Android and the JVM, NSURLSession on iOS. */
expect fun platformPinnedClientFactory(): PinnedClientFactory
