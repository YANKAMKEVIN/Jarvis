package com.jarvis.mobile.app

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.jarvis.mobile.platform.IncomingLinks
import com.jarvis.mobile.ui.app.JarvisApp
import org.koin.android.ext.android.inject

class MainActivity : ComponentActivity() {
    private val incomingLinks: IncomingLinks by inject()

    override fun onCreate(savedInstanceState: Bundle?) {
        // Jarvis is drawn at night whatever the system theme: light system-bar icons, always.
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        // Not after a rotation: the link that opened the app was already handed over.
        if (savedInstanceState == null) offerLink(intent)
        setContent { JarvisApp() }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        offerLink(intent)
    }

    /** A jarvis://pair link (the Mac's QR code read by the phone's camera) goes to the pairing screen. */
    private fun offerLink(intent: Intent?) {
        intent?.dataString?.let(incomingLinks::offer)
    }
}
