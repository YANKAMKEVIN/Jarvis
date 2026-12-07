package com.jarvis.mobile.platform

import android.content.Context
import android.os.Build
import android.provider.Settings
import com.jarvis.mobile.data.local.SecureStore
import com.jarvis.mobile.presentation.pairing.DeviceNameProvider
import org.koin.android.ext.koin.androidContext
import org.koin.core.module.Module
import org.koin.dsl.module

actual val platformModule: Module = module {
    single<SecureStore> { KeystoreSecureStore(androidContext()) }
    single<DeviceNameProvider> {
        val context = androidContext()
        DeviceNameProvider { deviceName(context) }
    }
}

/** The name the owner gave the phone ("Galaxy S24 de Kevin"), or its model when there is none. */
private fun deviceName(context: Context): String =
    Settings.Global.getString(context.contentResolver, Settings.Global.DEVICE_NAME)?.takeIf { it.isNotBlank() } ?: Build.MODEL
