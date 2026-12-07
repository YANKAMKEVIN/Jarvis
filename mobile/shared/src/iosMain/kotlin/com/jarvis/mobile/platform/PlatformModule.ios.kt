package com.jarvis.mobile.platform

import com.jarvis.mobile.data.local.SecureStore
import com.jarvis.mobile.presentation.pairing.DeviceNameProvider
import org.koin.core.module.Module
import org.koin.dsl.module
import platform.UIKit.UIDevice

actual val platformModule: Module = module {
    single<SecureStore> { KeychainSecureStore() }
    single<DeviceNameProvider> { DeviceNameProvider { UIDevice.currentDevice.name } }
}
