package com.jarvis.mobile.data.local

/** Small key-value storage encrypted by the platform (Android Keystore, iOS Keychain). */
interface SecureStore {
    suspend fun read(key: String): String?

    suspend fun write(key: String, value: String)

    suspend fun remove(key: String)
}
