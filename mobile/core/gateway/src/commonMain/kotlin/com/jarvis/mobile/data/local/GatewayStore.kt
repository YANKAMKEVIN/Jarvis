package com.jarvis.mobile.data.local

import com.jarvis.mobile.domain.model.PairedGateway
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

/** Persists the paired Mac, token included, in the platform's secure storage. */
class GatewayStore(private val store: SecureStore) {
    private val json = Json { ignoreUnknownKeys = true }

    suspend fun read(): PairedGateway? {
        val raw = store.read(KEY) ?: return null
        val saved = try {
            json.decodeFromString<SavedGateway>(raw)
        } catch (_: SerializationException) {
            null
        } catch (_: IllegalArgumentException) {
            null
        }
        // An unreadable or future-format entry means pairing again; never guess a token.
        return saved?.takeIf { it.version == VERSION && it.hosts.isNotEmpty() && it.token.isNotEmpty() }?.toDomain()
    }

    suspend fun write(gateway: PairedGateway) {
        store.write(KEY, json.encodeToString(SavedGateway.serializer(), gateway.toSaved()))
    }

    suspend fun clear() = store.remove(KEY)

    @Serializable
    private data class SavedGateway(
        val version: Int = 0,
        val name: String = "",
        val hosts: List<String> = emptyList(),
        val port: Int = 0,
        val fingerprint: String = "",
        val token: String = "",
    ) {
        fun toDomain() = PairedGateway(name, hosts, port, fingerprint, token)
    }

    private fun PairedGateway.toSaved() = SavedGateway(VERSION, name, hosts, port, fingerprint, token)

    private companion object {
        const val KEY = "paired_gateway"
        const val VERSION = 1
    }
}
