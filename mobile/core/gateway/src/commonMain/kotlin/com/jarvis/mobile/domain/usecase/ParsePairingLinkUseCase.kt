package com.jarvis.mobile.domain.usecase

import com.jarvis.mobile.domain.model.AppError
import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.PairingLink

/** Reads the `jarvis://pair?...` link carried by the QR code shown on the Mac. */
class ParsePairingLinkUseCase {
    operator fun invoke(raw: String): AppResult<PairingLink> {
        val link = parse(raw.trim())
        return if (link == null) AppResult.Failure(AppError.InvalidLink) else AppResult.Success(link)
    }

    private fun parse(text: String): PairingLink? {
        if (!text.startsWith(PREFIX)) return null
        val query = parseQuery(text.removePrefix(PREFIX)) ?: return null
        val hosts = query["hosts"].orEmpty().split(',').map { it.trim() }.filter { it.isNotEmpty() }
        val port = query["port"]?.toIntOrNull()
        val fingerprint = query["fp"].orEmpty().lowercase()
        val code = query["code"].orEmpty()
        val valid = query["v"] == SUPPORTED_VERSION &&
            hosts.isNotEmpty() && hosts.all(::isHost) &&
            port != null && port in PORTS &&
            FINGERPRINT.matches(fingerprint) &&
            code.isNotEmpty()
        return if (valid) PairingLink(hosts, port!!, fingerprint, code, query["name"].orEmpty()) else null
    }

    private fun parseQuery(query: String): Map<String, String>? {
        val values = mutableMapOf<String, String>()
        for (pair in query.split('&')) {
            val key = pair.substringBefore('=')
            val value = percentDecode(pair.substringAfter('=', "")) ?: return null
            values[key] = value
        }
        return values
    }

    private fun isHost(host: String): Boolean = host.length <= MAX_HOST_LENGTH && HOST.matches(host)

    private companion object {
        const val PREFIX = "jarvis://pair?"
        const val SUPPORTED_VERSION = "1"
        const val MAX_HOST_LENGTH = 253
        val PORTS = 1..65535
        val FINGERPRINT = Regex("[0-9a-f]{64}")

        // A name or an address, never a path, a user or a scheme: the app builds the URL itself.
        val HOST = Regex("[A-Za-z0-9]([A-Za-z0-9.:-]*[A-Za-z0-9])?")
    }
}

/** Decodes %XX sequences as UTF-8; null when the text is malformed. */
internal fun percentDecode(text: String): String? {
    if ('%' !in text) return text
    val bytes = ArrayList<Byte>(text.length)
    var index = 0
    while (index < text.length) {
        val char = text[index]
        if (char == '%') {
            val byte = text.substring(index + 1, minOf(index + HEX_PAIR_END, text.length))
                .takeIf { it.length == 2 }
                ?.toIntOrNull(HEX)
                ?: return null
            bytes.add(byte.toByte())
            index += HEX_PAIR_END
        } else {
            char.toString().encodeToByteArray().forEach(bytes::add)
            index++
        }
    }
    return runCatching { bytes.toByteArray().decodeToString(throwOnInvalidSequence = true) }.getOrNull()
}

private const val HEX = 16
private const val HEX_PAIR_END = 3
