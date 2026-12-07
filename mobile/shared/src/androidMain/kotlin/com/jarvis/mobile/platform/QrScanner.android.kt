package com.jarvis.mobile.platform

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume

@Composable
actual fun rememberQrScanner(): QrScanner? {
    val context = LocalContext.current
    return remember(context) { GoogleCodeScanner(context) }
}

/**
 * Google's own scanner screen (Play services): the camera is opened by the system, so the app asks
 * for no camera permission and never sees an image, only the text of the code.
 */
private class GoogleCodeScanner(private val context: Context) : QrScanner {
    override suspend fun scan(): QrScanResult = suspendCancellableCoroutine { continuation ->
        val options = GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()
        GmsBarcodeScanning.getClient(context, options).startScan()
            .addOnSuccessListener { barcode ->
                val content = barcode.rawValue
                if (continuation.isActive) continuation.resume(if (content == null) QrScanResult.Failed else QrScanResult.Read(content))
            }
            .addOnCanceledListener { if (continuation.isActive) continuation.resume(QrScanResult.Cancelled) }
            .addOnFailureListener { if (continuation.isActive) continuation.resume(QrScanResult.Failed) }
    }
}
