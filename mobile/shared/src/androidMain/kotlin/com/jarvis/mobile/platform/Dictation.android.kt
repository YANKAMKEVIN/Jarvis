package com.jarvis.mobile.platform

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.ActivityResult
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import kotlinx.coroutines.CancellableContinuation
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume

@Composable
actual fun rememberDictation(): Dictation? {
    val pending = remember { PendingDictation() }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        pending.complete(result.toDictation())
    }
    return remember(launcher) { SystemDictation(launcher, pending) }
}

/**
 * The system's own listening screen: the microphone is opened by the phone's speech service, so
 * the app asks for no microphone permission and never hears any sound, only the recognised text.
 */
private class SystemDictation(
    private val launcher: ActivityResultLauncher<Intent>,
    private val pending: PendingDictation,
) : Dictation {
    override suspend fun listen(prompt: String): DictationResult = suspendCancellableCoroutine { continuation ->
        pending.replace(continuation)
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, SPOKEN_LANGUAGE)
            .putExtra(RecognizerIntent.EXTRA_PROMPT, prompt)
        try {
            launcher.launch(intent)
        } catch (_: ActivityNotFoundException) {
            pending.complete(DictationResult.Unavailable)
        }
    }
}

/** The one listening screen that may be open: its answer goes to whoever asked last. */
private class PendingDictation {
    private var continuation: CancellableContinuation<DictationResult>? = null

    fun replace(next: CancellableContinuation<DictationResult>) {
        complete(DictationResult.Cancelled)
        continuation = next
    }

    fun complete(result: DictationResult) {
        val waiting = continuation
        continuation = null
        if (waiting != null && waiting.isActive) waiting.resume(result)
    }
}

private fun ActivityResult.toDictation(): DictationResult {
    val heard = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.trim()
    return if (resultCode == Activity.RESULT_OK && !heard.isNullOrEmpty()) DictationResult.Heard(heard) else DictationResult.Cancelled
}

private const val SPOKEN_LANGUAGE = "fr-FR"
