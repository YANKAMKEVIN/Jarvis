package com.jarvis.mobile.platform

import com.jarvis.mobile.data.local.SecureStore
import com.russhwolf.settings.ExperimentalSettingsImplementation
import com.russhwolf.settings.KeychainSettings

/** Values kept in the iOS Keychain, under this app's own service name. */
@OptIn(ExperimentalSettingsImplementation::class)
internal class KeychainSecureStore : SecureStore {
    private val keychain = KeychainSettings(service = SERVICE)

    override suspend fun read(key: String): String? = keychain.getStringOrNull(key)

    override suspend fun write(key: String, value: String) = keychain.putString(key, value)

    override suspend fun remove(key: String) = keychain.remove(key)

    private companion object {
        const val SERVICE = "com.jarvis.mobile"
    }
}
