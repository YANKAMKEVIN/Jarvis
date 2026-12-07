package com.jarvis.mobile.app

import android.app.Application
import com.jarvis.mobile.di.initKoin
import org.koin.android.ext.koin.androidContext

class JarvisApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        initKoin { androidContext(this@JarvisApplication) }
    }
}
