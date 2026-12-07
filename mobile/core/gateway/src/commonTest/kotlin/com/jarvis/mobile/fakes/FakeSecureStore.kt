package com.jarvis.mobile.fakes

import com.jarvis.mobile.data.local.SecureStore

class FakeSecureStore : SecureStore {
    val values = mutableMapOf<String, String>()

    override suspend fun read(key: String): String? = values[key]

    override suspend fun write(key: String, value: String) {
        values[key] = value
    }

    override suspend fun remove(key: String) {
        values.remove(key)
    }
}
