package com.jarvis.mobile

import com.jarvis.mobile.di.initKoin
import com.jarvis.mobile.platform.IncomingLinks
import org.koin.mp.KoinPlatform

/** Called from iOSApp.swift at launch. */
fun startJarvis() = initKoin()

/** Called from iOSApp.swift when the system opens the app with a jarvis://pair link. */
fun openLink(link: String) = KoinPlatform.getKoin().get<IncomingLinks>().offer(link)
