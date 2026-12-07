package com.jarvis.mobile.platform

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.CancellableContinuation
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.ProducerScope
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume

@Composable
actual fun rememberDictation(): Dictation? {
    val context = LocalContext.current.applicationContext
    val permission = remember { MicrophonePermission() }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { isGranted ->
        permission.complete(isGranted)
    }
    return remember(context, launcher) { RecognizerDictation(context, launcher, permission) }
}

/**
 * The phone's speech recognition without its own screen: the app shows the listening itself.
 * The sound goes from the microphone to the phone's speech service; the app only receives how
 * loud it is and the recognised text, and keeps nothing.
 */
private class RecognizerDictation(
    private val context: Context,
    private val launcher: ActivityResultLauncher<String>,
    private val permission: MicrophonePermission,
) : Dictation {
    // A SpeechRecognizer lives and answers on the main thread.
    override fun listen(): Flow<DictationEvent> = callbackFlow {
        val recognizer = open(this)
        awaitClose {
            recognizer?.cancel()
            recognizer?.destroy()
        }
    }.flowOn(Dispatchers.Main.immediate)

    /** Starts listening, or ends the flow at once with the reason why it cannot. */
    private suspend fun open(events: ProducerScope<DictationEvent>): SpeechRecognizer? {
        val refusal = when {
            !SpeechRecognizer.isRecognitionAvailable(context) -> DictationEvent.Unavailable
            !isMicrophoneGranted() && !permission.request(launcher) -> DictationEvent.Denied
            else -> null
        }
        if (refusal != null) {
            events.trySend(refusal)
            events.close()
            return null
        }
        return SpeechRecognizer.createSpeechRecognizer(context).apply {
            setRecognitionListener(DictationListener(events))
            startListening(
                Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE, SPOKEN_LANGUAGE)
                    .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true),
            )
        }
    }

    private fun isMicrophoneGranted(): Boolean =
        context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
}

/** The system's permission question: its answer goes to whoever asked last. */
private class MicrophonePermission {
    private var waiting: CancellableContinuation<Boolean>? = null

    suspend fun request(launcher: ActivityResultLauncher<String>): Boolean = suspendCancellableCoroutine { continuation ->
        complete(false)
        waiting = continuation
        launcher.launch(Manifest.permission.RECORD_AUDIO)
    }

    fun complete(isGranted: Boolean) {
        val asked = waiting
        waiting = null
        if (asked != null && asked.isActive) asked.resume(isGranted)
    }
}

private const val SPOKEN_LANGUAGE = "fr-FR"
